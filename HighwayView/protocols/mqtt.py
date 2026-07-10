"""MQTT protocol adapter."""

import asyncio
import json
from typing import Any

import aiomqtt

from HighwayView.protocols.base import ProtocolAdapter


class MQTTAdapter(ProtocolAdapter):
    """MQTT protocol adapter for IoT devices."""

    def __init__(self) -> None:
        self.client: aiomqtt.Client | None = None
        self.config: dict[str, Any] | None = None
        self.connected = False

    async def connect(self, config: dict[str, Any]) -> bool:
        """Connect to MQTT broker."""
        self.config = config
        host = config.get("host", "localhost")
        port = config.get("port", 1883)
        username = config.get("username")
        password = config.get("password")

        try:
            self.client = aiomqtt.Client(
                hostname=host,
                port=port,
                username=username,
                password=password,
            )
            await self.client.__aenter__()
            self.connected = True
            return True
        except Exception:
            return False

    async def disconnect(self) -> None:
        """Disconnect from MQTT broker."""
        if self.client:
            await self.client.__aexit__(None, None, None)
            self.connected = False

    async def read(self, point_config: dict[str, Any]) -> Any:
        """Subscribe to MQTT topic and return first message."""
        if not self.client:
            return None
        topic = point_config.get("topic")
        if not topic:
            return None

        await self.client.subscribe(topic)

        async def _wait_for_message() -> Any:
            async for message in self.client.messages:  # type: ignore[union-attr]
                payload = message.payload.decode()
                try:
                    return json.loads(payload)
                except Exception:
                    return payload
            return None  # unreachable — messages iterator is infinite

        try:
            return await asyncio.wait_for(_wait_for_message(), timeout=10.0)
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
            await self.client.publish(topic, payload=payload)
            return True
        except Exception:
            return False

    async def is_connected(self) -> bool:
        """Check if connected to MQTT broker."""
        return self.connected
