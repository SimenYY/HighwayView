"""DriverFactory - creates DeviceDriver instances based on device template.

This factory determines which driver type to create based on the protocol type:
- VMS vendor protocols (vms_*) → HighwaySDKDriver
- Generic protocols (mqtt, modbus_tcp, tcp, etc.) → ProtocolAdapterDriver

Usage:
    driver = DriverFactory.create(device, template)
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from HighwayView.drivers.base import DeviceDriver
from HighwayView.drivers.registry import DriverRegistry
from HighwayView.protocols.base import ProtocolRegistry

if TYPE_CHECKING:
    from HighwayView.db.models.iot import Device, DeviceTemplate

logger = logging.getLogger(__name__)


class DriverFactory:
    """Factory for creating DeviceDriver instances."""

    @classmethod
    def create(
        cls, device: "Device", template: "DeviceTemplate"
    ) -> DeviceDriver | None:
        """Create a DeviceDriver based on the device's protocol type.

        Args:
            device: The device model instance.
            template: The device template model instance.

        Returns:
            DeviceDriver instance, or None if protocol not supported.
        """
        protocol_type = template.protocol.value
        config = device.config or {}

        # Try highway_sdk drivers first (VMS vendor protocols)
        if DriverRegistry.has(protocol_type):
            return cls._create_highway_sdk_driver(
                device, template, protocol_type, config
            )

        # Fall back to legacy ProtocolAdapter
        if ProtocolRegistry.get(protocol_type):
            return cls._create_protocol_adapter_driver(
                device, template, protocol_type, config
            )

        logger.error("No driver found for protocol: %s", protocol_type)
        return None

    @classmethod
    def _create_highway_sdk_driver(
        cls,
        device: "Device",
        template: "DeviceTemplate",
        protocol_type: str,
        config: dict,
    ) -> DeviceDriver | None:
        """Create a HighwaySDKDriver for highway_sdk based protocols.

        The new HighwaySDKDriver uses vendor name instead of protocol class,
        and supports both pull mode (request-response) and push mode (active reporting).
        """
        try:
            from HighwayView.drivers.highway_sdk import HighwaySDKDriver
        except ImportError:
            logger.error("highway_sdk is not installed")
            return None

        # Extract vendor name from protocol_type (e.g., "vms_dianming" -> "dianming")
        if protocol_type.startswith("vms_"):
            vendor = protocol_type[4:]  # Remove "vms_" prefix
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
        device: "Device",
        template: "DeviceTemplate",
        protocol_type: str,
        config: dict,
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
