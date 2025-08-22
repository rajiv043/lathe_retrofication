import struct
import serial
import time
import threading
from opcua import Server
import RPi.GPIO as GPIO
from pymodbus.client.sync import ModbusSerialClient as ModbusClient

# === Serial Port Configuration ===
serial_port = "/dev/ttyACM0"  # Update for your system
baud_rate = 9600  # Match Arduino baud rate

# Open the serial port
try:
    ser = serial.Serial(serial_port, baud_rate, timeout=1)
    time.sleep(2)  # Allow connection time to establish
    print("Serial port opened successfully.")
except serial.SerialException as e:
    print(f"Error opening serial port: {e}")
    exit(1)

# === GPIO Setup ===
GPIO.setmode(GPIO.BCM)
GPIO.setup(10, GPIO.OUT)
GPIO.setup(22, GPIO.OUT)
GPIO.setup(27, GPIO.OUT)
GPIO.setup(17, GPIO.OUT)

# === Modbus Client Configuration ===
config = {
    "MODBUS": {
        "port": "/dev/ttyUSB0",       # Modbus serial port
        "baudrate": 9600,             # Baud rate
        "parity": "N",                # Parity (None)
        "stopbits": 1,                # Stop bits
        "bytesize": 8,                # Data bits
        "timeout": 1,                 # Timeout in seconds
        "read_address": 0,            # Starting register address for reading
        "read_count": 60              # Number of registers to read
    }
}

# Define the function to decode the float from Modbus register values (two 16-bit registers)
def decode_float(byte_data, start):
    """ Decode the 4 bytes from the byte array to a floating point value. """
    return struct.unpack('>f', byte_data[start:start+4])[0]

# Function to poll Modbus data for a specific device
def poll_modbus_data(client, device_address, config):
    # Read input registers (FC4) from the address of the current device
    address = int(config["MODBUS"]["read_address"])  # The starting register address
    count = int(config["MODBUS"]["read_count"])  # The number of registers to read
    result = client.read_input_registers(address=address, count=count, unit=device_address)

    if not result.isError():
        # Process the result
        print(f"Raw register values from device {device_address}:", result.registers)

        # Convert the register data to a byte array for further processing
        byte_array = b''.join([struct.pack('>H', reg) for reg in result.registers])

        # Decode values similar to your Node-RED logic
        v1 = decode_float(byte_array, 0)
        v2 = decode_float(byte_array, 4)
        v3 = decode_float(byte_array, 8)
        I1 = decode_float(byte_array, 32)
        I2 = decode_float(byte_array, 36)
        I3 = decode_float(byte_array, 40)
        KW1 = decode_float(byte_array, 48)
        KW2 = decode_float(byte_array, 52)
        KW3 = decode_float(byte_array, 56)
        AvgPF = decode_float(byte_array, 108)
        Frequency = decode_float(byte_array, 112)
        Energy = decode_float(byte_array, 116)

        # Return the decoded values
        return v1, v2, v3, I1, I2, I3, KW1, KW2, KW3, AvgPF, Frequency, Energy

    else:
        print(f"Error reading Modbus registers from device {device_address}: {result}")
        return None

# === Variables for RPM, Feed Rate, Acceleration, etc. ===
count = 0
pulseCount1 = 0
pulseCount2 = 0
previousTime = time.time()
rpm_Last_Pos = 0.0
feedRate_Last_Pos = 0.0
rpm = 0.0
feedRate = 0.0
sensorPin3 = True
accel_x = 0.0
accel_y = 0.0
accel_z = 0.0

# Function to handle RPM calculation
def calculate_rpm():
    global rpm, pulseCount2, rpm_Last_Pos, count, previousTime

    currentTime = time.time()
    if currentTime - previousTime >= 2:
        rpm = (count / 2.0) * 60
        count = 0
        previousTime = currentTime
        rpm_Last_Pos = pulseCount2 * 0.02

# Function to handle Feed Rate calculation
def calculate_feed_rate():
    global feedRate, pulseCount2, feedRate_Last_Pos

    currentTime = time.time()
    if currentTime - feedRate_Last_Pos >= 2:
        feedRate = abs((((pulseCount2 * 0.02) - feedRate_Last_Pos) / 2) * 60)
        feedRate_Last_Pos = pulseCount2 * 0.02

# Function to read and process serial data
def read_serial_data():
    global count, pulseCount1, pulseCount2, accel_x, accel_y, accel_z, sensorPin3

    while True:
        if ser.in_waiting > 0:
            line = ser.readline().decode('utf-8', errors='ignore').strip()
            print("Received Data:", line)

            if "Count:" in line:
                try:
                    parts = line.split(" | ")
                    count = int(parts[0].split(":")[1].strip())
                    pulseCount1 = int(parts[1].split(":")[1].strip())
                    pulseCount2 = int(parts[2].split(":")[1].strip())

                    accel_data = parts[3].split(":")[1].strip()
                    accel_values = accel_data.split(",")
                    accel_x = float(accel_values[0].strip())
                    accel_y = float(accel_values[1].strip())
                    accel_z = float(accel_values[2].strip())

                    sensorPin3 = parts[4].split(":")[1].strip().lower() == 'high'

                    calculate_rpm()
                    calculate_feed_rate()

                    print(f"RPM: {rpm:.2f} | Feed Rate: {feedRate:.2f} | Sensor Pin 3: {sensorPin3} | Pulse Count 1: {pulseCount1} | Pulse Count 2: {pulseCount2} | Accel(X, Y, Z): {accel_x}, {accel_y}, {accel_z} | Count: {count}")
                    print("-------------------------")

                except (IndexError, ValueError) as e:
                    print(f"Error parsing data: {e}")

# Function to update GPIO based on sensor and RPM values
def update_gpio(sensorPin3, rpm):
    try:
        if sensorPin3:
            GPIO.output(10, GPIO.HIGH)
            GPIO.output(22, GPIO.HIGH)
            GPIO.output(27, GPIO.HIGH)
            GPIO.output(17, GPIO.LOW)
        else:
            GPIO.output(17, GPIO.HIGH)
            if rpm > 0:
                GPIO.output(10, GPIO.LOW)
                GPIO.output(27, GPIO.HIGH)
                GPIO.output(22, GPIO.LOW)
            else:
                GPIO.output(10, GPIO.LOW)
                GPIO.output(22, GPIO.HIGH)
                GPIO.output(27, GPIO.LOW)
    except Exception as e:
        print(f"Error in GPIO control: {e}")

# === OPC UA Server Configuration ===
def start_opcua_server():
    server = Server()
    server.set_endpoint("opc.tcp://0.0.0.0:4840")

    uri = "http://example.org"
    idx = server.register_namespace(uri)

    objects = server.nodes.objects
    machine_obj = objects.add_object(idx, "MachineData")

    rpm_var = machine_obj.add_variable(idx, "RPM", 0.0)
    feed_rate_var = machine_obj.add_variable(idx, "FeedRate", 0.0)
    sensor_pin_3_var = machine_obj.add_variable(idx, "Sensor_State", False)
    pulse_count_1_var = machine_obj.add_variable(idx, "Pos_X", 0)
    pulse_count_2_var = machine_obj.add_variable(idx, "Pos_Z", 0)
    accel_x_var = machine_obj.add_variable(idx, "AccelX", 0.0)
    accel_y_var = machine_obj.add_variable(idx, "AccelY", 0.0)
    accel_z_var = machine_obj.add_variable(idx, "AccelZ", 0.0)
    count_var = machine_obj.add_variable(idx, "Count", 0)

    # Energy meter variables
    v1_var = machine_obj.add_variable(idx, "V1", 0.0)
    v2_var = machine_obj.add_variable(idx, "V2", 0.0)
    v3_var = machine_obj.add_variable(idx, "V3", 0.0)
    I1_var = machine_obj.add_variable(idx, "I1", 0.0)
    I2_var = machine_obj.add_variable(idx, "I2", 0.0)
    I3_var = machine_obj.add_variable(idx, "I3", 0.0)
    KW1_var = machine_obj.add_variable(idx, "kW1", 0.0)
    KW2_var = machine_obj.add_variable(idx, "kW2", 0.0)
    KW3_var = machine_obj.add_variable(idx, "kW3", 0.0)
    AvgPF_var = machine_obj.add_variable(idx, "AvgPF", 0.0)
    Frequency_var = machine_obj.add_variable(idx, "Frequency", 0.0)
    Energy_var = machine_obj.add_variable(idx, "Energy", 0.0)

    try:
        server.start()
        print("OPC UA Server started at {}".format(server.endpoint))
    except Exception as e:
        print(f"Error starting OPC UA Server: {e}")
        return None

    return server, rpm_var, feed_rate_var, sensor_pin_3_var, pulse_count_1_var, pulse_count_2_var, accel_x_var, accel_y_var, accel_z_var, count_var, v1_var, v2_var, v3_var, I1_var, I2_var, I3_var, KW1_var, KW2_var, KW3_var, AvgPF_var, Frequency_var, Energy_var

# === Main Program ===
def main():
    client = ModbusClient(method='rtu', port=config["MODBUS"]["port"], baudrate=config["MODBUS"]["baudrate"],
                          parity=config["MODBUS"]["parity"], stopbits=config["MODBUS"]["stopbits"],
                          bytesize=config["MODBUS"]["bytesize"], timeout=config["MODBUS"]["timeout"])
    if not client.connect():
        print("Unable to connect to Modbus device.")
        return

    try:
        server, rpm_var, feed_rate_var, sensor_pin_3_var, pulse_count_1_var, pulse_count_2_var, accel_x_var, accel_y_var, accel_z_var, count_var, v1_var, v2_var, v3_var, I1_var, I2_var, I3_var, KW1_var, KW2_var, KW3_var, AvgPF_var, Frequency_var, Energy_var = start_opcua_server()

        if server is None:
            exit(1)

        serial_thread = threading.Thread(target=read_serial_data)
        serial_thread.daemon = True
        serial_thread.start()

        while True:
            result = poll_modbus_data(client, 1, config)

            if result is None:
                print("Error: No data returned from Modbus poll. Skipping further processing.")
                # Handle error appropriately (e.g., set default values, retry, etc.)
                v1, v2, v3, I1, I2, I3, KW1, KW2, KW3, AvgPF, Frequency, Energy = [None] * 12  # or set default values
            else:
                v1, v2, v3, I1, I2, I3, KW1, KW2, KW3, AvgPF, Frequency, Energy = result
            #v1, v2, v3, I1, I2, I3, KW1, KW2, KW3, AvgPF, Frequency, Energy = poll_modbus_data(client, 1, config)
            if v1 is not None:
                v1_var.set_value(v1)
                v2_var.set_value(v2)
                v3_var.set_value(v3)
                I1_var.set_value(I1)
                I2_var.set_value(I2)
                I3_var.set_value(I3)
                KW1_var.set_value(KW1)
                KW2_var.set_value(KW2)
                KW3_var.set_value(KW3)
                AvgPF_var.set_value(AvgPF)
                Frequency_var.set_value(Frequency)
                Energy_var.set_value(Energy)

            rpm_var.set_value(rpm)
            feed_rate_var.set_value(feedRate)
            sensor_pin_3_var.set_value(sensorPin3)
            pulse_count_1_var.set_value(pulseCount1)
            pulse_count_2_var.set_value(pulseCount2)
            accel_x_var.set_value(accel_x)
            accel_y_var.set_value(accel_y)
            accel_z_var.set_value(accel_z)
            count_var.set_value(count)

            update_gpio(sensorPin3, rpm)

            time.sleep(1)

    except KeyboardInterrupt:
        print("\nProgram interrupted.")
    finally:
        server.stop()
        ser.close()
        GPIO.cleanup()
        client.close()

if __name__ == "__main__":
    main()
