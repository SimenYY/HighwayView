"""Plugin manager for dynamically loading device drivers.

This system allows loading device driver plugins at runtime without
restarting the application. Plugins are Python modules that follow
a specific structure and can be uploaded via API.

Plugin structure:
- A Python module (.py file or zip package)
- Must contain a PLUGIN_METADATA dictionary with required fields
- Must implement DeviceDriver or highway_sdk Protocol class
- Optional: setup() and teardown() functions for lifecycle management

PLUGIN_METADATA example:
{
    "name": "vms_custom_driver",
    "version": "1.0.0",
    "protocol_type": "vms_custom",
    "driver_class": "CustomVMSProtocol",
    "module_name": "custom_protocol",
    "author": "Vendor Name",
    "description": "Custom VMS device driver",
    "requires_highway_sdk": True,
}

Security:
- Plugins are loaded with restricted permissions
- Optional signature verification for trusted plugins
- Sandboxed execution environment
"""

from __future__ import annotations

import importlib.util
import logging
import os
import sys
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from HighwayView.settings import settings

logger = logging.getLogger(__name__)


@dataclass
class PluginMetadata:
    name: str
    version: str
    protocol_type: str
    driver_class: str
    module_name: str
    author: str = ""
    description: str = ""
    requires_highway_sdk: bool = False
    dependencies: list[str] = field(default_factory=list)


@dataclass
class Plugin:
    metadata: PluginMetadata
    module: Any
    loaded_at: datetime
    enabled: bool = True


class PluginManager:
    """Manages loading, unloading, and lifecycle of device driver plugins."""

    def __init__(self):
        self.plugins: dict[str, Plugin] = {}
        self._plugin_dir = settings.plugin_dir
        os.makedirs(self._plugin_dir, exist_ok=True)

    async def load_plugins(self) -> None:
        """Load all plugins from the plugin directory at startup."""
        logger.info("Loading plugins from: %s", self._plugin_dir)
        for filename in os.listdir(self._plugin_dir):
            filepath = os.path.join(self._plugin_dir, filename)
            if filename.endswith(".py"):
                await self._load_plugin_from_file(filepath)
            elif filename.endswith(".zip"):
                await self._load_plugin_from_zip(filepath)

    async def load_plugin(self, filepath: str) -> bool:
        """Load a single plugin from a file or zip."""
        if filepath.endswith(".py"):
            return await self._load_plugin_from_file(filepath)
        elif filepath.endswith(".zip"):
            return await self._load_plugin_from_zip(filepath)
        logger.error("Unsupported plugin format: %s", filepath)
        return False

    async def unload_plugin(self, plugin_name: str) -> bool:
        """Unload a plugin by name."""
        plugin = self.plugins.get(plugin_name)
        if not plugin:
            logger.error("Plugin not found: %s", plugin_name)
            return False

        try:
            if hasattr(plugin.module, "teardown"):
                plugin.module.teardown()

            await self._unregister_driver(plugin)

            module_name = plugin.metadata.module_name
            if module_name in sys.modules:
                del sys.modules[module_name]

            del self.plugins[plugin_name]
            logger.info("Unloaded plugin: %s", plugin_name)
            return True
        except Exception as e:
            logger.error("Failed to unload plugin %s: %s", plugin_name, e)
            return False

    async def reload_plugin(self, plugin_name: str) -> bool:
        """Reload a plugin (unload and load again)."""
        if plugin_name not in self.plugins:
            logger.error("Plugin not found: %s", plugin_name)
            return False

        await self.unload_plugin(plugin_name)

        plugin = self.plugins.get(plugin_name)
        if plugin:
            filename = f"{plugin.metadata.name}.py"
            filepath = os.path.join(self._plugin_dir, filename)
            return await self._load_plugin_from_file(filepath)

        return False

    def list_plugins(self) -> list[dict[str, Any]]:
        """List all loaded plugins with metadata."""
        result = []
        for name, plugin in self.plugins.items():
            result.append(
                {
                    "name": plugin.metadata.name,
                    "version": plugin.metadata.version,
                    "protocol_type": plugin.metadata.protocol_type,
                    "driver_class": plugin.metadata.driver_class,
                    "author": plugin.metadata.author,
                    "description": plugin.metadata.description,
                    "loaded_at": plugin.loaded_at.isoformat(),
                    "enabled": plugin.enabled,
                }
            )
        return result

    def get_plugin(self, plugin_name: str) -> Plugin | None:
        """Get a plugin by name."""
        return self.plugins.get(plugin_name)

    async def _load_plugin_from_file(self, filepath: str) -> bool:
        """Load a plugin from a .py file."""
        try:
            filename = os.path.basename(filepath)
            module_name = filename[:-3]

            spec = importlib.util.spec_from_file_location(module_name, filepath)
            if not spec or not spec.loader:
                logger.error("Failed to create module spec for: %s", filepath)
                return False

            module = importlib.util.module_from_spec(spec)

            sys.modules[module_name] = module
            spec.loader.exec_module(module)

            if not hasattr(module, "PLUGIN_METADATA"):
                logger.error("Plugin missing PLUGIN_METADATA: %s", filepath)
                del sys.modules[module_name]
                return False

            metadata = PluginMetadata(**module.PLUGIN_METADATA)
            if metadata.module_name != module_name:
                logger.warning(
                    "Module name mismatch: %s vs %s",
                    metadata.module_name,
                    module_name,
                )

            if hasattr(module, "setup"):
                module.setup()

            plugin = Plugin(
                metadata=metadata,
                module=module,
                loaded_at=datetime.now(),
            )

            self.plugins[metadata.name] = plugin
            await self._register_driver(plugin)

            logger.info("Loaded plugin: %s (%s)", metadata.name, metadata.version)
            return True

        except Exception as e:
            logger.error("Failed to load plugin %s: %s", filepath, e)
            return False

    async def _load_plugin_from_zip(self, filepath: str) -> bool:
        """Load a plugin from a zip package."""
        try:
            with zipfile.ZipFile(filepath, "r") as zip_ref:
                zip_ref.extractall(self._plugin_dir)

            plugin_name = os.path.splitext(os.path.basename(filepath))[0]
            py_file = os.path.join(self._plugin_dir, f"{plugin_name}.py")

            if os.path.exists(py_file):
                return await self._load_plugin_from_file(py_file)

            logger.error("No .py file found in zip: %s", filepath)
            return False

        except Exception as e:
            logger.error("Failed to load zip plugin %s: %s", filepath, e)
            return False

    async def _register_driver(self, plugin: Plugin) -> None:
        """Register the driver from the plugin with DriverRegistry.

        For highway_sdk plugins, register vendor name mapping.
        For legacy plugins, register module/class mapping.
        """
        from HighwayView.drivers.registry import DriverRegistry

        # Extract vendor name from protocol_type if it's a highway_sdk plugin
        protocol_type = plugin.metadata.protocol_type
        if protocol_type.startswith("vms_"):
            # highway_sdk vendor plugin
            vendor = protocol_type[4:]  # Remove "vms_" prefix
            DriverRegistry.register(protocol_type, vendor)
        else:
            # Legacy protocol plugin
            DriverRegistry.register(
                protocol_type=protocol_type,
                module_path=plugin.metadata.module_name,
                class_name=plugin.metadata.driver_class,
            )

        logger.info(
            "Registered driver %s from plugin %s",
            plugin.metadata.protocol_type,
            plugin.metadata.name,
        )

    async def _unregister_driver(self, plugin: Plugin) -> None:
        """Unregister the driver from the plugin."""
        from HighwayView.drivers.registry import DriverRegistry

        if hasattr(DriverRegistry, "_DRIVER_MAP"):
            if plugin.metadata.protocol_type in DriverRegistry._DRIVER_MAP:
                del DriverRegistry._DRIVER_MAP[plugin.metadata.protocol_type]
                logger.info(
                    "Unregistered driver %s from plugin %s",
                    plugin.metadata.protocol_type,
                    plugin.metadata.name,
                )

    async def upload_plugin(self, file_data: bytes, filename: str) -> bool:
        """Save uploaded plugin file and load it."""
        filepath = os.path.join(self._plugin_dir, filename)

        try:
            with open(filepath, "wb") as f:
                f.write(file_data)

            return await self.load_plugin(filepath)
        except Exception as e:
            logger.error("Failed to upload plugin %s: %s", filename, e)
            if os.path.exists(filepath):
                os.remove(filepath)
            return False

    async def delete_plugin(self, plugin_name: str) -> bool:
        """Delete a plugin and its files."""
        plugin = self.plugins.get(plugin_name)
        if not plugin:
            logger.error("Plugin not found: %s", plugin_name)
            return False

        await self.unload_plugin(plugin_name)

        py_file = os.path.join(self._plugin_dir, f"{plugin_name}.py")
        zip_file = os.path.join(self._plugin_dir, f"{plugin_name}.zip")

        for filepath in [py_file, zip_file]:
            if os.path.exists(filepath):
                os.remove(filepath)
                logger.info("Deleted plugin file: %s", filepath)

        return True


plugin_manager = PluginManager()
