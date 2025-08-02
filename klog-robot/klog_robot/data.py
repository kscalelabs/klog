#!/usr/bin/env python
"""Data collection wrapper for policy deployment."""

import argparse
import logging
import os
import signal
import subprocess
import time
import sys
import socket
from datetime import datetime
from pathlib import Path
from types import FrameType
import json
from prompt_toolkit import prompt
import paho.mqtt.client as mqtt
import readline

import colorlogging
from puid import Chars, Puid
from pytz import timezone

# Set up logger for this module
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
colorlogging.configure()

pacific = timezone("America/Los_Angeles")
KINFER_LOG_PATH = Path("/home/dpsh/kinfer-logs")

# 1 in a trillion chance of uuid conflict if we do 1 million runs
#   that's ~50 testing runs a day, every day for 50 years.
#   y'know. just in case.
id_gen: Puid = Puid(total=1e6, risk=1e15, chars=Chars.ALPHANUM_LOWER)
run_id: str = id_gen.generate()
run_dir = Path(KINFER_LOG_PATH) / run_id

mqtt_host = "klog"
mqtt_port = 1883

hostname = socket.gethostname()
client = mqtt.Client(client_id=hostname)

# TODO fix
client.will_set(
    topic="graveyard",
    payload=json.dumps({
        "client": hostname, 
        "timestamp": time.time()
    }),
    qos=1,
    retain=True  # Keep the message so server sees it even if subscribing later
)

cameras: dict[str, bool] = {}

def main() -> None:
    client.connect(mqtt_host, mqtt_port, keepalive=60)
    client.loop_start()

    logger.info("Starting kbot data collection script.")
    logger.info("Run id: %s", run_id)

    parser = argparse.ArgumentParser()

    parser.add_argument("--name", "-n", type=str, nargs="?", const="",
                        help="Name for the run. Should be short. "
                        "Will be requested interactively if not provided.")

    parser.add_argument("--notes", type=str, nargs="?", const="",
                        help="Request notes for the run interactively after it's "
                        "completed.")

    parser.add_argument(
        "--no-process",
        action="store_true",
        help=(
            "Don't automatically upload files to the remote machine. "
            "Log files will still be saved locally, but file transfer and rerun "
            "generation will need to be done manually."
        ),
    )

    parser.add_argument("--candump", "-c", action="store_true", help="Log a candump for this run")

    parser.add_argument("--no-camera", action="store_true", help="Do not start the camera recording.")

    parser.add_argument("cmd", nargs=argparse.REMAINDER)

    args = parser.parse_args()

    stop_klog_proc = subprocess.run(["klog-sync", "stop"], check=True)

    run_dir.mkdir(parents=True, exist_ok=True)
    run_dir.chmod(0o775)

    if stop_klog_proc.returncode != 0:
        logger.error("Failed to stop klog-sync: %s", stop_klog_proc.stderr)
    else:
        logger.debug("Paused klog-sync")

    if not args.no_camera:
        start_video()

    # store name of kinfer file
    for arg in args.cmd:
        if arg.endswith(".kinfer"):
            kinfer_file = Path(arg).resolve()
            policy_name = kinfer_file.stem
            break
    else:
        logger.warning("No kinfer file specified. Will be logged with unknown policy.")
        kinfer_file = None

    # Passthrough user commmand, with environment set up and nice error handling
    env: dict[str, str] = os.environ.copy()
    env["KINFER_LOG_PATH"] = str(KINFER_LOG_PATH)
    env["KINFER_LOG_UUID"] = run_id

    if args.candump:
        candump_path = (run_dir / "candump.log").resolve()
        candump_cmd = f"candump -x -a -t a -H -D any > {candump_path.as_posix()}"
        logger.debug("%s", candump_cmd)
        candump_proc: subprocess.Popen[str] = subprocess.Popen(candump_cmd, text=True, shell=True)

        logger.debug("Started candump process with pid %d", candump_proc.pid)

    try:
        args.cmd.remove("--")
    except ValueError:
        pass


    output_log_path: Path = run_dir / "output.log"

    if not args.no_camera:
        start = time.time()
        logger.debug("Waiting for cameras to be ready: %s", cameras)
        while not all(cameras.values()) and time.time() - start < 5:
            time.sleep(0.1)
            logger.debug("Waiting for cameras to be ready: %s", cameras)
        if not all(cameras.values()):
            logger.error("Timed out while waiting for cameras:", cameras)

    # saw slowdown when processing output with python, tee should be more performant
    # can also pin tee to a different core if needed
    cmd_string = " ".join(args.cmd) + f" | tee {str(output_log_path)}"

    logger.debug("Writing metadata")
    metadata_file: Path = run_dir / "metadata.json"
    metadata = {
            "run_id": run_id,
            "timestamp": pacific.localize(datetime.now()).isoformat(),
            "command": cmd_string,
            "policy": policy_name if kinfer_file is not None else "unknown",
            "name": args.name if args.name else "",
            "notes": args.notes if args.notes else ""
            }

    with open(metadata_file, "w") as f:
        json.dump(metadata, f, indent=4)
    logger.debug("Running command: %s", cmd_string)
    try:
        proc: subprocess.Popen[str] = subprocess.Popen(
            cmd_string, env=env, shell=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=1
        )
        proc.wait()

    except KeyboardInterrupt:
        logger.info("Sending ctrl-c to process")
        proc.send_signal(signal.SIGINT)

        try:
            proc.wait(timeout=5)
        except KeyboardInterrupt:
            logger.warning("Caught another ctrl-c. Killing process")
            proc.kill()
            proc.wait()
        except subprocess.TimeoutExpired:
            logger.warning("Subprocess did not exit, killing it...")
            proc.kill()
            proc.wait()

    logger.info("Process finished. Continuing with processing.")

    signal.signal(signal.SIGINT, ctrl_c_handler)

    if not args.no_camera:
        stop_video()

    # Ask for name and notes if not provided
    if args.name is not None and not args.name.strip():
        try:
            metadata["name"] = input("Name for this run: ")
            with open(metadata_file, "w") as f:
                json.dump(metadata, f, indent=4)
        except KeyboardInterrupt:
            pass

    if args.notes is not None and not args.notes.strip():
        try:
            metadata["notes"] = prompt("Notes for this run (ctrl-D to finish):\n> ",
                                       multiline=True,
                                       prompt_continuation=lambda *_ : "> ").strip()
            with open(metadata_file, "w") as f:
                json.dump(metadata, f, indent=4)
        except KeyboardInterrupt:
            pass

    if not args.no_process:
        # Send kinfer log
        local_log = Path("events.log").resolve()
        uuid_log = Path(KINFER_LOG_PATH / f"{run_id}.ndjson")

        if local_log.is_file():
            logger.debug("log file found: %s", local_log)
            moved_log = save_file(local_log, "kinfer_log.ndjson")
            if moved_log is not None:
                delete_last_line(moved_log)
        elif uuid_log.is_file():
            logger.debug("log file found: %s", uuid_log)
            moved_log = save_file(uuid_log, "kinfer_log.ndjson")
        else:
            logger.error("No log file found!")

        if args.candump:
            candump_proc.terminate()
            logger.debug("Stopped candump process")
            save_file(candump_path, "candump.log")

        if kinfer_file is not None:
            try:
                save_file(kinfer_file)
                logger.info("Saved kinfer file: %s", kinfer_file)

            except FileNotFoundError:
                logger.error("Kinfer file not found.")

    stop_sync_proc = subprocess.run(["klog-sync", "start"], check=True)
    if stop_sync_proc.returncode != 0:
        logger.error("Failed to restart klog-sync: %s", stop_sync_proc.stderr)
    else:
        logger.debug("Resumed klog-sync")

    trigger_file = run_dir / ".run_complete"

    subprocess.Popen(f"sleep 1 && touch {trigger_file}", shell=True, start_new_session=True)

@client.connect_callback()
def on_connect(client: mqtt.Client, userdata, flags, rc: int) -> None:
    topics = [
        ("logging/cameras/ack", 1),
        ("logging/cameras/started", 1),
    ]
    if rc == 0:
        logger.info("Connected to MQTT broker at %s:%d", client._host, client._port)
        for topic in topics:
            client.subscribe(topic)
    else:
        logger.error("Failed to connect to MQTT broker, return code %d", rc)
        sys.exit(1)

@client.message_callback()
def on_message(client: mqtt.Client, userdata: None, msg: mqtt.MQTTMessage) -> None:
    logger.info("Received message on %s: %s", msg.topic, msg.payload.decode())
    msg_json = json.loads(msg.payload.decode())

    if msg.topic == "logging/cameras/ack":
        cameras[msg_json["client"]] = False

    if msg.topic == "logging/cameras/started":
        cameras[msg_json["client"]] = True

def save_file(file: Path, name: str | None = None) -> Path | None:
    if file.is_file():
        logger.debug("Moving file %s to %s/%s", file, run_dir, name)

        run_dir.mkdir(parents=True, exist_ok=True)
        dest = Path(run_dir / (name if name else file.name))

        try:
            dest.write_bytes(file.read_bytes())
            return dest

        except Exception as e:
            logger.error("Failed to move file %s: %s", file, e)
            return None

    else:
        logger.error("File %s not found.", file)
        return None

def delete_last_line(file: Path) -> None:
    with open(file, "r+", encoding="utf-8") as f:
        f.seek(0, os.SEEK_END)
        pos = f.tell() - 1
        while pos > 0 and f.read(1) != "\n":
            pos -= 1
            f.seek(pos, os.SEEK_SET)
        if pos > 0:
            f.seek(pos, os.SEEK_SET)
            f.truncate()


def start_video() -> list[str] | None:
    msg = {"run_id": run_id, "robot_name": "kbot"}
    client.publish("logging/run/start", json.dumps(msg))
    time.sleep(5)
    logger.debug("cameras: %s", cameras)
    

def stop_video() -> None:
    msg = {"run_id": run_id, "robot_name": "kbot"}
    client.publish("logging/run/stop", json.dumps(msg))


def ctrl_c_handler(signum: int, frame: FrameType | None) -> None:
    logger.info("Caught ctrl-c. Stopping video and exiting. Run id was: %s", run_id)
    stop_video()
    subprocess.run(["klog-sync", "start"])
    sys.exit(1)


if __name__ == "__main__":
    main()
