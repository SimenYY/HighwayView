"""IoT platform models: devices, data points, pipelines, logs.

Refactored per first-principles review:
- Removed DeviceTemplate (redundant abstraction, config_schema/points_schema never used)
- Removed Rule (duplicate of Pipeline)
- Removed PipelineAction enum (dead code)
- Device now stores protocol_type directly (no template FK)
- DeviceLog added level field for log level filtering
- Pipeline simplified: removed filter_expr/transform_expr (eval was overkill)
- PipelineLog removed rule_id (Rule table deleted)
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from HighwayView.db.base import Base


class ProtocolType(enum.StrEnum):
    """Supported device protocols.

    VMS_* are highway_sdk vendor protocols (complete implementations with
    transport + data parsing + data point definitions).
    Others are legacy protocol adapters (transport-only, need manual point config).
    """

    MQTT = "mqtt"
    MODBUS_TCP = "modbus_tcp"
    TCP = "tcp"
    UDP = "udp"
    HTTP = "http"
    WEBSOCKET = "websocket"
    OPC_UA = "opcua"
    # Highway SDK vendor protocols (complete device interfaces)
    CMS_DIANMING = "cms_dianming"
    CMS_FENGHAI = "cms_fenghai"
    CMS_SANSI = "cms_sansi"
    CMS_NOVA = "cms_nova"
    CMS_XIANKE = "cms_xianke"


class DeviceStatus(enum.StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"
    ERROR = "error"


class Device(Base):
    """A concrete device instance.

    Stores protocol_type directly (no template indirection).
    config holds connection parameters, e.g. {"host": "192.168.1.1", "port": 502}.
    """

    __tablename__ = "device"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(String(200))
    # Protocol type directly on device (no template FK)
    protocol_type: Mapped[ProtocolType] = mapped_column(Enum(ProtocolType))
    # Actual connection config, e.g. {"host": "192.168.1.1", "port": 502}
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus),
        default=DeviceStatus.OFFLINE,
    )
    poll_interval: Mapped[int] = mapped_column(
        Integer,
        default=5,
        comment="Polling interval in seconds",
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    reachable: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        comment="Port open (updated by auto reachability check)",
    )
    ip_reachable: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        comment="IP reachable (updated by auto reachability check)",
    )
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )

    points: Mapped[list["DataPoint"]] = relationship(
        back_populates="device",
        cascade="all, delete-orphan",
    )


class DataPoint(Base):
    """A data point on a device - auto-discovered from device interface.

    For highway_sdk (CMS) devices, points are auto-created on device start
    by scanning get_xxx methods. For push-mode devices, unknown tags are
    auto-created on first receipt.
    """

    __tablename__ = "data_point"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    device_id: Mapped[str] = mapped_column(ForeignKey("device.id"))
    name: Mapped[str] = mapped_column(String(200))
    # Protocol-specific address, e.g. modbus register "40001", mqtt topic "temp"
    address: Mapped[str] = mapped_column(String(500))
    data_type: Mapped[str] = mapped_column(
        String(50),
        default="float",
        comment="float/int/bool/string",
    )
    unit: Mapped[str] = mapped_column(String(50), default="")
    # Latest value
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Per-point mapping for downstream data flow.
    # Stored as {"alias": "<canonical name>", "topic": "<optional MQTT topic>"}.
    # A point is considered "mapped" (已映射) when mapping.alias is set.
    # Pipelines can opt into "use_point_aliases" to auto-build their point_mapping
    # from these canonical aliases, so mapping is defined once and reused everywhere.
    mapping: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
        default=None,
        comment="点位映射配置: {alias, topic}（用于数据流转时重命名/路由）",
    )

    device: Mapped[Device] = relationship(back_populates="points")


class Pipeline(Base):
    """Data forwarding pipeline: device points -> MQTT (or other action).

    Simplified per first-principles: removed filter_expr/transform_expr (eval
    was overkill for simple IoT forwarding). action dict holds config like:
    {"type": "forward_mqtt", "broker": "...", "port": 1883, "topic": "..."}
    """

    __tablename__ = "pipeline"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(String(200), unique=True)
    # Source: device_id or None for all devices
    source_device_id: Mapped[str | None] = mapped_column(
        ForeignKey("device.id"),
        nullable=True,
    )
    # Action config: {"type": "forward_mqtt", "broker": "...", "topic": "..."}
    action: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )


class DeviceLog(Base):
    """Device communication log with severity level.

    level field enables filtering by info/warning/error.
    Index on (device_id, level, created_at) for efficient log queries.
    """

    __tablename__ = "device_log"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    device_id: Mapped[str] = mapped_column(ForeignKey("device.id"))
    event_type: Mapped[str] = mapped_column(
        String(50),
        comment="connect/disconnect/read/write/error",
    )
    direction: Mapped[str] = mapped_column(
        String(10),
        default="in",
        comment="in/out",
    )
    # Log level: info/warning/error (aligned with loguru levels)
    level: Mapped[str] = mapped_column(
        String(20),
        default="info",
        comment="info/warning/error",
    )
    payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )

    __table_args__ = (
        Index("idx_device_log_filter", "device_id", "level", "created_at"),
    )


class PipelineLog(Base):
    """Pipeline execution log."""

    __tablename__ = "pipeline_log"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    pipeline_id: Mapped[str | None] = mapped_column(
        ForeignKey("pipeline.id"),
        nullable=True,
    )
    device_id: Mapped[str | None] = mapped_column(
        ForeignKey("device.id"),
        nullable=True,
    )
    input_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        default="success",
        comment="success/failed/skipped",
    )
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )
