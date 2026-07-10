"""TCP protocol adapter."""

import asyncio
import json
from typing import Any

from HighwayView.protocols.base import ProtocolAdapter


class TCPAdapter(ProtocolAdapter):
    """TCP protocol adapter for custom devices."""

    def __init__(self) -> None:
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.config: dict[str, Any] | None = None
        self.connected = False

    async def connect(self, config: dict[str, Any]) -> bool:
        """Connect to TCP device."""
        self.config = config
        host = config.get("host", "localhost")
        port = config.get("port", 8080)

        try:
            self.reader, self.writer = await asyncio.open_connection(host, port)
            self.connected = True
            return True
        except Exception:
            return False

    async def disconnect(self) -> None:
        """Disconnect from TCP device."""
        if self.writer:
            self.writer.close()
            await self.writer.wait_closed()
            self.connected = False

    async def read(self, point_config: dict[str, Any]) -> Any:
        """Read data from TCP connection."""
        if not self.reader:
            return None

        try:
            data = await asyncio.wait_for(
                self.reader.read(1024),
                timeout=point_config.get("timeout", 5.0),
            )
            if not data:
                return None

            text = data.decode().strip()
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
        except TimeoutError:
            return None
        except Exception:
            return None

    async def write(self, point_config: dict[str, Any], value: Any) -> bool:
        """Write data to TCP connection."""
        if not self.writer:
            return False

        try:
            if isinstance(value, (dict, list)):
                data = json.dumps(value).encode()
            else:
                data = str(value).encode()
            self.writer.write(data)
            await self.writer.drain()
            return True
        except Exception:
            return False

    async def is_connected(self) -> bool:
        """Check if connected to TCP device."""
        return self.connected
