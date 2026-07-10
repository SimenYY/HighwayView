"""IoT platform API schemas.

Refactored per first-principles review:
- Removed DeviceTemplate schemas (template layer deleted)
- Removed Rule schemas (merged into Pipeline)
- Device now uses protocol_type directly (no template_id)
- Pipeline simplified (no filter_expr/transform_expr)
- DeviceLog response includes level field
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from HighwayView.db.models.iot import DeviceStatus, ProtocolType


# Device schemas
class DeviceCreate(BaseModel):
    name: str = Field(..., description="Device name")
    protocol_type: ProtocolType = Field(..., description="Protocol/interface type")
    config: dict[str, Any] = Field(
        default_factory=dict, description="Connection config {host, port, ...}"
    )
    poll_interval: int = Field(5, description="Polling interval in seconds")
    enabled: bool = Field(True, description="Whether device is enabled")


class DeviceResponse(BaseModel):
    id: str
    name: str
    protocol_type: ProtocolType
    config: dict[str, Any]
    status: DeviceStatus
    poll_interval: int
    enabled: bool
    reachable: bool = True
    driver_running: bool = False
    last_seen: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DeviceUpdate(BaseModel):
    name: str | None = None
    config: dict[str, Any] | None = None
    poll_interval: int | None = None
    enabled: bool | None = None


class DeviceWrite(BaseModel):
    point_address: str = Field(..., description="Data point address")
    value: Any = Field(..., description="Value to write")


# Data Point schemas (read-only, auto-discovered)
class DataPointResponse(BaseModel):
    id: str
    device_id: str
    name: str
    address: str
    data_type: str
    unit: str
    value: float | None
    raw_value: str | None
    updated_at: datetime | None
    mapping: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


class DataPointDetailResponse(DataPointResponse):
    """Cross-device aggregated data point view (数据点位 page)."""

    device_name: str
    device_protocol_type: str
    # True when mapping.alias is set (已映射)
    mapped: bool


class DataPointUpdate(BaseModel):
    """Update a data point's mapping / metadata.

    Points are auto-discovered and read-only for value, but operators may
    attach a downstream mapping (canonical alias + optional topic) and tweak
    the display unit.
    """

    mapping: dict[str, Any] | None = Field(
        None,
        description='点位映射配置, e.g. {"alias": "cms.brightness", "topic": "..."}',
    )
    unit: str | None = Field(None, description="显示单位 (可选)")


# Pipeline schemas
class PipelineCreate(BaseModel):
    name: str = Field(..., description="Pipeline name")
    source_device_id: str | None = Field(
        None, description="Source device ID (None for all devices)"
    )
    action: dict[str, Any] = Field(
        ...,
        description=(
            'Action config, e.g. {"type":"forward_mqtt",'
            '"broker":"...","port":1883,"topic":"..."}'
        ),
    )
    enabled: bool = Field(True, description="Whether pipeline is enabled")


class PipelineUpdate(BaseModel):
    name: str | None = Field(None, description="Pipeline name")
    source_device_id: str | None = Field(
        None, description="Source device ID (None for all devices)"
    )
    action: dict[str, Any] | None = Field(
        None,
        description=(
            'Action config, e.g. {"type":"forward_mqtt",'
            '"broker":"...","port":1883,"topic":"..."}'
        ),
    )
    enabled: bool | None = Field(None, description="Whether pipeline is enabled")


class PipelineResponse(BaseModel):
    id: str
    name: str
    source_device_id: str | None
    action: dict[str, Any]
    enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# Log schemas
class DeviceLogResponse(BaseModel):
    id: str
    device_id: str
    event_type: str
    direction: str
    level: str
    payload: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PipelineLogResponse(BaseModel):
    id: str
    pipeline_id: str | None
    device_id: str | None
    input_data: str | None
    output_data: str | None
    status: str
    error_msg: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# Device interface info (from /interfaces endpoint)
class InterfaceInfo(BaseModel):
    id: str
    name: str
    device_type: str
    transport: str
    description: str
    config_schema: dict[str, Any]
    data_points: list[dict[str, str]]
    source: str  # "highway_sdk" or "legacy"
