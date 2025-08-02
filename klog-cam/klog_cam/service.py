import paho.mqtt.client as mqtt
import logging
import colorlogging
from .systemd_utils import systemd_service
from .camera import *
import json
import socket

# Set up logger for this module
logger = logging.getLogger(__name__)
colorlogging.configure(
    logger=logger,
    remove_existing_handlers=True,
    hide_if_not_interactive=False,
    level=logging.DEBUG,
)

BROKER_HOST = "klog"
BROKER_PORT = 1883
TOPICS = [
        ("logging/run/start", 1),
    ]

hostname = socket.gethostname()

client = mqtt.Client(client_id=hostname)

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


@client.message_callback()
def on_message(client, userdata, msg: mqtt.MQTTMessage):
    logger.info("Received message on %s: %s", msg.topic, msg.payload.decode())
    msg_json = json.loads(msg.payload.decode())
    if msg.topic == "logging/run/start":
        logger.debug("Recieved start command.")
        client.publish("logging/cameras/ack", json.dumps({"client": hostname}))
        start_recording(msg_json["run_id"])
        logger.debug("started recording. sending started message")
        client.publish("logging/cameras/started", json.dumps({"client": hostname}))
    elif msg.topic == "logging/run/stop":
        logger.debug("Recieved stop command.")
        stop_recording()
        logger.debug("stopped recording. sending stopped message")
        client.publish("logging/cameras/stopped", json.dumps({"client": hostname}))

@systemd_service("klog-cam")
def main():
    client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
    client.loop_forever()


if __name__ == "__main__":
    main()
