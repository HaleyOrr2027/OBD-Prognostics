"""Writes live OBD readings to one CSV per driving session.

This is the sensor-data stream. Event/debug messages still go to LogManager's
.log files; keeping the two apart means the CSV is clean, numeric, and can be
read straight into pandas (or CSVSource) with no parsing.

Layout: data/pi_drives/<SESSION_ID>.csv, one row per poll.
Column names match the canonical names in config/pids.yaml and
docs/data_dictionary.md, so the modeling side can use these files the same
way it uses the carOBD files.

Files are never deleted automatically. Cleanup should only happen after a
file has been copied off the Pi.
"""

import csv
import os
import time
from datetime import datetime, timezone


# Columns written before the sensor readings, on every row.
# SESSION_ID / VEHICLE_ID / SOURCE / CONNECTION_OK are deliberately NOT written:
# the modeling side's CSVSource adds those itself (SESSION_ID from the file
# name), and it errors if a file already has them.
META_COLUMNS = [
    "TIMESTAMP_UTC",
    "MONOTONIC_SEC",
]


class CsvManager:

    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    DATA_DIR = os.path.join(BASE_DIR, "data", "pi_drives")

    # Push buffered rows to disk every N rows. Lower = less data lost on a
    # sudden power cut, higher = fewer SD card writes. At 1 row/sec, 10 rows
    # means at most ~10 seconds of data lost if the ignition cuts.
    FSYNC_EVERY_N_ROWS = 10

    def __init__(self, sensor_columns, data_dir=None):
        self.data_dir = data_dir or self.DATA_DIR
        os.makedirs(self.data_dir, exist_ok=True)

        self.sensor_columns = list(sensor_columns)
        self.columns = META_COLUMNS + self.sensor_columns

        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.file_path = os.path.join(self.data_dir, self.session_id + ".csv")
        self._start_monotonic = time.monotonic()
        self._rows_since_sync = 0
        self.row_count = 0

        # newline="" is required by the csv module to avoid blank lines on Windows.
        self._file = open(self.file_path, "w", newline="")
        self._writer = csv.DictWriter(self._file, fieldnames=self.columns, extrasaction="ignore")
        self._writer.writeheader()
        self._sync()

    def write_row(self, readings):
        """Write one row. `readings` maps column name -> value (None = missing).

        Missing columns are left blank, which pandas reads as NaN.
        """
        row = {
            "TIMESTAMP_UTC": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "MONOTONIC_SEC": round(time.monotonic() - self._start_monotonic, 3),
        }
        for column in self.sensor_columns:
            value = readings.get(column)
            row[column] = "" if value is None else value

        self._writer.writerow(row)
        self.row_count += 1
        self._rows_since_sync += 1
        if self._rows_since_sync >= self.FSYNC_EVERY_N_ROWS:
            self._sync()
        return row

    def close(self):
        if not self._file.closed:
            self._sync()
            self._file.close()

    def _sync(self):
        self._file.flush()
        os.fsync(self._file.fileno())
        self._rows_since_sync = 0
