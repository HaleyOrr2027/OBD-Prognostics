# obd_manager.py
import obd

class ObdManager:
    KPA_TO_PSI_CONVERSION_FACTOR = 0.145038

    def __init__(self, demo_mode=False):
        self.demo_mode = demo_mode
        self.obd_connection = None
        self.serial_connection_id = None

    def init_obd_connection(self, serial_connection_id):
        self.serial_connection_id = serial_connection_id
        if self.demo_mode:
            return
        if serial_connection_id in obd.scan_serial():
            self.obd_connection = obd.OBD(serial_connection_id)

    def has_obd_connection(self):
        if self.demo_mode:
            return True
        return self.obd_connection is not None and self.obd_connection.is_connected()

    def generate_obd_response(self, command):
        # Demo mode
        if self.demo_mode:
            demo_values = {
                "SPEED": "65 kph",
                "RPM": "2500 RPM",
                "BOOST": "5 PSI",
                "COOLANT_TEMP": "95 C",
                "VOLTAGE": "12.5 V",
                "DTC": "[]"
            }
            return demo_values.get(command, "0")

        # Reconnect if connection dropped
        if not self.has_obd_connection():
            self.init_obd_connection(self.serial_connection_id)
            if not self.has_obd_connection():
                return "No OBD connection"

        # Map commands
        cmd_map = {
            "RPM": (obd.commands.RPM, "RPM"),
            "BOOST": (obd.commands.INTAKE_PRESSURE, "PSI"),
            "SPEED": (obd.commands.SPEED, "kph"),
            "COOLANT_TEMP": (obd.commands.COOLANT_TEMP, "C"),
            "VOLTAGE": (obd.commands.CONTROL_MODULE_VOLTAGE, "V"),
            "DTC": (obd.commands.GET_DTC, "")
        }

        if command not in cmd_map:
            return f"'{command}' is unrecognized OBD command"

        obd_command, unit = cmd_map[command]

        # Skip unsupported commands
        if obd_command not in self.obd_connection.supported_commands:
            return "Unsupported"

        response = self.obd_connection.query(obd_command)

        if command == "DTC":
            if response.is_null():
                return "[]"
            codes = [code for (code, desc) in response.value]
            return str(codes)

        if response.is_null():
            return "No OBD response"

        value = float(response.value.magnitude)

        # Convert kPa to PSI for BOOST
        if command == "BOOST":
            value = round(value * self.KPA_TO_PSI_CONVERSION_FACTOR, 3)

        return f"{value} {unit}"
