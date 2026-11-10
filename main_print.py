#!/usr/bin/python3
import atexit
import sys
from time import sleep
import json
from datetime import datetime

import obdpi.shared_settings
from obdpi.log_manager import LogManager
from obdpi.obd_manager import ObdManager
from obdpi.print_manager import PrintManager
from obdpi.serial_manager import SerialManager

# Initialize managers
log_man = LogManager()
print_man = PrintManager()
ser_man = SerialManager()
obd_man = ObdManager(demo_mode=obdpi.shared_settings.is_testing)

FEATURES = ["RPM", "SPEED", "COOLANT_TEMP", "VOLTAGE", "DTC", "BOOST"]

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

# --- Take snapshot ---
def get_snapshot(commands):
    snap = {"timestamp": datetime.now().isoformat()}
    for cmd in commands:
        snap[cmd] = get_obd_response(cmd)
    return snap

# --- Main loop ---
def start(obd_command):
    # Wait for serial + OBD connection
    while True:
        if init_serial(obdpi.shared_settings.is_testing, obdpi.shared_settings.environment) == "SUCCESS":
            if init_obd(ser_man.connection_id) == "SUCCESS":
                break
        sleep(1.0)

    # Continuous data logging
    while True:
        snap = get_snapshot(FEATURES)
        log_man.add_info_entry_to_log(json.dumps(snap))
        print(json.dumps(snap))
        sleep(1.0)

# --- Exit handler ---
@print_man.print_event_decorator("Ending Script")
@log_man.log_event_decorator("Ending Script", "INFO")
def end():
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
