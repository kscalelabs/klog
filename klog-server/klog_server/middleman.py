import json
import logging
import socket

import colorlogging
import rerun as rr

logger = logging.getLogger(__name__)

colorlogging.configure()

logger.setLevel(logging.INFO)

# Create UDP socket
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# Bind to localhost on port 8888
server_address = ("0.0.0.0", 5656)
sock.bind(server_address)
logger.info(f"UDP server listening on {server_address[0]}:{server_address[1]}")

rr.init("kbot-garage")
rr.connect_grpc()
logger.info("Initialized rerun. Will save file to %s.")

joint_names = [
    "right_shoulder_pitch_03",
    "right_shoulder_roll_03",
    "right_shoulder_yaw_02",
    "right_elbow_02",
    "right_wrist_00",
    "left_shoulder_pitch_03",
    "left_shoulder_roll_03",
    "left_shoulder_yaw_02",
    "left_elbow_02",
    "left_wrist_00",
    "right_hip_pitch_04",
    "right_hip_roll_03",
    "right_hip_yaw_03",
    "right_knee_04",
    "right_ankle_02",
    "left_hip_pitch_04",
    "left_hip_roll_03",
    "left_hip_yaw_03",
    "left_knee_04",
    "left_ankle_02",
]

# Buffer to accumulate data
buffer = ""


def process_line(line):
    """Process a single JSON line"""
    try:
        data = json.loads(line)
        logger.debug("Parsed JSON: %s", data)
        try:
            time_us: Any = data.pop("t_us")
        except KeyError:
            logger.error("Missing 't_us' in data: %s. Ignoring point.", data)
            return None

        time: float = float(time_us) / 1e6
        rr.set_time("time", timestamp=time)

        for key, value in data.items():
            logger.debug("Logging %s: %s", key, value)

            if value is None:
                continue

            # Joint info
            if key in ["joint_angles", "joint_vels", "command", "output"]:
                # Log all joint values as a single series, with labels
                rr.log(f"joint/{key}", rr.Scalars(value))

            # IMU Sensors
            elif key in ["projected_g", "accel", "gyro"]:
                scalar_values = [float(v) for v in value]
                # Log the vector components and the 3D arrow in two efficient calls
                rr.log(f"sensors/{key}_comps", rr.Scalars(scalar_values))
                # rr.log(f"sensors/{key}", rr.Arrows3D(vectors=[scalar_values]))
                logger.info("Proj: %s", scalar_values)

            # Catch-all for other data
            elif isinstance(value, (list, tuple)):
                rr.log(f"sensors/{key}", rr.Scalars(value))
            else:
                rr.log(f"sensors/{key}", rr.Scalars(float(value)))

        #             # Joint info
        #             if key == "joint_angles":
        #                 for i, val in enumerate(value):
        #                     if i < len(joint_names):
        #                         rr.log(f"joint/angles/{joint_names[i]}", rr.Scalars([float(val)]))
        #                     else:
        #                         logger.warning(f"Index {i} out of range for joint_names. Skipping logging for {key}.")
        #             elif key == "joint_vels":
        #                 for i, val in enumerate(value):
        #                     if i < len(joint_names):
        #                         rr.log(f"joint/vels/{joint_names[i]}", rr.Scalars([float(val)]))
        #                     else:
        #                         logger.warning(f"Index {i} out of range for joint_names. Skipping logging for {key}.")

        #             # Control
        #             elif key == "command":
        #                 for i, val in enumerate(value):
        #                     rr.log(f"control/command/{i}", rr.Scalars([float(val)]))

        #             elif key == "output":
        #                 for i, val in enumerate(value):
        #                     rr.log(f"control/output/{joint_names[i]}", rr.Scalars([float(val)]))

        #             # Sensors
        #             elif key == "projected_g":
        #                 scalar_values = [float(v) for v in value]
        #                 logger.info("Proj: %s", scalar_values)
        #                 rr.log("sensors/projected_g_comps", rr.Scalars(scalar_values))
        #                 rr.log("sensors/projected_g", rr.Arrows3D(vectors=[scalar_values]))
        #             elif key == "accel":
        #                 scalar_values = [float(v) for v in value]
        #                 rr.log("sensors/accel_comps", rr.Scalars(scalar_values))
        #                 rr.log("sensors/accel", rr.Arrows3D(vectors=[scalar_values]))
        #             elif key == "gyro":
        #                 scalar_values = [float(v) for v in value]
        #                 rr.log("sensors/gyro_comps", rr.Scalars(scalar_values))
        #                 rr.log("sensors/gyro", rr.Arrows3D(vectors=[scalar_values]))
        #             # Catch-all, everything else goes in sensors
        #             elif isinstance(value, (list, tuple)):
        #                 scalar_values = [float(v) for v in value]
        #                 rr.log(f"sensors/{key}", rr.Scalars(scalar_values))
        #             else:
        #                 rr.log(f"sensors/{key}", rr.Scalars([float(value)]))

        return data

    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON: {line} - Error: {e}")
        return None


try:
    while True:
        # Receive data
        data, client_address = sock.recvfrom(4096)

        # Add received data to buffer
        logger.debug(f"Reciveed raw data: {data}")
        logger.debug(f"Decoded data: {data.decode('utf-8')}")
        buffer += data.decode("utf-8")

        # Process complete lines
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()

            if line:  # Skip empty lines
                process_line(line)

except KeyboardInterrupt:
    print("\nServer shutting down...")
finally:
    sock.close()
