import paho.mqtt.client as mqtt
import logging
import json
import sys
from .state import GlobalState

logger = logging.getLogger(__name__)

class MqttManager:
    def __init__(self, state: GlobalState, client_id: str):
        self.client = mqtt.Client(client_id=client_id)
        self.state = state
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to MQTT broker.")
            # Subscribing in on_connect() means that if we lose the connection and
            # reconnect then subscriptions will be renewed.
            client.subscribe("#", 1) # Subscribe to all topics for debugging
        else:
            logger.error(f"Failed to connect to MQTT broker, return code {rc}")
            sys.exit(1)

    def _on_message(self, client, userdata, msg: mqtt.MQTTMessage):
        logger.info("Received message on %s: %s", msg.topic, msg.payload.decode())
        try:
            msg_json = json.loads(msg.payload.decode())
        except json.JSONDecodeError:
            logger.error("Failed to decode JSON from message: %s", msg.payload.decode())
            return

        if msg.topic == "logging/run/start":
            self.state.start_run(robot=msg_json.get("device"), run_id=msg_json.get("run_id"))
        elif msg.topic == "logging/run/stop":
            self.state.stop_run(robot=msg_json.get("device"), run_id=msg_json.get("run_id"))
        elif msg.topic == "device/register":
            self.state.register_device(dev_id=msg_json.get("device"), dev_type_str=msg_json.get("type"), description=msg_json.get("description"))
        elif msg.topic.startswith("device/status/"):
            self.state.update_status(name=msg_json.get("device"), status=msg_json.get("status"), disconnect_type=msg_json.get("disconnect_type"))
        elif msg.topic.startswith("logging/collection_state/"):
            self.state.update_collection_state(
                name=msg_json.get("device"),
                state=msg_json.get("collection_state"),
                run_id=msg_json.get("run_id"),
                failure_type=msg_json.get("failure_type")
            )
        elif msg.topic.startswith("logging/sync_state/"):
            self.state.update_sync_state(
                name=msg_json.get("device"),
                state=msg_json.get("sync_state"),
                run_id=msg_json.get("run_id"),
                failure_type=msg_json.get("failure_type")
            )

    def start(self, host: str, port: int, keepalive: int = 60):
        self.client.connect(host, port, keepalive)
        self.client.loop_forever()

    def publish(self, topic: str, payload: str, qos: int = 1, retain: bool = False):
        self.client.publish(topic, payload, qos=qos, retain=retain)
