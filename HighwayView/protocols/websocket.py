"""WebSocket protocol adapter for IoT devices."""

import asyncio
import contextlib
import json
from typing import Any

import websockets

from HighwayView.protocols.base import ProtocolAdapter


class WebSocketAdapter(ProtocolAdapter):
    """WebSocket protocol adapter for real-time devices."""

    def __init__(self) -> None:
        self.websocket: Any | None = None
        self.config: dict[str, Any] | None = None
        self.connected = False
        self.receive_task: asyncio.Task[None] | None = None
        self.last_message: Any = None

    async def connect(self, config: dict[str, Any]) -> bool:
        """Connect to WebSocket device."""
        self.config = config
        url = config.get("url", "ws://localhost:8080")

        try:
            self.websocket = await websockets.connect(url)
            self.connected = True
            # Start background task to receive messages
            self.receive_task = asyncio.create_task(self._receive_loop())
            return True
        except Exception:
            return False

    async def _receive_loop(self) -> None:
        """Background task to receive messages."""
        try:
            while self.connected and self.websocket:
                message = await self.websocket.recv()
                try:
                    self.last_message = json.loads(message)
                except json.JSONDecodeError:
                    self.last_message = message
        except Exception:  # noqa: S110
            pass

    async def disconnect(self) -> None:
        """Disconnect from WebSocket device."""
        self.connected = False
        if self.receive_task:
            self.receive_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.receive_task
        if self.websocket:
            await self.websocket.close()

    async def read(self, point_config: dict[str, Any]) -> Any:
        """Read last received message."""
        timeout = point_config.get("timeout", 5.0)
        start = asyncio.get_event_loop().time()

        # Wait for a new message
        while asyncio.get_event_loop().time() - start < timeout:
            if self.last_message is not None:
                msg = self.last_message
                self.last_message = None
                return msg
            await asyncio.sleep(0.1)

        return None

    async def write(self, point_config: dict[str, Any], value: Any) -> bool:
        """Send message to WebSocket."""
        if not self.websocket:
            return False

        try:
            if isinstance(value, (dict, list)):
                message = json.dumps(value)
            else:
                message = str(value)

            await self.websocket.send(message)
            return True
        except Exception:
            return False

    async def is_connected(self) -> bool:
        """Check if connected to WebSocket device."""
        return self.connected
