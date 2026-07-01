"""IoT platform API schemas.

Refactored per first-principles review:
- Removed DeviceTemplate schemas (template layer deleted)
- Removed Rule schemas (merged into Pipeline)
- Device now uses protocol_type directly (no template_id)
- Pipeline simplified (no filter_expr/transform_expr)
- DeviceLog response includes level field
"""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from HighwayView.db.models.iot import DeviceStatus, ProtocolType


# Device schemas
class DeviceCreate(BaseModel):
    name: str = Field(..., description="Device name")
    protocol_type: ProtocolType = Field(..., description="Protocol/interface type")
    config: dict = Field(
        default_factory=dict, description="Connection config {host, port, ...}"
    )
    poll_interval: int = Field(5, description="Polling interval in seconds")
    enabled: bool = Field(True, description="Whether device is enabled")


class DeviceResponse(BaseModel):
    id: str
    name: str
    protocol_type: ProtocolType
    config: dict
    status: DeviceStatus
    poll_interval: int
    enabled: bool
    reachable: bool = True
    driver_running: bool = False
    last_seen: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class DeviceUpdate(BaseModel):
    name: Optional[str] = None
    config: Optional[dict] = None
    poll_interval: Optional[int] = None
    enabled: Optional[bool] = None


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
    value: Optional[float]
    raw_value: Optional[str]
    updated_at: Optional[datetime]

    model_config = {"from_attributes": True}


# Pipeline schemas
class PipelineCreate(BaseModel):
    name: str = Field(..., description="Pipeline name")
    source_device_id: Optional[str] = Field(
        None, description="Source device ID (None for all devices)"
    )
    action: dict = Field(
        ...,
        description='Action config, e.g. {"type":"forward_mqtt","broker":"...","topic_prefix":"..."}',
    )
    enabled: bool = Field(True, description="Whether pipeline is enabled")


class PipelineResponse(BaseModel):
    id: str
    name: str
    source_device_id: Optional[str]
    action: dict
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
    payload: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class PipelineLogResponse(BaseModel):
    id: str
    pipeline_id: Optional[str]
    device_id: Optional[str]
    input_data: Optional[str]
    output_data: Optional[str]
    status: str
    error_msg: Optional[str]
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
