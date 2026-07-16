"""IoT platform API views.

Refactored per first-principles review:
- Removed template endpoints (template layer deleted)
- Removed rule endpoints (merged into pipeline)
- Removed manual point creation (auto-discovered now)
- Device create/update uses protocol_type directly
- Logs support filtering by device_id, level, time range
"""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import String, cast, select
from sqlalchemy.ext.asyncio import AsyncSession

from HighwayView.db.dependencies import get_db_session
from HighwayView.db.models.alerts import (
    AlertEvent,
    AlertRule,
    AnalyticsEvent,
)
from HighwayView.db.models.iot import (
    DataPoint,
    Device,
    DeviceLog,
    Pipeline,
    PipelineLog,
)
from HighwayView.iot import DeviceManager
from HighwayView.protocols import ProtocolRegistry
from HighwayView.web.api.iot.schemas import (
    AlertEventResponse,
    AlertRuleCreate,
    AlertRuleResponse,
    AlertRuleUpdate,
    AnalyticsEventCreate,
    DataPointDetailResponse,
    DataPointResponse,
    DataPointUpdate,
    DeviceCreate,
    DeviceLogResponse,
    DeviceUpdate,
    DeviceWrite,
    InterfaceInfo,
    PipelineCreate,
    PipelineLogResponse,
    PipelineResponse,
    PipelineUpdate,
)

router = APIRouter()

# Chinese labels for collection tasks (老奶奶也能看懂)
# Maps internal get_* method suffixes to user-facing Chinese names
TASK_LABELS: dict[str, str] = {
    "brightness": "亮度及控制方式",
    "play_item": "当前播放项",
    "play_list": "当前播放表",
    "screen_size": "屏幕尺寸",
}


async def _ping_device(config: dict[str, Any]) -> tuple[bool, bool]:
    """Check device reachability via TCP connection to host:port.

    Returns (ip_reachable, port_open).
    """
    from HighwayView.iot.device_manager import _probe_reachability

    host = config.get("host")
    port = config.get("port", 5000)
    if not host:
        return (False, False)
    return await _probe_reachability(host, port)


async def _enrich_device_response(
    device: Device, device_manager: DeviceManager
) -> dict[str, Any]:
    """Convert device to response dict with runtime driver_running status."""
    return {
        "id": device.id,
        "name": device.name,
        "protocol_type": device.protocol_type,
        "config": device.config,
        "status": device.status,
        "poll_interval": device.poll_interval,
        "enabled": device.enabled,
        "reachable": device.reachable,
        "ip_reachable": device.ip_reachable,
        "driver_running": device.id in device_manager.tasks,
        "last_seen": device.last_seen,
        "created_at": device.created_at,
    }


# Device control endpoints
@router.post("/devices/{device_id}/start")
async def start_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Start data collection for a device."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    device_manager: DeviceManager = request.app.state.device_manager
    await device_manager.start_device(device_id)
    return {"status": "started", "device_id": device_id}


@router.post("/devices/{device_id}/stop")
async def stop_device(
    device_id: str,
    request: Request,
) -> dict[str, Any]:
    """Stop data collection for a device."""
    device_manager: DeviceManager = request.app.state.device_manager
    await device_manager.stop_device(device_id)
    return {"status": "stopped", "device_id": device_id}


@router.post("/devices/{device_id}/write")
async def write_device(
    device_id: str,
    data: DeviceWrite,
    request: Request,
) -> dict[str, Any]:
    """Write a value to a device data point."""
    device_manager: DeviceManager = request.app.state.device_manager
    success = await device_manager.write(device_id, data.point_address, data.value)
    if success:
        return {"status": "success", "device_id": device_id}
    raise HTTPException(status_code=400, detail="Write failed")


# Device endpoints
@router.get("/devices")
async def list_devices(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """List all devices with runtime driver status."""
    result = await session.execute(select(Device))
    devices = list(result.scalars().all())
    device_manager: DeviceManager = request.app.state.device_manager
    return [await _enrich_device_response(d, device_manager) for d in devices]


@router.post("/devices", status_code=status.HTTP_201_CREATED)
async def create_device(
    data: DeviceCreate,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Create a new device. Points are auto-discovered on start."""
    # Uniqueness check (ponytail: API-level guard, no migration needed)
    existing = await session.execute(select(Device).where(Device.name == data.name))
    if existing.scalars().first():
        raise HTTPException(status_code=409, detail="设备名称已存在")
    device = Device(**data.model_dump())
    session.add(device)
    await session.commit()
    await session.refresh(device)
    device_manager: DeviceManager = request.app.state.device_manager
    return await _enrich_device_response(device, device_manager)


@router.get("/devices/{device_id}")
async def get_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Get a device by ID."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    device_manager: DeviceManager = request.app.state.device_manager
    return await _enrich_device_response(device, device_manager)


@router.put("/devices/{device_id}")
async def update_device(
    device_id: str,
    data: DeviceUpdate,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Update a device.

    If the device is running, it is restarted so poll_interval / config / tasks
    changes take effect immediately (they are snapshots taken at start time).
    """
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    # Uniqueness check (exclude self)
    if data.name and data.name != device.name:
        dup = await session.execute(
            select(Device).where(Device.name == data.name, Device.id != device_id)
        )
        if dup.scalars().first():
            raise HTTPException(status_code=409, detail="设备名称已存在")

    device_manager: DeviceManager = request.app.state.device_manager
    was_running = device_id in device_manager.tasks

    # Stop first so the running task releases the connection / driver snapshot.
    if was_running:
        await device_manager.stop_device(device_id)

    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(device, key, value)
    await session.commit()
    await session.refresh(device)

    # Restart only if it was running and is still enabled.
    if was_running and device.enabled:
        await device_manager.start_device(device_id)

    return await _enrich_device_response(device, device_manager)


@router.post("/devices/{device_id}/ping")
async def ping_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Ping device to check network reachability (IP + port)."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    ip_reachable, port_open = await _ping_device(device.config)
    device.ip_reachable = ip_reachable
    device.reachable = port_open
    await session.commit()

    return {
        "device_id": device_id,
        "ip_reachable": ip_reachable,
        "port_open": port_open,
    }


@router.post("/devices/refresh-status")
async def refresh_all_status(request: Request) -> dict[str, Any]:
    """Refresh communication status (IP + port) for ALL devices on demand.

    Called by the "刷新通信状态" button in the device list header.
    Performs bounded-parallel TCP connect checks and updates DB.
    """
    device_manager: DeviceManager = request.app.state.device_manager
    results = await device_manager.refresh_all_reachability()
    online = sum(1 for r in results if r["ip_reachable"] and r["port_open"])
    return {
        "total": len(results),
        "online": online,
        "results": results,
    }


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete a device. Stops it first if running."""
    device_manager: DeviceManager = request.app.state.device_manager
    if device_id in device_manager.tasks:
        await device_manager.stop_device(device_id)

    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    await session.delete(device)
    await session.commit()


# Data Point endpoints (read-only, auto-discovered)
@router.get("/devices/{device_id}/points", response_model=list[DataPointResponse])
async def list_points(
    device_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> list[DataPoint]:
    """List all data points for a device (auto-discovered on device start)."""
    result = await session.execute(
        select(DataPoint).where(DataPoint.device_id == device_id)
    )
    return list(result.scalars().all())


# Cross-device data point endpoints (数据点位 page)
@router.get("/data-points", response_model=list[DataPointDetailResponse])
async def list_data_points(
    device_id: str | None = Query(None, description="Filter by device ID"),
    mapped: bool | None = Query(
        None, description="Filter by mapping status (true=已映射, false=未映射)"
    ),
    search: str | None = Query(None, description="Search by point name/address/device"),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """List all data points across devices with device context.

    Used by the 数据点位 page for cross-device viewing and mapping.
    Supports filtering by device, mapping status, and free-text search.
    """
    from HighwayView.db.models.iot import Device

    stmt = select(
        DataPoint,
        Device.name.label("device_name"),
        Device.protocol_type.label("device_protocol_type"),
    ).join(Device, DataPoint.device_id == Device.id)
    if device_id:
        stmt = stmt.where(DataPoint.device_id == device_id)
    if search:
        like = f"%{search}%"
        # 同时按 点位名 / 采集地址 / 设备名 / 规范化别名(mapping.alias) 检索，
        # 让"按下游别名反查原始点位"成为现实——映射优先理念的体现。
        stmt = stmt.where(
            (DataPoint.name.ilike(like))
            | (DataPoint.address.ilike(like))
            | (Device.name.ilike(like))
            | (cast(DataPoint.mapping, String).ilike(like))
        )
    result = await session.execute(stmt)
    rows = result.all()

    points = []
    for dp, device_name, device_protocol_type in rows:
        mapping = dp.mapping or {}
        is_mapped = bool(mapping.get("alias"))
        if mapped is not None and (is_mapped != mapped):
            continue
        points.append(
            {
                "id": dp.id,
                "device_id": dp.device_id,
                "name": dp.name,
                "address": dp.address,
                "data_type": dp.data_type,
                "unit": dp.unit,
                "value": dp.value,
                "raw_value": dp.raw_value,
                "updated_at": dp.updated_at,
                "mapping": dp.mapping,
                "device_name": device_name,
                "device_protocol_type": device_protocol_type,
                "mapped": is_mapped,
            }
        )
    return points


@router.get("/data-points/{point_id}", response_model=DataPointDetailResponse)
async def get_data_point(
    point_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Get a single data point with device context."""
    from HighwayView.db.models.iot import Device

    result = await session.execute(
        select(
            DataPoint,
            Device.name.label("device_name"),
            Device.protocol_type.label("device_protocol_type"),
        )
        .join(Device, DataPoint.device_id == Device.id)
        .where(DataPoint.id == point_id)
    )
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Data point not found")
    dp, device_name, device_protocol_type = row
    mapping = dp.mapping or {}
    return {
        "id": dp.id,
        "device_id": dp.device_id,
        "name": dp.name,
        "address": dp.address,
        "data_type": dp.data_type,
        "unit": dp.unit,
        "value": dp.value,
        "raw_value": dp.raw_value,
        "updated_at": dp.updated_at,
        "mapping": dp.mapping,
        "device_name": device_name,
        "device_protocol_type": device_protocol_type,
        "mapped": bool(mapping.get("alias")),
    }


@router.patch("/data-points/{point_id}", response_model=DataPointDetailResponse)
async def update_data_point(
    point_id: str,
    data: DataPointUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Update a data point's mapping / metadata (e.g. canonical alias for flow)."""
    from HighwayView.db.models.iot import Device

    dp = await session.get(DataPoint, point_id)
    if not dp:
        raise HTTPException(status_code=404, detail="Data point not found")

    if data.mapping is not None:
        dp.mapping = data.mapping
    if data.unit is not None:
        dp.unit = data.unit
    await session.commit()
    await session.refresh(dp)

    result = await session.execute(
        select(Device.name, Device.protocol_type).where(Device.id == dp.device_id)
    )
    row = result.first()
    if row is None:
        raise HTTPException(status_code=404, detail="Device not found")
    device_name, device_protocol_type = row
    mapping = dp.mapping or {}
    return {
        "id": dp.id,
        "device_id": dp.device_id,
        "name": dp.name,
        "address": dp.address,
        "data_type": dp.data_type,
        "unit": dp.unit,
        "value": dp.value,
        "raw_value": dp.raw_value,
        "updated_at": dp.updated_at,
        "mapping": dp.mapping,
        "device_name": device_name,
        "device_protocol_type": device_protocol_type,
        "mapped": bool(mapping.get("alias")),
    }


# Pipeline endpoints
@router.get("/pipelines", response_model=list[PipelineResponse])
async def list_pipelines(
    session: AsyncSession = Depends(get_db_session),
) -> list[Pipeline]:
    """List all pipelines."""
    result = await session.execute(select(Pipeline))
    return list(result.scalars().all())


@router.post(
    "/pipelines", response_model=PipelineResponse, status_code=status.HTTP_201_CREATED
)
async def create_pipeline(
    data: PipelineCreate,
    session: AsyncSession = Depends(get_db_session),
) -> Pipeline:
    """Create a new pipeline."""
    pipeline = Pipeline(**data.model_dump())
    # R5: 物联智控(supaiot)模板要求设备已配置 series/sn，否则流转必失败
    check = await _check_pipeline_device_config(
        session, pipeline.source_device_id, pipeline.action
    )
    if not check["ok"]:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "MISSING_DEVICE_CONFIG",
                "message": (
                    f"设备「{check['device_name']}」缺少物联智控所需配置："
                    f"{', '.join(check['missing'])}"
                ),
                "wizard": check,
            },
        )
    session.add(pipeline)
    await session.commit()
    await session.refresh(pipeline)
    return pipeline


@router.put("/pipelines/{pipeline_id}", response_model=PipelineResponse)
async def update_pipeline(
    pipeline_id: str,
    data: PipelineUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> Pipeline:
    """Update a pipeline."""
    pipeline = await session.get(Pipeline, pipeline_id)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(pipeline, key, value)
    check = await _check_pipeline_device_config(
        session, pipeline.source_device_id, pipeline.action
    )
    if not check["ok"]:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "MISSING_DEVICE_CONFIG",
                "message": (
                    f"设备「{check['device_name']}」缺少物联智控所需配置："
                    f"{', '.join(check['missing'])}"
                ),
                "wizard": check,
            },
        )
    await session.commit()
    await session.refresh(pipeline)
    return pipeline


@router.post("/pipelines/{pipeline_id}/start")
async def start_pipeline(
    pipeline_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Enable a pipeline (start forwarding)."""
    pipeline = await session.get(Pipeline, pipeline_id)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    pipeline.enabled = True
    await session.commit()
    return {"status": "started", "pipeline_id": pipeline_id}


@router.post("/pipelines/{pipeline_id}/stop")
async def stop_pipeline(
    pipeline_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Disable a pipeline (stop forwarding)."""
    pipeline = await session.get(Pipeline, pipeline_id)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    pipeline.enabled = False
    await session.commit()
    return {"status": "stopped", "pipeline_id": pipeline_id}


@router.delete("/pipelines/{pipeline_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pipeline(
    pipeline_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete a pipeline."""
    pipeline = await session.get(Pipeline, pipeline_id)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    await session.delete(pipeline)
    await session.commit()


# ── 配置引导（R5）：物联智控 series/sn 校验 ────────────────────────────────
async def _check_pipeline_device_config(
    session: AsyncSession, source_device_id: str | None, action: dict[str, Any]
) -> dict[str, Any]:
    """检查物联智控(supaiot)流转的目标设备是否已配置 series/sn。

    返回 {ok, needs_config, device_name, missing, template, suggestions}。
    仅当 action.type 为 mqtt 类（前端用 'mqtt'，引擎/模型约定 'forward_mqtt'）且
    template=='supaiot' 且指定了源设备时才检查。
    """
    act_type = action.get("type")
    if not (
        source_device_id
        and act_type in ("mqtt", "forward_mqtt")
        and action.get("template") == "supaiot"
    ):
        return {"ok": True, "needs_config": False}

    device = await session.get(Device, source_device_id)
    if not device:
        return {"ok": True, "needs_config": False}

    cfg = device.config or {}
    missing = [k for k in ("series", "sn") if not cfg.get(k)]
    if not missing:
        return {"ok": True, "needs_config": False, "device_name": device.name}

    return {
        "ok": False,
        "needs_config": True,
        "device_id": device.id,
        "device_name": device.name,
        "missing": missing,
        "template": "supaiot",
        "suggestions": {
            "series": "设备出厂序列号（物联智控平台分配）",
            "sn": "设备 SN 码",
        },
    }


@router.get("/pipelines/{pipeline_id}/preflight")
async def preflight_pipeline(
    pipeline_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """创建/启用流转前的配置预检（R5）：返回缺失的 series/sn 及模板向导。"""
    pipeline = await session.get(Pipeline, pipeline_id)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return await _check_pipeline_device_config(
        session, pipeline.source_device_id, pipeline.action
    )


# ── 告警规则与事件（R1 / R2 / R3） ──────────────────────────────────────────
@router.get("/alert-rules", response_model=list[AlertRuleResponse])
async def list_alert_rules(
    session: AsyncSession = Depends(get_db_session),
) -> list[AlertRule]:
    """List all alert rules."""
    result = await session.execute(
        select(AlertRule).order_by(AlertRule.created_at.desc())
    )
    return list(result.scalars().all())


@router.post(
    "/alert-rules",
    response_model=AlertRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_alert_rule(
    data: AlertRuleCreate,
    session: AsyncSession = Depends(get_db_session),
) -> AlertRule:
    """Create a new alert rule."""
    rule = AlertRule(**data.model_dump())
    session.add(rule)
    await session.commit()
    await session.refresh(rule)
    return rule


@router.get("/alert-rules/{rule_id}", response_model=AlertRuleResponse)
async def get_alert_rule(
    rule_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> AlertRule:
    """Get a single alert rule."""
    rule = await session.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rule


@router.put("/alert-rules/{rule_id}", response_model=AlertRuleResponse)
async def update_alert_rule(
    rule_id: str,
    data: AlertRuleUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> AlertRule:
    """Update an alert rule."""
    rule = await session.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(rule, key, value)
    await session.commit()
    await session.refresh(rule)
    return rule


@router.delete("/alert-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_alert_rule(
    rule_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete an alert rule."""
    rule = await session.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    await session.delete(rule)
    await session.commit()


@router.get("/alerts", response_model=list[AlertEventResponse])
async def list_alerts(
    active: bool | None = Query(None, description="仅返回活动告警"),
    session: AsyncSession = Depends(get_db_session),
) -> list[AlertEvent]:
    """List alert events (newest first). Use ?active=true for the ops board."""
    stmt = select(AlertEvent).order_by(AlertEvent.created_at.desc())
    if active is True:
        stmt = stmt.where(AlertEvent.status == "active")
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.post("/alerts/{alert_id}/ack")
async def ack_alert(
    alert_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """确认告警，闭合责任链（R2）。"""
    alert = await session.get(AlertEvent, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.status = "acked"
    alert.acked_at = datetime.utcnow()
    await session.commit()
    return {"status": "acked", "alert_id": alert_id}


@router.post("/alerts/{alert_id}/assign")
async def assign_alert(
    alert_id: str,
    data: dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """指派告警给责任人（R2 责任链）。"""
    alert = await session.get(AlertEvent, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.assigned_to = (data or {}).get("assignee") or None
    await session.commit()
    return {
        "status": "assigned",
        "alert_id": alert_id,
        "assigned_to": alert.assigned_to,
    }


# ── 行为埋点（R7） ─────────────────────────────────────────────────────────
@router.post("/events", status_code=status.HTTP_201_CREATED)
async def create_event(
    data: AnalyticsEventCreate,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """接收前端行为埋点事件并落库（AnalyticsEvent）。失败不影响主流程。"""
    evt = AnalyticsEvent(
        event=data.event,
        payload_json=data.payload,
        session_id=data.session_id,
        user_id=data.user_id,
    )
    session.add(evt)
    await session.commit()
    return {"status": "ok"}


# Log endpoints - support filtering by device, level, time range
@router.get("/logs/device", response_model=list[DeviceLogResponse])
async def list_device_logs(
    device_id: str | None = Query(None, description="Filter by device ID"),
    level: str | None = Query(
        None, description="Filter by log level (info/warning/error)"
    ),
    start_time: datetime | None = Query(None, description="Start time (inclusive)"),
    end_time: datetime | None = Query(None, description="End time (inclusive)"),
    limit: int = Query(100, ge=1, le=1000, description="Max number of logs"),
    session: AsyncSession = Depends(get_db_session),
) -> list[DeviceLog]:
    """List device logs with optional filtering by device, level, and time range."""
    query = select(DeviceLog)
    if device_id:
        query = query.where(DeviceLog.device_id == device_id)
    if level:
        query = query.where(DeviceLog.level == level)
    if start_time:
        query = query.where(DeviceLog.created_at >= start_time)
    if end_time:
        query = query.where(DeviceLog.created_at <= end_time)
    query = query.order_by(DeviceLog.created_at.desc()).limit(limit)
    result = await session.execute(query)
    return list(result.scalars().all())


@router.get("/logs/pipeline", response_model=list[PipelineLogResponse])
async def list_pipeline_logs(
    pipeline_id: str | None = Query(None, description="Filter by pipeline ID"),
    limit: int = Query(100, ge=1, le=1000, description="Max number of logs"),
    session: AsyncSession = Depends(get_db_session),
) -> list[PipelineLog]:
    """List pipeline logs."""
    query = select(PipelineLog)
    if pipeline_id:
        query = query.where(PipelineLog.pipeline_id == pipeline_id)
    query = query.order_by(PipelineLog.created_at.desc()).limit(limit)
    result = await session.execute(query)
    return list(result.scalars().all())


# Device interface info
@router.get("/interfaces", response_model=list[InterfaceInfo])
async def list_interfaces() -> list[dict[str, Any]]:
    """List all available device interfaces with metadata.

    Each interface represents a complete device protocol implementation
    that includes transport layer, data parsing, and data point definitions.
    """
    result = []

    # Highway SDK vendor interfaces (complete implementations)
    try:
        from HighwayView.drivers.registry import DriverRegistry

        for protocol_type, vendor in DriverRegistry.list():
            try:
                from highway_sdk.vendors.registry import (
                    registry as sdk_registry,
                )

                meta = sdk_registry.get(vendor)
                # Discover collection tasks by scanning device class methods
                data_points = []
                device_cls = meta.device_class
                if isinstance(device_cls, str):
                    import importlib

                    module_path, class_name = device_cls.rsplit(".", 1)
                    module = importlib.import_module(module_path)
                    device_cls = getattr(module, class_name)

                for name in dir(device_cls):
                    if name.startswith("get_") and not name.startswith("_"):
                        attr = getattr(device_cls, name)
                        if callable(attr):
                            point_name = name[4:]  # strip "get_"
                            data_points.append(
                                {
                                    "name": point_name,
                                    "address": point_name,
                                    "label": TASK_LABELS.get(point_name, point_name),
                                }
                            )

                # Config example with sensible defaults
                config_example = {
                    "host": "192.168.1.100",
                    "port": 5000,
                }

                result.append(
                    {
                        "id": protocol_type,
                        "name": meta.display_name,
                        "device_type": meta.device_type,
                        "transport": "tcp",
                        "description": meta.description,
                        "config_schema": config_example,
                        "data_points": data_points,
                        "source": "highway_sdk",
                    }
                )
            except Exception as e:
                from loguru import logger as _logger

                _logger.warning("Failed to load highway_sdk vendor '{}': {}", vendor, e)
    except ImportError:
        pass

    # Legacy protocol interfaces (transport-only, need manual point config)
    for name in ProtocolRegistry.list_protocols():
        # mqtt, http, websocket, modbus_tcp all over TCP; only udp uses UDP
        transport = "udp" if name == "udp" else "tcp"

        result.append(
            {
                "id": name,
                "name": name.upper(),
                "device_type": "generic",
                "transport": transport,
                "description": f"{name.upper()} protocol adapter",
                "config_schema": {},
                "data_points": [],
                "source": "legacy",
            }
        )

    return result
