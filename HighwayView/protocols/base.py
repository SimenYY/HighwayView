"""Protocol adapter base class and registry."""
from abc import ABC, abstractmethod
from typing import Any


class ProtocolAdapter(ABC):
    """Base class for all protocol adapters."""

    @abstractmethod
    async def connect(self, config: dict[str, Any]) -> bool:
        """Connect to device. Returns True if successful."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from device."""
        pass

    @abstractmethod
    async def read(self, point_config: dict[str, Any]) -> Any:
        """Read data from a single point."""
        pass

    @abstractmethod
    async def write(self, point_config: dict[str, Any], value: Any) -> bool:
        """Write value to a point. Returns True if successful."""
        pass

    @abstractmethod
    async def is_connected(self) -> bool:
        """Check if device is connected."""
        pass


class ProtocolRegistry:
    """Registry for protocol adapters."""

    _adapters: dict[str, type[ProtocolAdapter]] = {}

    @classmethod
    def register(cls, protocol_type: str, adapter_class: type[ProtocolAdapter]) -> None:
        """Register a protocol adapter."""
        cls._adapters[protocol_type] = adapter_class

    @classmethod
    def get(cls, protocol_type: str) -> type[ProtocolAdapter] | None:
        """Get adapter class by protocol type."""
        return cls._adapters.get(protocol_type)

    @classmethod
    def list_protocols(cls) -> list[str]:
        """List all registered protocols."""
        return list(cls._adapters.keys())
