#!/usr/bin/python3
import atexit
import sys
from time import sleep
import json

import obdpi.shared_settings
from obdpi.csv_manager import CsvManager
from obdpi.log_manager import LogManager
from obdpi.obd_manager import ObdManager
from obdpi.print_manager import PrintManager
from obdpi.serial_manager import SerialManager

# Initialize managers
log_man = LogManager()
print_man = PrintManager()
ser_man = SerialManager()
obd_man = ObdManager(demo_mode=obdpi.shared_settings.is_testing)

# --- What gets saved to the drive CSV ---
# CSV column name -> python-obd command name. Column names follow
# config/pids.yaml (canonical names, native units). To log another PID,
# add a line here; the CSV header updates automatically.
CSV_PIDS = {
    "ENGINE_RPM": "RPM",                                # rpm
    "VEHICLE_SPEED": "SPEED",                           # km/h
    "COOLANT_TEMPERATURE": "COOLANT_TEMP",              # degC
    "INTAKE_PRESSURE": "INTAKE_PRESSURE",               # kPa (dashboard shows this as BOOST in psi)
    "CONTROL_MODULE_VOLTAGE": "CONTROL_MODULE_VOLTAGE",  # V
}
CSV_COLUMNS = list(CSV_PIDS) + ["DTC_CODES"]  # DTC_CODES: semicolon-separated, blank = none

SAMPLE_PERIOD_SEC = 1.0
LOG_SUMMARY_EVERY_N_ROWS = 60  # one progress line per minute in the .log

csv_man = None  # created once the OBD connection is up

# --- Serial initialization ---
@print_man.print_event_decorator("Initialize Serial Connection")
@log_man.log_event_decorator("Initialize Serial Connection", "INFO")
def init_serial(is_testing, environment):
    try:
        ser_man.init_serial_connection(is_testing, environment)
        return "SUCCESS" if ser_man.has_serial_connection() else "FAIL"
    except Exception as e:
        return "[EXCEPTION] " + str(e)

# --- OBD initialization ---
@print_man.print_event_decorator("Initialize OBD Connection")
@log_man.log_event_decorator("Initialize OBD Connection", "INFO")
def init_obd(connection_id):
    try:
        obd_man.init_obd_connection(connection_id)
        return "SUCCESS" if obd_man.has_obd_connection() else "FAIL"
    except Exception as e:
        return "[EXCEPTION] " + str(e)

# --- OBD response ---
@print_man.print_event_decorator("")
def get_obd_response(obd_command):
    try:
        return str(obd_man.generate_obd_response(obd_command))
    except Exception as e:
        return "[EXCEPTION] " + str(e)

# --- Read all PIDs once (numbers for the CSV) ---
def get_readings():
    readings = {}
    for column, command_name in CSV_PIDS.items():
        try:
            readings[column] = obd_man.query_value(command_name)
        except Exception as e:
            readings[column] = None
            log_man.add_warning_entry_to_log("Read failed for " + column + ": " + str(e))
    try:
        dtcs = obd_man.query_dtcs()
        readings["DTC_CODES"] = None if dtcs is None else ";".join(dtcs)
    except Exception as e:
        readings["DTC_CODES"] = None
        log_man.add_warning_entry_to_log("Read failed for DTC_CODES: " + str(e))
    return readings

# --- Main loop ---
def start(obd_command):
    global csv_man

    # Wait for serial + OBD connection
    while True:
        if init_serial(obdpi.shared_settings.is_testing, obdpi.shared_settings.environment) == "SUCCESS":
            if init_obd(ser_man.connection_id) == "SUCCESS":
                break
        sleep(1.0)

    # Continuous data logging: readings -> CSV, events -> .log
    csv_man = CsvManager(CSV_COLUMNS)
    log_man.add_info_entry_to_log("Writing drive data to " + csv_man.file_path)

    while True:
        readings = get_readings()
        row = csv_man.write_row(readings)
        print(json.dumps(row))

        if csv_man.row_count % LOG_SUMMARY_EVERY_N_ROWS == 0:
            log_man.add_info_entry_to_log("Rows written: " + str(csv_man.row_count))

        sleep(SAMPLE_PERIOD_SEC)

# --- Exit handler ---
@print_man.print_event_decorator("Ending Script")
@log_man.log_event_decorator("Ending Script", "INFO")
def end():
    if csv_man is not None:
        csv_man.close()
    sys.exit()

# --- Main entry point ---
if __name__ == "__main__":
    if len(sys.argv) > 1:
        obd_command = str(sys.argv[1])
    elif obdpi.shared_settings.obd_command is not None:
        obd_command = str(obdpi.shared_settings.obd_command)
    else:
        obd_command = "RPM"

    atexit.register(end)
    start(obd_command)
