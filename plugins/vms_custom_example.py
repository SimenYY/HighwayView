"""Example custom VMS device driver plugin.

This plugin demonstrates how to create a custom device driver
that can be dynamically loaded by the HighwayView platform.

To use this plugin:
1. Upload it via POST /api/plugins/upload
2. Create a device template with protocol_type = "vms_custom_example"
3. Create a device using that template

The driver follows the highway_sdk Protocol interface:
- on_message_parsed(tags) - handles incoming data
- set_{point_address}(value) - handles write operations
"""

from __future__ import annotations

import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

PLUGIN_METADATA = {
    "name": "vms_custom_example",
    "version": "1.0.0",
    "protocol_type": "vms_custom_example",
    "driver_class": "VmsCustomProtocol",
    "module_name": "vms_custom_example",
    "author": "Example Corp",
    "description": "Example custom VMS device driver for demonstration",
    "requires_highway_sdk": True,
    "dependencies": [],
}


class VmsCustomProtocol:
    """Example VMS protocol implementation.

    This simulates a VMS device that supports:
    - Reading brightness level
    - Reading temperature
    - Writing brightness level
    """

    def __init__(self) -> None:
        self._callback = None
        self._brightness = 50
        self._temperature = 25
        logger.info("VmsCustomProtocol initialized")

    def on_message_parsed(self, tags: Dict[str, Any]) -> None:
        """Handle parsed message tags from the device.

        In a real implementation, this would be called by highway_sdk
        when data is received from the device.

        Args:
            tags: Dictionary of {point_address: value} pairs.
        """
        logger.debug("Received tags: %s", tags)
        if self._callback:
            self._callback(tags)

    def set_data_callback(self, callback) -> None:
        """Set callback for data events.

        Args:
            callback: Function to call with {point_address: value} dict.
        """
        self._callback = callback
        logger.info("Data callback set")

    def set_brightness(self, value: int) -> bool:
        """Set brightness level (write operation).

        Args:
            value: Brightness level (0-100).

        Returns:
            True if successful.
        """
        if 0 <= value <= 100:
            self._brightness = value
            logger.info("Brightness set to %d", value)

            if self._callback:
                self._callback({"brightness": self._brightness})
            return True
        logger.error("Invalid brightness value: %d", value)
        return False

    def set_temperature(self, value: float) -> bool:
        """Set temperature (write operation).

        Note: In real VMS devices, temperature is usually read-only.
        This is just for demonstration.

        Args:
            value: Temperature in Celsius.

        Returns:
            True if successful.
        """
        self._temperature = value
        logger.info("Temperature set to %.1f", value)

        if self._callback:
            self._callback({"temperature": self._temperature})
        return True


def setup() -> None:
    """Plugin setup hook - runs when plugin is loaded."""
    logger.info("VmsCustomExample plugin loaded")


def teardown() -> None:
    """Plugin teardown hook - runs when plugin is unloaded."""
    logger.info("VmsCustomExample plugin unloaded")
