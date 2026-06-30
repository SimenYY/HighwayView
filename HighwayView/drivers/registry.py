"""Driver registry for the IoT platform.

Maps protocol_type (from DeviceTemplate.protocol) to highway_sdk vendor names.
The new architecture uses highway_sdk's VendorRegistry directly.

Usage:
    # Check if protocol is a highway_sdk driver
    if DriverRegistry.has("vms_dianming"):
        vendor = DriverRegistry.get_vendor("vms_dianming")  # "dianming"
    
    # List all registered drivers
    for proto_type, vendor in DriverRegistry.list():
        print(f"{proto_type}: {vendor}")
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# Protocol type → vendor name mapping
# e.g., "vms_dianming" → "dianming"
_DRIVER_MAP: dict[str, str] = {}


class DriverRegistry:
    """Registry of highway_sdk vendor drivers by protocol_type.
    
    This registry maps platform protocol types to highway_sdk vendor names.
    The actual device classes are managed by highway_sdk's VendorRegistry.
    """

    @classmethod
    def register(cls, protocol_type: str, vendor: str) -> None:
        """Register a driver.

        Args:
            protocol_type: Unique identifier (e.g. "vms_dianming").
            vendor: Vendor name in highway_sdk (e.g. "dianming").
        """
        _DRIVER_MAP[protocol_type] = vendor
        logger.debug(
            "Registered driver: %s → %s", protocol_type, vendor
        )

    @classmethod
    def get_vendor(cls, protocol_type: str) -> str | None:
        """Get vendor name by protocol_type.

        Returns:
            The vendor name, or None if not registered.
        """
        return _DRIVER_MAP.get(protocol_type)

    @classmethod
    def list(cls) -> list[tuple[str, str]]:
        """List all registered drivers.

        Returns:
            List of (protocol_type, vendor) tuples.
        """
        return list(_DRIVER_MAP.items())

    @classmethod
    def has(cls, protocol_type: str) -> bool:
        """Check if a protocol_type is registered."""
        return protocol_type in _DRIVER_MAP


# Register all highway_sdk VMS drivers
def _register_builtin_drivers() -> None:
    """Register built-in highway_sdk drivers."""
    drivers = [
        ("vms_dianming", "dianming"),
        ("vms_fenghai", "fenghai"),
        ("vms_sanxi", "sansi"),
        ("vms_nova", "nova"),
        ("vms_xianke", "xianke"),
        ("vms_jinxiao", "jinxiao"),
    ]
    for protocol_type, vendor in drivers:
        DriverRegistry.register(protocol_type, vendor)


_register_builtin_drivers()
