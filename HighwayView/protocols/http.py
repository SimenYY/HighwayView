"""HTTP protocol adapter for IoT devices."""

from typing import Any

import httpx

from HighwayView.protocols.base import ProtocolAdapter


class HTTPAdapter(ProtocolAdapter):
    """HTTP protocol adapter for REST API devices."""

    def __init__(self) -> None:
        self.client: httpx.AsyncClient | None = None
        self.config: dict[str, Any] | None = None
        self.connected = False

    async def connect(self, config: dict[str, Any]) -> bool:
        """Connect to HTTP device."""
        self.config = config
        base_url = config.get("base_url", "http://localhost")
        timeout = config.get("timeout", 10.0)

        try:
            self.client = httpx.AsyncClient(base_url=base_url, timeout=timeout)
            # Test connection with a simple request
            response = await self.client.get("/")
            self.connected = response.status_code < 500
            return self.connected
        except Exception:
            return False

    async def disconnect(self) -> None:
        """Disconnect from HTTP device."""
        if self.client:
            await self.client.aclose()
            self.connected = False

    async def read(self, point_config: dict[str, Any]) -> Any:
        """Read data from HTTP endpoint."""
        if not self.client:
            return None

        endpoint = point_config.get("endpoint", "/")
        method = point_config.get("method", "GET").upper()
        params = point_config.get("params", {})

        try:
            if method == "GET":
                response = await self.client.get(endpoint, params=params)
            elif method == "POST":
                response = await self.client.post(endpoint, json=params)
            else:
                return None

            if response.status_code == 200:
                return response.json()
            return None
        except Exception:
            return None

    async def write(self, point_config: dict[str, Any], value: Any) -> bool:
        """Write data to HTTP endpoint."""
        if not self.client:
            return False

        endpoint = point_config.get("endpoint", "/")
        method = point_config.get("method", "POST").upper()

        try:
            if method == "POST":
                response = await self.client.post(endpoint, json=value)
            elif method == "PUT":
                response = await self.client.put(endpoint, json=value)
            else:
                return False

            return response.status_code < 400
        except Exception:
            return False

    async def is_connected(self) -> bool:
        """Check if connected to HTTP device."""
        return self.connected
