"""UDP protocol adapter."""

import asyncio
import json
from typing import Any

from HighwayView.protocols.base import ProtocolAdapter


class UDPAdapter(ProtocolAdapter):
    """UDP protocol adapter for custom devices."""

    def __init__(self) -> None:
        self.transport: asyncio.DatagramTransport | None = None
        self.protocol: UDPProtocol | None = None
        self.config: dict[str, Any] | None = None
        self.connected = False
        self.last_data: Any = None

    async def connect(self, config: dict[str, Any]) -> bool:
        """Connect to UDP device."""
        self.config = config
        host = config.get("host", "localhost")
        port = config.get("port", 8080)

        try:
            loop = asyncio.get_running_loop()
            self.transport, self.protocol = await loop.create_datagram_endpoint(
                lambda: UDPProtocol(self),
                remote_addr=(host, port),
            )
            self.connected = True
            return True
        except Exception:
            return False

    async def disconnect(self) -> None:
        """Disconnect from UDP device."""
        if self.transport:
            self.transport.close()
            self.connected = False

    async def read(self, point_config: dict[str, Any]) -> Any:
        """Read data from UDP connection."""
        timeout = point_config.get("timeout", 5.0)
        try:
            await asyncio.sleep(timeout)
            if self.last_data:
                data = self.last_data
                self.last_data = None
                return data
            return None
        except Exception:
            return None

    async def write(self, point_config: dict[str, Any], value: Any) -> bool:
        """Write data to UDP connection."""
        if not self.transport:
            return False

        try:
            if isinstance(value, (dict, list)):
                data = json.dumps(value).encode()
            else:
                data = str(value).encode()
            self.transport.sendto(data)
            return True
        except Exception:
            return False

    async def is_connected(self) -> bool:
        """Check if connected to UDP device."""
        return self.connected


class UDPProtocol(asyncio.DatagramProtocol):
    """UDP protocol handler."""

    def __init__(self, adapter: UDPAdapter) -> None:
        self.adapter = adapter

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        """Handle received UDP datagram."""
        try:
            text = data.decode().strip()
            try:
                self.adapter.last_data = json.loads(text)
            except json.JSONDecodeError:
                self.adapter.last_data = text
        except Exception:  # noqa: S110
            pass
