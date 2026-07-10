"""Device drivers package.

This package provides the driver abstraction layer for the IoT platform.

Unified Architecture:
    DeviceDriver (abstract interface)
        ├── HighwaySDKDriver (highway_sdk based, pull/push mode)
        └── ProtocolAdapterDriver (legacy ProtocolAdapter, poll mode)

HighwaySDKDriver supports two modes:
    - Pull mode: Platform actively requests data via device.get_xxx()
    - Push mode: Device actively sends data (requires background listener)

Most CMS devices use pull mode (request-response).

Usage:
    # Get a driver for a device
    driver = DriverFactory.create(device, template)

    # Connect and manage lifecycle
    await driver.connect()
    await driver.write("brightness", 50)
    value = await driver.read("temperature")
    await driver.disconnect()
"""

from HighwayView.drivers.base import DeviceDriver
from HighwayView.drivers.registry import DriverRegistry

# Optional imports - only available when dependencies are installed
try:
    from HighwayView.drivers.highway_sdk import HighwaySDKDriver

    HIGHWAY_SDK_AVAILABLE = True
except ImportError:
    HighwaySDKDriver = None  # type: ignore[assignment,misc]
    HIGHWAY_SDK_AVAILABLE = False

from HighwayView.drivers.factory import DriverFactory
from HighwayView.drivers.protocol_adapter import ProtocolAdapterDriver

__all__ = [
    "HIGHWAY_SDK_AVAILABLE",
    "DeviceDriver",
    "DriverFactory",
    "DriverRegistry",
    "HighwaySDKDriver",
    "ProtocolAdapterDriver",
]
