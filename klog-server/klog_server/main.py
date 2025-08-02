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

# Set up logger for this module
logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

# TODO please please pleas make this state manager better
deployment = {}

LOG_DIR = Path("/mnt/klog1")

BROKER_HOST = "klog"
BROKER_PORT = 1883

hostname = socket.gethostname()

client = mqtt.Client(client_id=hostname)

@systemd_service("klog-server", "Klog Server Service")
def main():
    client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
    client.subscribe("#", 1) # Subscribe to all topics for debugging

@client.connect_callback()
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logger.info("Connected to MQTT broker at %s:%d", BROKER_HOST, BROKER_PORT)
    else:
        logger.error("Failed to connect to MQTT broker, return code %d", rc)

@client.message_callback()
def on_message(client, userdata, msg: mqtt.MQTTMessage):
    logger.info("Received message on %s: %s", msg.topic, msg.payload.decode())
    msg_json = json.loads(msg.payload.decode())
    if msg.topic == "logging/run/start":
        logger.debug("Run started: %s", msg.payload.decode())
        run_id = msg_json["run_id"]
        deployment["run_id"] = run_id
        deployment["status"] = "running"

    elif msg.topic == "graveyard"
        logger.debug("somebody dead: %s", msg.payload.decode())
        list(deployments.items())[-1]

    elif msg.topic == "logging/run/stop":
        logger.debug("Run ended: %s", msg.payload.decode())
        deployment["status"] = "ended"

class EventHandler(FileSystemEventHandler):
    last_processed = defaultdict(lambda: 0.0)
    cooldown = 5

    def __init__(self, dir: Path):
        super().__init__()
        self.dir: Path = dir

    def poll(self, event):
        src = Path(event.src_path)

        if src.resolve() == LOG_DIR.resolve():
            return

        run_id = src.resolve().relative_to(LOG_DIR.resolve()).parts[0]
        run_dir = LOG_DIR / run_id

        if time.time() - self.last_processed[run_id] < self.cooldown * 2:
            logger.warning(f"Skipping processing for {run_id} as it was processed recently.")
            return
        
        time.sleep(1)

        try:
            if (run_dir / 'kinfer_log.ndjson').exists():
                logger.info(f"Detected kinfer_log.ndjson in {run_dir}, running make_rerun.")
                make_rerun(run_dir, 'kbot')
                self.last_processed[run_id] = time.time()

            else:
                logger.info(f"No kinfer_log.ndjson found in {run_dir}, skipping make_rerun.")

        except PermissionError:
            logger.error(f"Permission denied while accessing {run_dir}")
            return

    def on_closed(self, event):
        logger.debug(f"File closed: {event.src_path}")
        self.poll(event)

    def on_moved(self, event):
        logger.debug(f"File moved: {event.src_path} to {event.dest_path}")
        self.poll(event)
