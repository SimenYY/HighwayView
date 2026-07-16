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

from HighwayView.db.models.alerts import AlertSeverity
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
            'Action config, e.g. {"type":"mqtt",'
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
            'Action config, e.g. {"type":"mqtt",'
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


# Alerting schemas (R1 / R2 / R3)
class AlertRuleCreate(BaseModel):
    name: str = Field(..., description="Rule display name")
    target_type: str = Field("point", description="point | device")
    target_id: str = Field(..., description="point_id or device_id")
    metric: str = Field("value", description="value | offline | unreachable")
    op: str = Field(">", description="> >= < <= == !=")
    threshold: float = Field(0.0, description="Comparison threshold")
    severity: AlertSeverity = Field(AlertSeverity.MEDIUM)
    enabled: bool = Field(True)
    channels: list[dict[str, Any]] = Field(
        default_factory=list,
        description='[{"type":"in_app"}, {"type":"webhook","url":"..."}]',
    )
    default_assignee: str | None = Field(None, description="责任链默认指派人")


class AlertRuleUpdate(BaseModel):
    name: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    metric: str | None = None
    op: str | None = None
    threshold: float | None = None
    severity: AlertSeverity | None = None
    enabled: bool | None = None
    channels: list[dict[str, Any]] | None = None
    default_assignee: str | None = None


class AlertRuleResponse(BaseModel):
    id: str
    name: str
    target_type: str
    target_id: str
    metric: str
    op: str
    threshold: float
    severity: AlertSeverity
    enabled: bool
    channels: list[dict[str, Any]]
    default_assignee: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AlertEventResponse(BaseModel):
    id: str
    rule_id: str
    device_id: str | None
    point_id: str | None
    value: float | None
    message: str
    status: str
    assigned_to: str | None
    escalated_to: str | None
    escalated_at: datetime | None
    acked_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationLogResponse(BaseModel):
    id: str
    alert_id: str | None
    channel: str
    target: str
    status: str
    payload_json: dict[str, Any]
    error: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# Analytics schemas (R7)
class AnalyticsEventCreate(BaseModel):
    event: str = Field(..., description="Event name, e.g. page_view / mapping_set")
    payload: dict[str, Any] = Field(default_factory=dict)
    session_id: str | None = None
    user_id: str | None = None


# Device discovery (auto-scan) schemas
class ScanRequest(BaseModel):
    """启动扫描任务的请求。"""

    cidr: str = Field(..., description="网段，如 192.168.1.0/24")
    ports: list[int] = Field(
        default_factory=lambda: [5000], description="待扫描端口列表"
    )
    probe_timeout: float = Field(1.0, description="单次探测超时秒数")
    concurrency: int = Field(50, description="并发数", ge=1, le=500)


class ScanTaskResponse(BaseModel):
    """启动扫描后立即返回。"""

    task_id: str
    status: str  # "running" / "done" / "error"
    total_ips: int


class DiscoveredDeviceResponse(BaseModel):
    """识别到的设备。"""

    ip: str
    port: int
    vendor: str
    protocol_type: str  # "cms_dianming" 等
    display_name: str  # "电明" 等
    brightness: int | None = None


class ScanProgressResponse(BaseModel):
    phase: str  # "port_scan" / "vendor_probe" / "done" / "error"
    total: int = 0
    done: int = 0
    found: int = 0


class ScanResultResponse(BaseModel):
    """查询扫描进度和结果。"""

    task_id: str
    status: str  # "running" / "done" / "error"
    progress: ScanProgressResponse
    devices: list[DiscoveredDeviceResponse]
    started_at: datetime
    finished_at: datetime | None = None
    error: str | None = None


class ImportDeviceItem(BaseModel):
    """单个待导入设备。"""

    ip: str
    port: int
    protocol_type: str  # "cms_dianming" 等
    name: str | None = None  # 可选自定义名称，为空则自动生成


class ImportRequest(BaseModel):
    """勾选导入请求。"""

    devices: list[ImportDeviceItem]


class ImportResultItem(BaseModel):
    """单个设备导入结果。"""

    ip: str
    port: int
    protocol_type: str
    name: str
    status: str  # "created" / "skipped" / "error"
    message: str = ""


class ImportResponse(BaseModel):
    """导入结果汇总。"""

    created: int
    skipped: int
    failed: int
    details: list[ImportResultItem]
