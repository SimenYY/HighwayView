"""IoT platform models: device templates, devices, data points, pipelines, rules, logs."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from HighwayView.db.base import Base


class ProtocolType(str, enum.Enum):
    MQTT = "mqtt"
    MODBUS_TCP = "modbus_tcp"
    TCP = "tcp"
    UDP = "udp"
    HTTP = "http"
    WEBSOCKET = "websocket"
    OPC_UA = "opcua"
    # Highway SDK vendor protocols
    VMS_DIANMING = "vms_dianming"
    VMS_FENGHAI = "vms_fenghai"
    VMS_SANXI = "vms_sanxi"
    VMS_NOVA = "vms_nova"
    VMS_XIANKE = "vms_xianke"
    VMS_JINXIAO = "vms_jinxiao"


class DeviceStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    ERROR = "error"


class PipelineAction(str, enum.Enum):
    FORWARD_MQTT = "forward_mqtt"
    FORWARD_KAFKA = "forward_kafka"
    FORWARD_HTTP = "forward_http"
    STORE_DB = "store_db"
    WEBHOOK = "webhook"


class DeviceTemplate(Base):
    """Protocol adapter template - defines how to connect to a type of device."""

    __tablename__ = "device_template"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(String(200), unique=True)
    protocol: Mapped[ProtocolType] = mapped_column(Enum(ProtocolType))
    description: Mapped[str] = mapped_column(Text, default="")
    # JSON schema for connection config, e.g. {"host": "str", "port": "int"}
    config_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    # JSON schema for data points definition
    points_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )

    devices: Mapped[list["Device"]] = relationship(back_populates="template")


class Device(Base):
    """A concrete device instance linked to a template."""

    __tablename__ = "device"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(String(200))
    template_id: Mapped[str] = mapped_column(
        ForeignKey("device_template.id"),
    )
    # Actual connection config, e.g. {"host": "192.168.1.1", "port": 502}
    config: Mapped[dict] = mapped_column(JSON, default=dict)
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
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )

    template: Mapped[DeviceTemplate] = relationship(back_populates="devices")
    points: Mapped[list["DataPoint"]] = relationship(
        back_populates="device",
        cascade="all, delete-orphan",
    )


class DataPoint(Base):
    """A data point on a device - defines what data to read."""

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

    device: Mapped[Device] = relationship(back_populates="points")


class Pipeline(Base):
    """Data flow pipeline: filter -> transform -> forward."""

    __tablename__ = "pipeline"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(String(200), unique=True)
    # Source: device_id or "*" for all
    source_device_id: Mapped[str | None] = mapped_column(
        ForeignKey("device.id"),
        nullable=True,
    )
    # Filter expression (simple Python-like expression)
    filter_expr: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Transform expression
    transform_expr: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Action config: {"action": "forward_mqtt", "config": {...}}
    action: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )


class Rule(Base):
    """Condition-based trigger rule."""

    __tablename__ = "rule"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(String(200), unique=True)
    source_device_id: Mapped[str | None] = mapped_column(
        ForeignKey("device.id"),
        nullable=True,
    )
    # Condition expression, e.g. "value > 80"
    condition: Mapped[str] = mapped_column(Text)
    # Action to take when condition is met
    action: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )


class DeviceLog(Base):
    """Device communication log."""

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
    payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
    )


class PipelineLog(Base):
    """Data pipeline execution log."""

    __tablename__ = "pipeline_log"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    pipeline_id: Mapped[str] = mapped_column(
        ForeignKey("pipeline.id"),
        nullable=True,
    )
    rule_id: Mapped[str] = mapped_column(
        ForeignKey("rule.id"),
        nullable=True,
    )
    device_id: Mapped[str] = mapped_column(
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
