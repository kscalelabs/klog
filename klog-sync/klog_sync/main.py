import socket
import paho.mqtt.client as mqtt
import json
import os
from .SyncManager import SyncManager
from .config import load_config
from .systemd_utils import systemd_service
import logging
import colorlogging
from pathlib import Path
import sys

logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

hostname = socket.gethostname()

TOPICS = [
        ("logging/run/start", 1),
        ("logging/run/stop", 1),
    ]

client = mqtt.Client(client_id=hostname)

syncer: SyncManager = SyncManager()

@systemd_service("klog-sync", description="Klog sync daemon")
def main():
    global syncer
    cfg = load_config()
    client.connect(cfg["mqtt_host"], cfg["mqtt_port"], keepalive=60)

    src = Path(cfg["source_dir"]).expanduser().resolve()
    dst = f"rsync://{cfg['remote_user']}@{cfg['remote_host']}/{cfg['rsync_module']}"
    os.chdir(src)
    
    syncer.new(cfg["source_dir"], dst,
                         cfg["max_dir_size"], cfg["min_remaining_disk_space"])
    
    client.loop_forever()

@client.message_callback()
def on_message(client, userdata, msg: mqtt.MQTTMessage):
    logger.info("Received message on %s: %s", msg.topic, msg.payload.decode())
    msg_json = json.loads(msg.payload.decode())
    
    if msg.topic == "logging/run/start":
        logger.debug("Run started: %s", msg.payload.decode())
        syncer.pause()
    elif msg.topic == "logging/run/stop":
        logger.debug("Run stopped: %s", msg.payload.decode())
        syncer.queue(msg_json["run_id"])
        syncer.sync()
    
@client.connect_callback()
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logger.info("Connected to MQTT broker at %s:%d", client._host, client._port)
    else:
        logger.error("Failed to connect to MQTT broker, return code %d", rc)
        sys.exit(1)

if __name__ == "__main__":
    main()
