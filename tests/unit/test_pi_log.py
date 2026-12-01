"""Tests for reading Raspberry Pi logger recordings."""

import numpy as np
import pandas as pd
import pytest

from obd_anomaly.adapters.pi_log import NotAPiLog, check_pi_log, read_pi_csv
from obd_anomaly.pipeline import label_session

HEADER = "TIMESTAMP_UTC,MONOTONIC_SEC,ENGINE_RPM,VEHICLE_SPEED,COOLANT_TEMPERATURE,INTAKE_PRESSURE,CONTROL_MODULE_VOLTAGE,DTC_CODES"


def pi_csv(tmp_path, rows, name="drive.csv"):
    path = tmp_path / name
    path.write_text(HEADER + "\n" + "\n".join(rows) + "\n")
    return path


def steady_rows(n=40, speed=40.0, start="2026-11-15T17:00:00", step=1.25, rpm=1300.0):
    t0 = pd.Timestamp(start, tz="UTC")
    return [
        f"{(t0 + pd.Timedelta(seconds=i * step)).isoformat()},{i * step:.3f},{rpm},{speed},95.0,30.0,14.2,"
        for i in range(n)
    ]


def test_values_are_read_into_the_right_signals(tmp_path, config):
    path = pi_csv(tmp_path, steady_rows(speed=42.0, rpm=1310.5))
    df = label_session(path, config)
    assert df["TIME_SOURCE"].iloc[0] == "MONOTONIC_SEC"
    assert (df["VEHICLE_SPEED"] == 42.0).all()
    assert (df["ENGINE_RPM"] == 1310.5).all()
    assert (df["COOLANT_TEMPERATURE"] == 95.0).all()
    assert (df["INTAKE_PRESSURE"] == 30.0).all()
    assert df["ELAPSED_SEC"].iloc[1] == pytest.approx(1.25)
    # Voltage and trouble codes are kept but can never be used as driving signals
    assert "RAW_CONTROL_MODULE_VOLTAGE" in df.columns
    assert df["MOTION_STATE"].iloc[-1] == "CRUISING"


def test_empty_and_unreadable_readings_are_flagged_not_guessed(tmp_path, config):
    rows = steady_rows()
    rows[10] = rows[10].replace(",40.0,", ",,")        # empty speed
    rows[20] = rows[20].replace(",40.0,", ",NO DATA,")  # unreadable speed
    path = pi_csv(tmp_path, rows)

    check = check_pi_log(read_pi_csv(path))
    assert check["readings"]["VEHICLE_SPEED"] == {"empty": 1, "unreadable": 1}

    df = label_session(path, config)
    for i in (10, 20):
        assert np.isnan(df["VEHICLE_SPEED"].iloc[i])
        assert not df["DATA_QUALITY_OK"].iloc[i]
        assert "MISSING_VEHICLE_SPEED" in df["QUALITY_FLAGS"].iloc[i]
        assert df["MOTION_STATE"].iloc[i] == "UNKNOWN_TRANSITION"


def test_wall_clock_jump_is_reported_and_does_not_affect_timing(tmp_path, config):
    """The Pi boots with a stale clock and corrects it later (seen in test drive 2)."""
    rows = steady_rows(n=30)
    stale = pd.Timestamp("2026-11-13T18:41:47", tz="UTC")
    for i in range(8):  # first 8 rows carry the old date; MONOTONIC_SEC is untouched
        rows[i] = ",".join([(stale + pd.Timedelta(seconds=i * 1.25)).isoformat()] + rows[i].split(",")[1:])
    path = pi_csv(tmp_path, rows)

    check = check_pi_log(read_pi_csv(path))
    assert check["wall_clock_jump_rows"] == [8]
    assert check["true_start_utc"].startswith("2026-11-15T17:00:00")
    df = label_session(path, config)
    assert df["ELAPSED_SEC"].diff().dropna().round(2).eq(1.25).all()
    assert df["DATA_QUALITY_OK"].all()


def test_unlogged_signals_are_reported(tmp_path):
    check = check_pi_log(read_pi_csv(pi_csv(tmp_path, steady_rows(n=5))))
    assert check["readings"]["THROTTLE_POSITION"] == "not logged"
    assert check["readings"]["ENGINE_LOAD"] == "not logged"


def test_trouble_codes_are_listed(tmp_path):
    rows = steady_rows(n=5)
    rows[3] = rows[3] + "P0171;P0420"
    check = check_pi_log(read_pi_csv(pi_csv(tmp_path, rows)))
    assert check["trouble_codes"] == ["P0171", "P0420"]


def test_non_pi_file_is_rejected(tmp_path):
    path = tmp_path / "other.csv"
    path.write_text("ENGINE_RUN_TINE (),ENGINE_RPM ()\n0,800\n")
    with pytest.raises(NotAPiLog, match="MONOTONIC_SEC"):
        read_pi_csv(path)


def test_stop_and_go_drive_gets_all_kinds_of_driving(tmp_path, config):
    speeds = np.r_[np.zeros(30), np.linspace(0, 40, 10), np.full(20, 40.0), np.linspace(40, 0, 10), np.zeros(10)]
    t0 = pd.Timestamp("2026-11-15T17:00:00", tz="UTC")
    rows = [
        f"{(t0 + pd.Timedelta(seconds=i * 1.25)).isoformat()},{i * 1.25:.3f},{800 if s == 0 else 1500},{s},95.0,30.0,14.2,"
        for i, s in enumerate(speeds)
    ]
    df = label_session(pi_csv(tmp_path, rows), config)
    assert {"IDLE", "ACCELERATING", "CRUISING"} <= set(df["MOTION_STATE"])
    assert set(df["MOTION_STATE"]) & {"COASTING_DECEL", "STRONG_DECEL"}
