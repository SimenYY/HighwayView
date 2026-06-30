"""Unified DeviceDriver interface for all device communication protocols.

This abstracts both:
- highway_sdk based protocols (VMS vendors, push mode)
- Legacy ProtocolAdapter based protocols (MQTT, Modbus, HTTP, poll mode)

All drivers must implement this interface.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any


class DeviceDriver(ABC):
    """Unified interface for device communication.

    Drivers operate in one of two modes:
    - PUSH mode: Device sends data autonomously (e.g., VMS vendors via highway_sdk)
    - POLL mode: System requests data at intervals (e.g., Modbus, HTTP)

    Write operations are always request-response.
    """

    @abstractmethod
    async def connect(self) -> bool:
        """Establish connection to device.

        Returns:
            True if connection succeeded, False otherwise.
        """
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection to device."""
        pass

    @abstractmethod
    async def is_connected(self) -> bool:
        """Check if device is currently connected."""
        pass

    @abstractmethod
    async def read(self, point_address: str) -> Any:
        """Read a single data point from device.

        For POLL mode protocols: actively requests data from device.
        For PUSH mode protocols: returns the last cached value (if available).

        Args:
            point_address: The address/identifier of the data point.

        Returns:
            The value read from the device, or None if failed.
        """
        pass

    @abstractmethod
    async def write(self, point_address: str, value: Any) -> bool:
        """Write a value to a data point on device.

        Args:
            point_address: The address/identifier of the data point.
            value: The value to write.

        Returns:
            True if write succeeded, False otherwise.
        """
        pass

    @property
    @abstractmethod
    def push_mode(self) -> bool:
        """Return True if this driver operates in push mode."""
        pass

    def set_data_callback(self, callback: Callable[[dict[str, Any]], None]) -> None:
        """Set callback for push-mode data events.

        Called when device sends data in push mode.
        Default implementation does nothing for poll-mode drivers.

        Args:
            callback: Function to call with {point_address: value} dict.
        """
        pass