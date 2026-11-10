import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from obdpi.csv_manager import CsvManager, META_COLUMNS  # noqa: E402


def test_csv_round_trips_into_pandas(tmp_path):
    columns = ["ENGINE_RPM", "VEHICLE_SPEED", "DTC_CODES"]
    man = CsvManager(columns, data_dir=str(tmp_path))
    man.write_row({"ENGINE_RPM": 750.0, "VEHICLE_SPEED": 0.0, "DTC_CODES": ""})
    man.write_row({"ENGINE_RPM": None, "VEHICLE_SPEED": 12.5, "DTC_CODES": "P0301;P0420"})
    man.close()

    frame = pd.read_csv(man.file_path)
    assert list(frame.columns) == META_COLUMNS + columns
    assert len(frame) == 2
    assert frame["ENGINE_RPM"].dtype == float
    assert pd.isna(frame.loc[1, "ENGINE_RPM"])  # missing reading -> blank -> NaN
    assert frame.loc[1, "VEHICLE_SPEED"] == 12.5
    assert frame.loc[1, "DTC_CODES"] == "P0301;P0420"
    assert Path(man.file_path).stem == man.session_id
    assert frame["MONOTONIC_SEC"].is_monotonic_increasing


def test_header_written_immediately(tmp_path):
    man = CsvManager(["ENGINE_RPM"], data_dir=str(tmp_path))
    try:
        assert Path(man.file_path).read_text().startswith("TIMESTAMP_UTC,")
    finally:
        man.close()


def test_loads_with_unchanged_csvsource(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from obd_anomaly.adapters.csv_source import CSVSource

    man = CsvManager(["ENGINE_RPM"], data_dir=str(tmp_path))
    man.write_row({"ENGINE_RPM": 800.0})
    man.close()
    frame = CSVSource(man.file_path).to_frame()
    assert frame.loc[0, "SESSION_ID"] == man.session_id
    assert frame.loc[0, "ENGINE_RPM"] == 800.0
