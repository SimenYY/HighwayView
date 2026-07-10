"""Modbus TCP protocol adapter."""

from typing import Any

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException

from HighwayView.protocols.base import ProtocolAdapter


class ModbusTCPAdapter(ProtocolAdapter):
    """Modbus TCP protocol adapter for industrial devices."""

    def __init__(self) -> None:
        self.client: AsyncModbusTcpClient | None = None
        self.config: dict[str, Any] | None = None
        self.connected = False

    async def connect(self, config: dict[str, Any]) -> bool:
        """Connect to Modbus TCP device."""
        self.config = config
        host = config.get("host", "localhost")
        port = config.get("port", 502)

        self.client = AsyncModbusTcpClient(host, port=port)
        try:
            await self.client.connect()
            self.connected = self.client.connected
            return self.connected
        except Exception:
            return False

    async def disconnect(self) -> None:
        """Disconnect from Modbus TCP device."""
        if self.client:
            self.client.close()
            self.connected = False

    async def read(self, point_config: dict[str, Any]) -> Any:  # noqa: PLR0911
        """Read from Modbus register."""
        if not self.client or not self.config:
            return None
        address = point_config.get("address", "40001")
        data_type = point_config.get("data_type", "float")
        slave_id = self.config.get("slave_id", 1)

        try:
            # Parse address: 4xxxx = holding registers, 3xxxx = input registers
            addr_type = address[0]
            register_addr = int(address[1:]) - 1

            if addr_type == "4":  # Holding registers
                result = await self.client.read_holding_registers(
                    register_addr,
                    count=2,
                    device_id=slave_id,
                )
            elif addr_type == "3":  # Input registers
                result = await self.client.read_input_registers(
                    register_addr,
                    count=2,
                    device_id=slave_id,
                )
            else:
                return None

            if result.isError():
                return None

            # Convert registers to value
            if data_type == "float":
                # Simple conversion: assume 2 registers = 1 float
                return result.registers[0] + result.registers[1] / 1000.0
            if data_type == "int":
                return result.registers[0]
            return result.registers[0]
        except (ModbusException, IndexError, ValueError):
            return None

    async def write(self, point_config: dict[str, Any], value: Any) -> bool:
        """Write to Modbus register."""
        if not self.client or not self.config:
            return False
        address = point_config.get("address", "40001")
        slave_id = self.config.get("slave_id", 1)

        try:
            register_addr = int(address[1:]) - 1
            result = await self.client.write_register(
                register_addr,
                int(value),
                device_id=slave_id,
            )
            return not result.isError()
        except (ModbusException, ValueError):
            return False

    async def is_connected(self) -> bool:
        """Check if connected to Modbus device."""
        return self.connected and self.client.connected if self.client else False
