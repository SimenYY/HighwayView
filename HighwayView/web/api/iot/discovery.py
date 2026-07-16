"""设备自动发现 API 端点。

POST   /devices/scan              启动扫描（异步，返回 task_id）
GET    /devices/scan/{task_id}    查询扫描进度和结果
POST   /devices/scan/{task_id}/import  勾选导入发现的设备

扫描任务状态存内存，进程重启丢失（符合临时扫描语义）。
同时只允许 1 个扫描任务运行，防止网络风暴。
"""

import asyncio
import ipaddress
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from HighwayView.db.dependencies import get_db_session
from HighwayView.db.models.iot import Device, ProtocolType
from HighwayView.iot.scanner import (
    DiscoveredDevice,
    ScanProgress,
    ScanTask,
    scan_network,
)
from HighwayView.web.api.iot.schemas import (
    DiscoveredDeviceResponse,
    ImportRequest,
    ImportResponse,
    ImportResultItem,
    ScanProgressResponse,
    ScanRequest,
    ScanResultResponse,
    ScanTaskResponse,
)

router = APIRouter()

# 模块级扫描任务存储：task_id -> ScanTask
# 同时只允许 1 个扫描任务运行（_current_task_id 标记）
_scan_tasks: dict[str, ScanTask] = {}
_current_task_id: str | None = None


def _make_task_id() -> str:
    return uuid.uuid4().hex[:12]


def _discovered_to_response(d: DiscoveredDevice) -> DiscoveredDeviceResponse:
    return DiscoveredDeviceResponse(
        ip=d.ip,
        port=d.port,
        vendor=d.vendor,
        protocol_type=d.protocol_type,
        display_name=d.display_name,
        brightness=d.brightness,
    )


def _progress_to_response(p: ScanProgress) -> ScanProgressResponse:
    return ScanProgressResponse(
        phase=p.phase, total=p.total, done=p.done, found=p.found
    )


def _task_to_response(task: ScanTask) -> ScanResultResponse:
    return ScanResultResponse(
        task_id=task.task_id,
        status=task.status,
        progress=_progress_to_response(task.progress),
        devices=[_discovered_to_response(d) for d in task.devices],
        started_at=task.started_at,
        finished_at=task.finished_at,
        error=task.error,
    )


async def _run_scan(task: ScanTask, params: ScanRequest) -> None:
    """后台扫描协程。"""
    global _current_task_id  # noqa: PLW0603
    try:

        def on_progress(p: ScanProgress) -> None:
            task.progress = p

        devices = await scan_network(
            cidr=params.cidr,
            ports=params.ports,
            probe_timeout=params.probe_timeout,
            concurrency=params.concurrency,
            on_progress=on_progress,
        )
        task.devices = devices
        task.status = "done"
        task.progress = ScanProgress(
            phase="done", total=len(devices), done=len(devices), found=len(devices)
        )
    except Exception as e:
        logger.exception(f"扫描任务 {task.task_id} 失败")
        task.status = "error"
        task.error = str(e)
        task.progress = ScanProgress(phase="error")
    finally:
        task.finished_at = datetime.now()
        _current_task_id = None


@router.post("/devices/scan", status_code=status.HTTP_202_ACCEPTED)
async def start_scan(params: ScanRequest) -> ScanTaskResponse:
    """启动扫描任务（异步，立即返回 task_id）。

    同时只允许 1 个扫描任务运行，第二个请求返回 409。
    """
    global _current_task_id  # noqa: PLW0603

    # CIDR 校验
    try:
        network = ipaddress.ip_network(params.cidr, strict=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"无效的网段: {e}") from e

    if not params.ports:
        raise HTTPException(status_code=400, detail="端口列表不能为空")

    # 并发限制：同时只允许 1 个扫描任务
    if _current_task_id is not None and _current_task_id in _scan_tasks:
        existing = _scan_tasks[_current_task_id]
        if existing.status == "running":
            raise HTTPException(
                status_code=409,
                detail=(
                    f"已有扫描任务正在运行 (task_id={_current_task_id})，"
                    f"请等待完成后再启动"
                ),
            )

    task_id = _make_task_id()
    task = ScanTask(
        task_id=task_id,
        status="running",
        started_at=datetime.now(),
    )
    _scan_tasks[task_id] = task
    _current_task_id = task_id

    # 后台执行
    asyncio.create_task(_run_scan(task, params))  # noqa: RUF006

    total_ips = len(list(network.hosts())) or 1
    return ScanTaskResponse(task_id=task_id, status="running", total_ips=total_ips)


@router.get("/devices/scan/{task_id}")
async def get_scan_result(task_id: str) -> ScanResultResponse:
    """查询扫描进度和结果。"""
    task = _scan_tasks.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="扫描任务不存在或已过期")
    return _task_to_response(task)


@router.post("/devices/scan/{task_id}/import")
async def import_devices(
    task_id: str,
    data: ImportRequest,
    session: AsyncSession = Depends(get_db_session),
) -> ImportResponse:
    """勾选导入发现的设备到平台。

    去重: (host, port, protocol_type) 已存在则跳过。
    自动命名: 未提供 name 时生成 {display_name}-{N}。
    """
    task = _scan_tasks.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="扫描任务不存在或已过期")

    if task.status != "done":
        raise HTTPException(status_code=400, detail="扫描任务尚未完成，无法导入")

    # 构建扫描结果索引，校验导入项是否来自本次扫描
    discovered_map: dict[tuple[str, int, str], DiscoveredDevice] = {}
    for d in task.devices:
        discovered_map[(d.ip, d.port, d.protocol_type)] = d

    details: list[ImportResultItem] = []
    created = 0
    skipped = 0
    failed = 0

    for item in data.devices:
        key = (item.ip, item.port, item.protocol_type)
        discovered = discovered_map.get(key)
        if not discovered:
            details.append(
                ImportResultItem(
                    ip=item.ip,
                    port=item.port,
                    protocol_type=item.protocol_type,
                    name=item.name or "",
                    status="error",
                    message="该项不在扫描结果中",
                )
            )
            failed += 1
            continue

        # 校验 protocol_type 合法
        try:
            proto = ProtocolType(item.protocol_type)
        except ValueError:
            details.append(
                ImportResultItem(
                    ip=item.ip,
                    port=item.port,
                    protocol_type=item.protocol_type,
                    name=item.name or "",
                    status="error",
                    message=f"未知协议类型: {item.protocol_type}",
                )
            )
            failed += 1
            continue

        # 去重: 查询 DB 是否已存在相同 (host, port, protocol_type)
        existing = await session.execute(
            select(Device).where(
                Device.protocol_type == proto,
                Device.config["host"].as_string() == item.ip,
                Device.config["port"].as_integer() == item.port,
            )
        )
        if existing.scalars().first():
            details.append(
                ImportResultItem(
                    ip=item.ip,
                    port=item.port,
                    protocol_type=item.protocol_type,
                    name=item.name or discovered.display_name,
                    status="skipped",
                    message="设备已存在（相同 IP+端口+厂商）",
                )
            )
            skipped += 1
            continue

        # 自动命名: {display_name}-{N}（N = 该厂商现有设备数 + 1）
        name = item.name
        if not name:
            count_query = await session.execute(
                select(Device).where(Device.protocol_type == proto)
            )
            existing_count = len(count_query.scalars().all())
            name = f"{discovered.display_name}-{existing_count + 1}"

        # 名称唯一性校验
        name_check = await session.execute(select(Device).where(Device.name == name))
        if name_check.scalars().first():
            details.append(
                ImportResultItem(
                    ip=item.ip,
                    port=item.port,
                    protocol_type=item.protocol_type,
                    name=name,
                    status="error",
                    message=f"设备名称 '{name}' 已存在",
                )
            )
            failed += 1
            continue

        # 创建设备
        device = Device(
            name=name,
            protocol_type=proto,
            config={"host": item.ip, "port": item.port},
        )
        session.add(device)
        try:
            await session.commit()
            await session.refresh(device)
            details.append(
                ImportResultItem(
                    ip=item.ip,
                    port=item.port,
                    protocol_type=item.protocol_type,
                    name=name,
                    status="created",
                    message=f"设备 {name} 创建成功",
                )
            )
            created += 1
        except Exception as e:
            await session.rollback()
            logger.exception(f"导入设备失败: {item.ip}:{item.port}")
            details.append(
                ImportResultItem(
                    ip=item.ip,
                    port=item.port,
                    protocol_type=item.protocol_type,
                    name=name,
                    status="error",
                    message=str(e),
                )
            )
            failed += 1

    return ImportResponse(
        created=created, skipped=skipped, failed=failed, details=details
    )
