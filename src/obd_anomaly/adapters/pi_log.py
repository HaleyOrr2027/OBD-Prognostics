"""Read and check a CSV recorded by our Raspberry Pi logger.

The logger already writes canonical column names (TIMESTAMP_UTC, MONOTONIC_SEC,
ENGINE_RPM, VEHICLE_SPEED, ...), so the normal pipeline reads it through
CSVSource. This module adds the checks that only apply to Pi recordings:

- Wall-clock jumps. The Pi has no clock battery: it boots with the last saved
  time and corrects itself once it reaches the network, so TIMESTAMP_UTC can
  jump (days, in one test drive) while MONOTONIC_SEC keeps counting. The
  pipeline times everything from MONOTONIC_SEC, so labels are unaffected; the
  check reports the jump and the corrected start time.
- Empty or unreadable readings. Each one becomes NaN in the pipeline and is
  never filled in; the check counts them per signal so they are visible.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

EXPECTED = ["TIMESTAMP_UTC", "MONOTONIC_SEC", "ENGINE_RPM", "VEHICLE_SPEED"]
SIGNALS = ["ENGINE_RPM", "VEHICLE_SPEED", "COOLANT_TEMPERATURE", "INTAKE_PRESSURE",
           "CONTROL_MODULE_VOLTAGE", "THROTTLE_POSITION", "ENGINE_LOAD"]
CLOCK_JUMP_SEC = 5.0


class NotAPiLog(ValueError):
    pass


def read_pi_csv(path: str | Path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in EXPECTED if c not in raw.columns]
    if missing:
        raise NotAPiLog(f"{path} is missing Pi logger column(s) {missing}; found {list(raw.columns)}")
    return raw


def check_pi_log(raw: pd.DataFrame) -> dict:
    """Summarise a raw Pi log (read with read_pi_csv) before labeling."""
    mono = pd.to_numeric(raw["MONOTONIC_SEC"], errors="coerce")
    wall = pd.to_datetime(raw["TIMESTAMP_UTC"], errors="coerce", utc=True, format="ISO8601")
    step = mono.diff()

    wall_step = wall.diff().dt.total_seconds()
    jumps = raw.index[(wall_step - step).abs() > CLOCK_JUMP_SEC].tolist()

    # Trust the last stretch of the wall clock (after any network correction)
    # and count back along MONOTONIC_SEC to the true start time.
    anchor = jumps[-1] if jumps else 0
    true_start = wall.iloc[anchor] - pd.to_timedelta(mono.iloc[anchor] - mono.iloc[0], unit="s")

    readings = {}
    for signal in SIGNALS:
        if signal not in raw.columns:
            readings[signal] = "not logged"
            continue
        text = raw[signal].str.strip()
        empty = int((text == "").sum())
        unreadable = int((pd.to_numeric(text, errors="coerce").isna() & (text != "")).sum())
        readings[signal] = {"empty": empty, "unreadable": unreadable}

    codes = sorted({c for v in raw.get("DTC_CODES", pd.Series(dtype=str)) for c in str(v).split(";") if c.strip()})

    return {
        "rows": len(raw),
        "duration_sec": float(mono.max() - mono.min()),
        "median_interval_sec": float(step.median()),
        "max_interval_sec": float(step.max()),
        "monotonic_ok": bool((step.dropna() > 0).all()),
        "wall_clock_jump_rows": jumps,
        "true_start_utc": true_start.isoformat() if pd.notna(true_start) else None,
        "readings": readings,
        "trouble_codes": codes,
    }
