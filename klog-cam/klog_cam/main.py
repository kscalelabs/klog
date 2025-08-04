import paho.mqtt.client as mqtt
import logging
import colorlogging
from .systemd_utils import systemd_service
from .camera import *
import json
import socket
import sys
import threading
import time
import signal

# Set up logger for this module
logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

hostname = socket.gethostname()

BROKER_HOST = "klog"
BROKER_PORT = 1883
TOPICS = [
        ("logging/run/start", 1),
        ("logging/run/stop", 1),
        (f"logging/run/stop", 1),
    ]

client = mqtt.Client(client_id=hostname)
client.will_set(f"device/{hostname}/status", json.dumps({
    "device": hostname,
    "status": "offline",
    "disconnect_type": "unexpected"}), qos=1, retain=True)

class MessageEvent():
    msg: mqtt.MQTTMessage | None = None
    event: threading.Event = threading.Event()

registered = MessageEvent()

@systemd_service("klog-cam")
def main():
    client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
    client.loop_start()
    register()
    signal.signal(signal.SIGTERM, shutdown)
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...")
        shutdown()

def register():
    registration_msg = {
            "device": hostname,
            "type": "klog-cam",
            "version": "0.1.0", # TODO may be overkill
            # "cameras": 2, TODO make this work
        }
    client.publish("devices/register/klog-cam", json.dumps(registration_msg))
    registered.event.wait(timeout=10)
    if registered.msg is None:
        logger.error("Failed to register with klog: No response received")
        sys.exit(1)
    else:
        msg_json = json.loads(registered.msg.payload.decode())

        if msg_json.get("status") == "confirmed":
            logger.info("Sucessfully registered with klog")

        else:
            logger.error("Failed to register with klog: %s", msg_json.get("failure_type"))
            sys.exit(1)

def shutdown():
    logger.info("Shutting down klog-cam")
    stop_recording()
    send_disconnect()
    client.disconnect()

def send_state(state: str, run_id: str):
    state_msg = {
        "device": hostname,
        "status": state,
        "run_id": run_id
    }
    client.publish(f"logging/{hostname}/state", json.dumps(state_msg), qos=1)

def send_online():
    online_msg = {
        "device": hostname,
        "status": "online",
    }
    client.publish(f"device/{hostname}/status", json.dumps(online_msg), qos=1, retain=True)

def send_disconnect():
    disconnect_msg = {
        "device": hostname,
        "status": "offline",
        "disconnect_type": "stopped"
    }
    client.publish(f"device/{hostname}/status", json.dumps(disconnect_msg), qos=1, retain=True)

@client.message_callback()
def on_message(client, userdata, msg: mqtt.MQTTMessage):
    logger.info("Received message on %s: %s", msg.topic, msg.payload.decode())
    msg_json = json.loads(msg.payload.decode())

    if msg.topic == f"device/{hostname}/checkhealth":
        send_online()

    elif msg.topic == f"device/{hostname}/registered":
        registered.event.set()
        registered.msg = msg

    elif msg.topic == "logging/run/start":
        logger.debug("Recieved start command. Starting cameras for run_id: %s", msg_json["run_id"])

        send_state("starting", msg_json["run_id"])
        start_recording(msg_json["run_id"])
        send_state("collecting", msg_json["run_id"])

    elif msg.topic == "logging/run/stop":
        logger.debug("Recieved stop command.")
        stop_recording()
        logger.debug("stopped recording. sending stopped message")
        send_state("done", msg_json["run_id"])

@client.connect_callback()
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logger.info("Connected to MQTT broker at %s:%d", BROKER_HOST, BROKER_PORT)
        # Subscribe to topics
        for topic, qos in TOPICS:
            client.subscribe(topic, qos)
            print(f"Subscribed to {topic} with QoS {qos}")
    else:
        logger.error("Failed to connect to MQTT broker, return code %d", rc)

if __name__ == "__main__":
    main()
