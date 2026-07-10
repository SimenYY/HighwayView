"""MQTT protocol adapter."""

import asyncio
import json
from typing import Any

import paho.mqtt.client as mqtt

from HighwayView.protocols.base import ProtocolAdapter


class MQTTAdapter(ProtocolAdapter):
    """MQTT protocol adapter for IoT devices."""

    def __init__(self) -> None:
        self.client: mqtt.Client | None = None
        self.config: dict[str, Any] | None = None
        self.connected = False
        self.subscriptions: dict[str, Any] = {}

    async def connect(self, config: dict[str, Any]) -> bool:
        """Connect to MQTT broker."""
        self.config = config
        host = config.get("host", "localhost")
        port = config.get("port", 1883)
        username = config.get("username")
        password = config.get("password")

        self.client = mqtt.Client(protocol=mqtt.MQTTv311)
        if username:
            self.client.username_pw_set(username, password)

        try:
            self.client.connect(host, port, keepalive=60)
            self.client.loop_start()
            self.connected = True
            return True
        except Exception:
            return False

    async def disconnect(self) -> None:
        """Disconnect from MQTT broker."""
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
            self.connected = False

    async def read(self, point_config: dict[str, Any]) -> Any:
        """Subscribe to MQTT topic and return last message."""
        if not self.client:
            return None
        topic = point_config.get("topic")
        if not topic:
            return None

        future: asyncio.Future[Any] = asyncio.Future()

        def on_message(client: Any, userdata: Any, msg: Any) -> None:
            if msg.topic == topic and not future.done():
                try:
                    payload = json.loads(msg.payload.decode())
                    future.set_result(payload)
                except Exception:
                    future.set_result(msg.payload.decode())

        self.client.on_message = on_message
        self.client.subscribe(topic)

        try:
            return await asyncio.wait_for(future, timeout=10.0)
        except TimeoutError:
            return None

    async def write(self, point_config: dict[str, Any], value: Any) -> bool:
        """Publish value to MQTT topic."""
        if not self.client:
            return False
        topic = point_config.get("topic")
        if not topic:
            return False

        try:
            payload = json.dumps(value) if not isinstance(value, str) else value
            self.client.publish(topic, payload)
            return True
        except Exception:
            return False

    async def is_connected(self) -> bool:
        """Check if connected to MQTT broker."""
        return self.connected
