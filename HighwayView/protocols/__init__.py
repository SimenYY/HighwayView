"""Protocol adapters package.

Legacy protocol adapters for non-TCP protocols (MQTT, Modbus, HTTP, WebSocket, UDP).
For TCP-based vendor protocols, use the drivers package instead.
"""

from HighwayView.protocols.base import ProtocolAdapter, ProtocolRegistry
from HighwayView.protocols.mqtt import MQTTAdapter
from HighwayView.protocols.modbus_tcp import ModbusTCPAdapter
from HighwayView.protocols.tcp import TCPAdapter
from HighwayView.protocols.udp import UDPAdapter
from HighwayView.protocols.http import HTTPAdapter
from HighwayView.protocols.websocket import WebSocketAdapter

# Register generic protocol adapters
ProtocolRegistry.register("mqtt", MQTTAdapter)
ProtocolRegistry.register("modbus_tcp", ModbusTCPAdapter)
ProtocolRegistry.register("tcp", TCPAdapter)
ProtocolRegistry.register("udp", UDPAdapter)
ProtocolRegistry.register("http", HTTPAdapter)
ProtocolRegistry.register("websocket", WebSocketAdapter)

__all__ = ["ProtocolAdapter", "ProtocolRegistry"]
