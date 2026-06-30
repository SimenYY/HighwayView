"""ProtocolAdapterDriver - adapts legacy ProtocolAdapter to DeviceDriver interface.

This wraps the old ProtocolAdapter (MQTT, Modbus, HTTP, TCP, UDP, WebSocket)
to work with the new unified DeviceDriver interface.

Operates in POLL mode - system actively requests data at intervals.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from HighwayView.drivers.base import DeviceDriver
from HighwayView.protocols.base import ProtocolAdapter

logger = logging.getLogger(__name__)


class ProtocolAdapterDriver(DeviceDriver):
    """DeviceDriver adapter for legacy ProtocolAdapter implementations."""

    def __init__(
        self,
        adapter_cls: type[ProtocolAdapter],
        config: dict[str, Any],
        points: list[dict[str, Any]] | None = None,
    ):
        self._adapter_cls = adapter_cls
        self._config = config
        self._points = points or []
        self._adapter: ProtocolAdapter | None = None
        self._data_callback: Callable[[dict[str, Any]], None] | None = None

    @property
    def push_mode(self) -> bool:
        return False

    async def connect(self) -> bool:
        """Establish connection using the underlying adapter."""
        try:
            self._adapter = self._adapter_cls()
            result = await self._adapter.connect(self._config)
            if result:
                logger.info("Connected via %s", self._adapter_cls.__name__)
            else:
                logger.error("Connection failed via %s", self._adapter_cls.__name__)
            return result
        except Exception as e:
            logger.error("Connect failed via %s: %s", self._adapter_cls.__name__, e)
            return False

    async def disconnect(self) -> None:
        """Close connection using the underlying adapter."""
        if self._adapter:
            try:
                await self._adapter.disconnect()
                logger.info("Disconnected via %s", self._adapter_cls.__name__)
            except Exception as e:
                logger.error("Disconnect failed: %s", e)
            self._adapter = None

    async def is_connected(self) -> bool:
        """Check if connection is active."""
        if not self._adapter:
            return False
        try:
            return await self._adapter.is_connected()
        except Exception:
            return False

    async def read(self, point_address: str) -> Any:
        """Read a single data point using the underlying adapter.

        Args:
            point_address: The address of the data point.

        Returns:
            The value read from the device, or None if failed.
        """
        if not self._adapter:
            logger.error("Not connected")
            return None

        try:
            point_config = self._get_point_config(point_address)
            if point_config:
                value = await self._adapter.read(point_config)
                logger.debug("Read %s = %s", point_address, value)
                return value
            else:
                value = await self._adapter.read({"address": point_address})
                logger.debug("Read %s = %s", point_address, value)
                return value
        except Exception as e:
            logger.error("Read failed for %s: %s", point_address, e)
            return None

    async def write(self, point_address: str, value: Any) -> bool:
        """Write a value to a data point using the underlying adapter.

        Args:
            point_address: The address of the data point.
            value: The value to write.

        Returns:
            True if write succeeded, False otherwise.
        """
        if not self._adapter:
            logger.error("Not connected")
            return False

        try:
            point_config = self._get_point_config(point_address)
            if point_config:
                result = await self._adapter.write(point_config, value)
            else:
                result = await self._adapter.write({"address": point_address}, value)

            if result:
                logger.debug("Wrote %s = %s", point_address, value)
            else:
                logger.warning("Write failed for %s", point_address)
            return result
        except Exception as e:
            logger.error("Write failed for %s: %s", point_address, e)
            return False

    def set_data_callback(self, callback: Callable[[dict[str, Any]], None]) -> None:
        """Set callback for data events.

        For poll-mode protocols, this is used to report poll results.
        """
        self._data_callback = callback

    def _get_point_config(self, point_address: str) -> dict[str, Any] | None:
        """Find point configuration by address.

        Args:
            point_address: The address to search for.

        Returns:
            Point configuration dict if found, None otherwise.
        """
        for point in self._points:
            if point.get("address") == point_address:
                return point
        return None

    async def poll_all_points(self) -> dict[str, Any]:
        """Poll all configured points and return results.

        This is the main polling method for poll-mode devices.

        Returns:
            Dict of {point_address: value} for all polled points.
        """
        results = {}
        for point in self._points:
            address = point.get("address")
            if address:
                value = await self.read(address)
                if value is not None:
                    results[address] = value

        if results and self._data_callback:
            try:
                self._data_callback(results)
            except Exception as e:
                logger.error("Data callback failed: %s", e)

        return results