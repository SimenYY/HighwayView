"""DriverFactory - creates DeviceDriver instances based on device protocol.

Refactored: Device now stores protocol_type directly (no template indirection).

Usage:
    driver = DriverFactory.create(device)
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from HighwayView.drivers.base import DeviceDriver
from HighwayView.drivers.registry import DriverRegistry
from HighwayView.protocols.base import ProtocolRegistry

if TYPE_CHECKING:
    from HighwayView.db.models.iot import Device

logger = logging.getLogger(__name__)


class DriverFactory:
    """Factory for creating DeviceDriver instances."""

    @classmethod
    def create(cls, device: Device) -> DeviceDriver | None:
        """Create a DeviceDriver based on the device's protocol type.

        Args:
            device: The device model instance (has protocol_type + config).

        Returns:
            DeviceDriver instance, or None if protocol not supported.
        """
        protocol_type = device.protocol_type.value
        config = device.config or {}

        # Try highway_sdk drivers first (CMS vendor protocols)
        if DriverRegistry.has(protocol_type):
            return cls._create_highway_sdk_driver(protocol_type, config)

        # Fall back to legacy ProtocolAdapter
        if ProtocolRegistry.get(protocol_type):
            return cls._create_protocol_adapter_driver(device, protocol_type, config)

        logger.error("No driver found for protocol: %s", protocol_type)
        return None

    @classmethod
    def _create_highway_sdk_driver(
        cls,
        protocol_type: str,
        config: dict[str, Any],
    ) -> DeviceDriver | None:
        """Create a HighwaySDKDriver for highway_sdk based protocols."""
        try:
            from HighwayView.drivers.highway_sdk import HighwaySDKDriver
        except ImportError:
            logger.error("highway_sdk is not installed")
            return None

        # Extract vendor name from protocol_type (e.g., "cms_dianming" -> "dianming")
        if protocol_type.startswith("cms_"):
            vendor = protocol_type[4:]  # Remove "cms_" prefix
        else:
            logger.error("Invalid highway_sdk protocol type: %s", protocol_type)
            return None

        host = config.get("host", "127.0.0.1")
        port = config.get("port", 502)

        return HighwaySDKDriver(
            vendor=vendor,
            host=host,
            port=port,
            config=config,
        )

    @classmethod
    def _create_protocol_adapter_driver(
        cls,
        device: Device,
        protocol_type: str,
        config: dict[str, Any],
    ) -> DeviceDriver | None:
        """Create a ProtocolAdapterDriver for legacy protocols."""
        from HighwayView.drivers.protocol_adapter import ProtocolAdapterDriver

        adapter_cls = ProtocolRegistry.get(protocol_type)
        if not adapter_cls:
            logger.error("ProtocolAdapter not found for: %s", protocol_type)
            return None

        # Get configured data points for polling
        points = []
        for point in device.points:
            points.append(
                {
                    "address": point.address,
                    "data_type": point.data_type,
                    "name": point.name,
                    "unit": point.unit,
                }
            )

        return ProtocolAdapterDriver(
            adapter_cls=adapter_cls,
            config=config,
            points=points,
        )
