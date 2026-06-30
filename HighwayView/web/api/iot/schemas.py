"""IoT platform API schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from HighwayView.db.models.iot import DeviceStatus, ProtocolType


# Device Template schemas
class DeviceTemplateCreate(BaseModel):
    name: str = Field(..., description="Template name")
    protocol: ProtocolType = Field(..., description="Protocol type")
    description: Optional[str] = Field("", description="Template description")
    config_schema: Optional[dict] = Field(
        default_factory=dict, description="Connection config schema"
    )
    points_schema: Optional[dict] = Field(
        default_factory=dict, description="Data points schema"
    )
    enabled: bool = Field(True, description="Whether template is enabled")


class DeviceTemplateResponse(BaseModel):
    id: str
    name: str
    protocol: ProtocolType
    description: str
    config_schema: dict
    points_schema: dict
    enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# Device schemas
class DeviceCreate(BaseModel):
    name: str = Field(..., description="Device name")
    template_id: str = Field(..., description="Template ID")
    config: dict = Field(default_factory=dict, description="Connection config")
    poll_interval: int = Field(5, description="Polling interval in seconds")
    enabled: bool = Field(True, description="Whether device is enabled")


class DeviceResponse(BaseModel):
    id: str
    name: str
    template_id: str
    config: dict
    status: DeviceStatus
    poll_interval: int
    enabled: bool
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


# Data Point schemas
class DataPointCreate(BaseModel):
    device_id: str = Field(..., description="Device ID")
    name: str = Field(..., description="Point name")
    address: str = Field(
        ..., description="Point address (e.g., Modbus register, MQTT topic)"
    )
    data_type: str = Field("float", description="Data type (float/int/bool/string)")
    unit: Optional[str] = Field("", description="Unit of measurement")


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
    filter_expr: Optional[str] = Field(None, description="Filter expression")
    transform_expr: Optional[str] = Field(None, description="Transform expression")
    action: dict = Field(..., description="Action configuration")
    enabled: bool = Field(True, description="Whether pipeline is enabled")


class PipelineResponse(BaseModel):
    id: str
    name: str
    source_device_id: Optional[str]
    filter_expr: Optional[str]
    transform_expr: Optional[str]
    action: dict
    enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# Rule schemas
class RuleCreate(BaseModel):
    name: str = Field(..., description="Rule name")
    source_device_id: Optional[str] = Field(
        None, description="Source device ID (None for all devices)"
    )
    condition: str = Field(..., description="Condition expression")
    action: dict = Field(..., description="Action configuration")
    enabled: bool = Field(True, description="Whether rule is enabled")


class RuleResponse(BaseModel):
    id: str
    name: str
    source_device_id: Optional[str]
    condition: str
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
    payload: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class PipelineLogResponse(BaseModel):
    id: str
    pipeline_id: Optional[str]
    rule_id: Optional[str]
    device_id: Optional[str]
    input_data: Optional[str]
    output_data: Optional[str]
    status: str
    error_msg: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


# Protocol info
class ProtocolInfo(BaseModel):
    name: str
    description: str
    config_schema: dict[str, Any]
