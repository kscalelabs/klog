import time
import sys
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from pathlib import Path
from .make_rerun import make_rerun
import logging
import colorlogging
from collections import defaultdict
from .systemd_utils import systemd_service
import socket
import paho.mqtt.client as mqtt
import json
from .config import load_config
from dataclasses import dataclass
from datetime import datetime as dt
from state import GlobalState, KlogDeviceType

# Set up logger for this module
logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

LOG_DIR = None

hostname = socket.gethostname()

client = mqtt.Client(client_id=hostname)

state = GlobalState()

@systemd_service("klog-server", "Klog Server Service")
def main():
    cfg = load_config()
    LOG_DIR = cfg["log_dir"]
    client.connect(cfg["mqtt_host"], cfg["mqtt_port"], keepalive=60)
    client.subscribe("#", 1) # Subscribe to all topics for debugging
    client.start_loop()

@client.connect_callback()
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logger.info("Connected to MQTT broker.")
    else:
        logger.error("Failed to connect to MQTT broker, return code %d", rc)
        sys.exit(1)

@client.message_callback()
def on_message(client, userdata, msg: mqtt.MQTTMessage):
    logger.info("Received message on %s: %s", msg.topic, msg.payload.decode())
    try:
        msg_json = json.loads(msg.payload.decode())
    except json.JSONDecodeError:
        logger.error("Failed to decode JSON from message: %s", msg.payload.decode())
        return

    if msg.topic == "logging/run/start":
        state.start_run(robot=msg_json.get("device"), run_id=msg_json.get("run_id"))
    elif msg.topic == "logging/run/stop":
        state.stop_run(robot=msg_json.get("device"), run_id=msg_json.get("run_id"))
    elif msg.topic == "device/register":
        state.register_device(dev_id=msg_json.get("device"), dev_type=KlogDeviceType(msg_json.get("type")), description=msg_json.get("description"))
    elif msg.topic.startswith("device/status/"):
        state.update_status(name=msg_json.get("device"), status=msg_json.get("status"), disconnect_type=msg_json.get("disconnect_type"))
    elif msg.topic.startswith("logging/collection_state/"):
        state.update_collection_state(
            name=msg_json.get("device"),
            state=msg_json.get("collection_state"),
            run_id=msg_json.get("run_id"),
            failure_type=msg_json.get("failure_type")
        )
    elif msg.topic.startswith("logging/sync_state/"):
        state.update_sync_state(
            name=msg_json.get("device"),
            state=msg_json.get("sync_state"),
            run_id=msg_json.get("run_id"),
            failure_type=msg_json.get("failure_type")
        )
