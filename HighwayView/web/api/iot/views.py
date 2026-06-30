"""IoT platform API views."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from HighwayView.db.dependencies import get_db_session
from HighwayView.db.models.iot import (
    DataPoint,
    Device,
    DeviceLog,
    DeviceTemplate,
    Pipeline,
    PipelineLog,
    Rule,
)
from HighwayView.iot import DeviceManager
from HighwayView.protocols import ProtocolRegistry
from HighwayView.web.api.iot.schemas import (
    DataPointCreate,
    DataPointResponse,
    DeviceCreate,
    DeviceLogResponse,
    DeviceResponse,
    DeviceTemplateCreate,
    DeviceTemplateResponse,
    DeviceUpdate,
    DeviceWrite,
    PipelineCreate,
    PipelineLogResponse,
    PipelineResponse,
    ProtocolInfo,
    RuleCreate,
    RuleResponse,
)

router = APIRouter()


# Device control endpoints
@router.post("/devices/{device_id}/start")
async def start_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
):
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
):
    """Stop data collection for a device."""
    device_manager: DeviceManager = request.app.state.device_manager
    await device_manager.stop_device(device_id)
    return {"status": "stopped", "device_id": device_id}


@router.post("/devices/{device_id}/write")
async def write_device(
    device_id: str,
    data: DeviceWrite,
    request: Request,
):
    """Write a value to a device data point."""
    device_manager: DeviceManager = request.app.state.device_manager
    success = await device_manager.write(device_id, data.point_address, data.value)
    if success:
        return {"status": "success", "device_id": device_id}
    raise HTTPException(status_code=400, detail="Write failed")


# Device Template endpoints
@router.get("/templates", response_model=list[DeviceTemplateResponse])
async def list_templates(
    session: AsyncSession = Depends(get_db_session),
) -> list[DeviceTemplate]:
    """List all device templates."""
    result = await session.execute(select(DeviceTemplate))
    return list(result.scalars().all())


@router.post(
    "/templates",
    response_model=DeviceTemplateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_template(
    data: DeviceTemplateCreate,
    session: AsyncSession = Depends(get_db_session),
) -> DeviceTemplate:
    """Create a new device template."""
    template = DeviceTemplate(**data.model_dump())
    session.add(template)
    await session.commit()
    await session.refresh(template)
    return template


@router.get("/templates/{template_id}", response_model=DeviceTemplateResponse)
async def get_template(
    template_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> DeviceTemplate:
    """Get a device template by ID."""
    template = await session.get(DeviceTemplate, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return template


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete a device template."""
    template = await session.get(DeviceTemplate, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    result = await session.execute(
        select(Device).where(Device.template_id == template_id)
    )
    devices = result.scalars().all()
    if devices:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete template with {len(devices)} associated devices",
        )

    await session.delete(template)
    await session.commit()


# Device endpoints
@router.get("/devices", response_model=list[DeviceResponse])
async def list_devices(
    session: AsyncSession = Depends(get_db_session),
) -> list[Device]:
    """List all devices."""
    result = await session.execute(select(Device))
    return list(result.scalars().all())


@router.post(
    "/devices", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED
)
async def create_device(
    data: DeviceCreate,
    session: AsyncSession = Depends(get_db_session),
) -> Device:
    """Create a new device."""
    device = Device(**data.model_dump())
    session.add(device)
    await session.commit()
    await session.refresh(device)
    return device


@router.get("/devices/{device_id}", response_model=DeviceResponse)
async def get_device(
    device_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> Device:
    """Get a device by ID."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.put("/devices/{device_id}", response_model=DeviceResponse)
async def update_device(
    device_id: str,
    data: DeviceUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> Device:
    """Update a device."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(device, key, value)
    await session.commit()
    await session.refresh(device)
    return device


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    device_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete a device."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    await session.delete(device)
    await session.commit()


# Data Point endpoints
@router.get("/devices/{device_id}/points", response_model=list[DataPointResponse])
async def list_points(
    device_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> list[DataPoint]:
    """List all data points for a device."""
    result = await session.execute(
        select(DataPoint).where(DataPoint.device_id == device_id)
    )
    return list(result.scalars().all())


@router.post(
    "/devices/{device_id}/points",
    response_model=DataPointResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_point(
    device_id: str,
    data: DataPointCreate,
    session: AsyncSession = Depends(get_db_session),
) -> DataPoint:
    """Create a new data point."""
    point = DataPoint(**data.model_dump())
    session.add(point)
    await session.commit()
    await session.refresh(point)
    return point


@router.delete("/points/{point_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_point(
    point_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete a data point."""
    point = await session.get(DataPoint, point_id)
    if not point:
        raise HTTPException(status_code=404, detail="Point not found")
    await session.delete(point)
    await session.commit()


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
    session.add(pipeline)
    await session.commit()
    await session.refresh(pipeline)
    return pipeline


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


# Rule endpoints
@router.get("/rules", response_model=list[RuleResponse])
async def list_rules(
    session: AsyncSession = Depends(get_db_session),
) -> list[Rule]:
    """List all rules."""
    result = await session.execute(select(Rule))
    return list(result.scalars().all())


@router.post("/rules", response_model=RuleResponse, status_code=status.HTTP_201_CREATED)
async def create_rule(
    data: RuleCreate,
    session: AsyncSession = Depends(get_db_session),
) -> Rule:
    """Create a new rule."""
    rule = Rule(**data.model_dump())
    session.add(rule)
    await session.commit()
    await session.refresh(rule)
    return rule


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete a rule."""
    rule = await session.get(Rule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    await session.delete(rule)
    await session.commit()


# Log endpoints
@router.get("/logs/device", response_model=list[DeviceLogResponse])
async def list_device_logs(
    device_id: str | None = Query(None, description="Filter by device ID"),
    limit: int = Query(100, ge=1, le=1000, description="Max number of logs"),
    session: AsyncSession = Depends(get_db_session),
) -> list[DeviceLog]:
    """List device logs."""
    query = select(DeviceLog)
    if device_id:
        query = query.where(DeviceLog.device_id == device_id)
    query = query.order_by(DeviceLog.created_at.desc()).limit(limit)
    result = await session.execute(query)
    return list(result.scalars().all())


@router.get("/logs/pipeline", response_model=list[PipelineLogResponse])
async def list_pipeline_logs(
    pipeline_id: str | None = Query(None, description="Filter by pipeline ID"),
    rule_id: str | None = Query(None, description="Filter by rule ID"),
    limit: int = Query(100, ge=1, le=1000, description="Max number of logs"),
    session: AsyncSession = Depends(get_db_session),
) -> list[PipelineLog]:
    """List pipeline logs."""
    query = select(PipelineLog)
    if pipeline_id:
        query = query.where(PipelineLog.pipeline_id == pipeline_id)
    if rule_id:
        query = query.where(PipelineLog.rule_id == rule_id)
    query = query.order_by(PipelineLog.created_at.desc()).limit(limit)
    result = await session.execute(query)
    return list(result.scalars().all())


# Protocol info
@router.get("/protocols", response_model=list[ProtocolInfo])
async def list_protocols() -> list[dict[str, Any]]:
    """List all supported protocols."""
    protocols = ProtocolRegistry.list_protocols()
    result = []
    for name in protocols:
        result.append(
            {
                "name": name,
                "description": f"{name.upper()} protocol adapter",
                "config_schema": {},
            }
        )
    return result
