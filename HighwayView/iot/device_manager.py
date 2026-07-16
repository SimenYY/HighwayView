"""DeviceManager for the IoT platform.

Manages device lifecycle: connect → receive data → disconnect.
Uses unified DeviceDriver interface and DeviceTask for per-device management.

Refactored per first-principles review:
- Auto-discovers data points from device interface on start (no manual creation)
- _write_batch uses upsert logic (auto-creates unknown tags, no silent data loss)
- Logs include level field (info/warning/error)
- Device loaded without template (protocol_type stored directly on device)

Data Flow:
    Read Path:
        Push mode: Device -> Driver.callback -> DeviceTask
            -> DeviceManager._handle_data -> DB
        Poll mode: DeviceTask._poll_loop -> Driver.read -> DeviceTask
            -> DeviceManager._handle_data -> DB
    Write Path:
        API -> DeviceManager.write -> DeviceTask.write_queue
            -> Driver.write -> Device
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from HighwayView.db.models.iot import (
    DataPoint,
    Device,
    DeviceLog,
    DeviceStatus,
)
from HighwayView.drivers.factory import DriverFactory
from HighwayView.iot.task import DeviceTask


def _infer_data_type(value: Any) -> str:
    """根据 Python 值推断数据点位类型。

    第一性原理：data_type 反映实际 value 的类型，而非硬编码 "float"。
    bool 必须在 int 前判断（isinstance(True, int) == True）。
    dict/list 归为 json（走 raw_value 字段，value 置 None）。
    """
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, (dict, list)):
        return "json"
    return "str"


async def _probe_reachability(host: str, port: int) -> tuple[bool, bool]:
    """TCP reachability check with secondary IP probe.

    Returns (ip_reachable, port_open):
    - Success → (True, True)
    - ConnectionRefusedError → (True, False) — host up, port closed
    - Timeout on target port → secondary probe on ports 80/443 to
      distinguish "host down" from "port firewalled on a live host".
    """
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=3.0
        )
        writer.close()
        await writer.wait_closed()
        return (True, True)
    except ConnectionRefusedError:
        return (True, False)
    except (TimeoutError, OSError):
        # Target port timed out — could be host down OR port firewalled.
        # Probe well-known ports: if host responds with RST or accepts
        # any connection, the IP is reachable.
        return await _secondary_ip_probe(host)


async def _secondary_ip_probe(host: str) -> tuple[bool, bool]:
    """Probe ports 80/443 to determine if IP is reachable.

    - ConnectionRefusedError on any port → host is up → (True, False)
    - Success on any port → host is up → (True, False)
    - All probes time out → host is down → (False, False)
    """
    for probe_port in (80, 443):
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(host, probe_port), timeout=1.5
            )
            writer.close()
            await writer.wait_closed()
            return (True, False)  # IP reachable, target port not open
        except ConnectionRefusedError:
            return (True, False)  # Host responded with RST — IP reachable
        except (TimeoutError, OSError):
            continue
    return (False, False)  # All probes failed — IP not reachable


class DeviceManager:
    """Manages device connections and data collection."""

    def __init__(self, session_factory: Callable[[], Any]) -> None:
        self.session_factory = session_factory
        self.tasks: dict[str, DeviceTask] = {}
        self.running = False

        # Performance optimization: batch write queue
        self._data_queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        self._batch_task: asyncio.Task[None] | None = None
        self._batch_interval = 0.1  # 100ms batch window

        # Status cache to avoid redundant DB writes
        self._status_cache: dict[str, DeviceStatus] = {}

        # Pipeline engine (set by lifespan after creation)
        self.pipeline_engine: Any = None

    async def start(self) -> None:
        """Start the device manager."""
        self.running = True
        self._batch_task = asyncio.create_task(self._batch_write_loop())
        logger.info("Device manager started")

    async def stop(self) -> None:
        """Stop the device manager and disconnect all devices."""
        self.running = False
        if self._batch_task:
            self._batch_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._batch_task
        for _device_id, task in list(self.tasks.items()):
            await task.stop()
        self.tasks.clear()
        logger.info("Device manager stopped")

    async def start_device(self, device_id: str) -> None:
        """Start data collection for a device.

        1. Load device from DB (with points preloaded).
        2. Auto-discover data points from interface (for highway_sdk devices).
        3. Create DeviceDriver via DriverFactory.
        4. Create DeviceTask and start it.
        """
        if device_id in self.tasks:
            logger.warning("Device %s already running", device_id)
            return

        async with self.session_factory() as session:
            result = await session.execute(
                select(Device)
                .where(Device.id == device_id)
                .options(selectinload(Device.points))
            )
            device = result.scalars().first()
            if not device:
                logger.error(f"Device {device_id} not found")
                return

            if not device.enabled:
                logger.warning(f"Device {device_id} is disabled")
                return

            # Auto-discover data points from interface
            await self._auto_discover_points(session, device)

            driver = DriverFactory.create(device)
            if not driver:
                logger.error(f"No driver available for device {device_id}")
                await self._log_device_event(
                    session,
                    device_id,
                    "error",
                    f"No driver for protocol {device.protocol_type.value}",
                    level="error",
                )
                return

            task = DeviceTask(
                device_id=device_id,
                driver=driver,
                poll_interval=device.poll_interval,
                status_callback=self._on_status_change,
                data_callback=self._handle_data,
            )
            await task.start()

            self.tasks[device_id] = task
            await self._log_device_event(
                session,
                device_id,
                "connect",
                f"Device started (protocol: {device.protocol_type.value})",
                level="info",
            )
            logger.info(f"Started device {device_id}")

    async def _auto_discover_points(
        self, session: AsyncSession, device: Device
    ) -> None:
        """Auto-discover data points for CMS devices.

        highway-sdk v6 uses CmsTags.flatten() which outputs flat key-value
        pairs (e.g. brightness, text_0, font_0). Point addresses are the
        flat field names, NOT the get_xxx task names. Points are auto-created
        by _write_batch upsert on first successful poll, so this method is
        a no-op — it only logs the available collection tasks for visibility.
        """
        protocol_type = device.protocol_type.value

        if not protocol_type.startswith("cms_"):
            return

        try:
            from highway_sdk.vendors.registry import registry as sdk_registry

            vendor = protocol_type[4:]  # Remove "cms_" prefix
            meta = sdk_registry.get(vendor)
            device_cls = meta.device_class
            if isinstance(device_cls, str):
                import importlib

                module_path, class_name = device_cls.rsplit(".", 1)
                module = importlib.import_module(module_path)
                device_cls = getattr(module, class_name)

            # Log available collection tasks (get_xxx methods)
            tasks = [
                name[4:]
                for name in dir(device_cls)
                if name.startswith("get_")
                and not name.startswith("_")
                and callable(getattr(device_cls, name))
            ]
            selected = (device.config or {}).get("tasks")
            active = [t for t in tasks if not selected or t in selected]
            logger.info(
                f"Device {device.id} collection tasks: {active} "
                f"(points auto-created on first poll via flatten())"
            )

        except Exception as e:
            logger.warning(f"Failed to scan tasks for device {device.id}: {e}")

    async def stop_device(self, device_id: str) -> None:
        """Stop data collection for a device."""
        if device_id not in self.tasks:
            logger.warning(f"Device {device_id} not running")
            return

        task = self.tasks.pop(device_id)
        await task.stop()

        async with self.session_factory() as session:
            await self._log_device_event(
                session, device_id, "disconnect", "Device stopped", level="info"
            )

        logger.info(f"Stopped device {device_id}")

    async def write(self, device_id: str, point_address: str, value: Any) -> bool:
        """Write a value to a device data point."""
        if device_id not in self.tasks:
            logger.error(f"Device {device_id} not running")
            return False

        task = self.tasks[device_id]
        success = await task.write(point_address, value)

        if success:
            logger.info(f"Wrote {point_address}={value} to device {device_id}")
            async with self.session_factory() as session:
                await self._log_device_event(
                    session,
                    device_id,
                    "write",
                    f"{point_address}={value}",
                    direction="out",
                    level="info",
                )
        else:
            logger.error(f"Failed to write {point_address} to device {device_id}")
            async with self.session_factory() as session:
                await self._log_device_event(
                    session,
                    device_id,
                    "error",
                    f"Write failed: {point_address}={value}",
                    level="error",
                )

        return success

    async def _handle_data(self, device_id: str, tags: dict[str, Any]) -> None:
        """Handle data received from a device. Queue for batch processing."""
        logger.debug(f"Device {device_id} received data: {tags}")
        await self._data_queue.put((device_id, tags))

        # Forward to pipeline engine (event-driven, no polling)
        if self.pipeline_engine:
            try:
                await self.pipeline_engine.forward(device_id, tags)
            except Exception as e:
                logger.warning(f"Pipeline forward error for device {device_id}: {e}")

        # Broadcast to WebSocket clients
        try:
            from HighwayView.web.api.ws import ws_manager

            await ws_manager.broadcast_data(device_id, tags)
        except Exception as e:
            logger.warning(f"Failed to broadcast data for device {device_id}: {e}")

    async def _batch_write_loop(self) -> None:
        """Batch write loop - process queued data in batches."""
        while self.running:
            try:
                batch: dict[str, dict[str, Any]] = {}
                batch_start = asyncio.get_event_loop().time()

                while (
                    asyncio.get_event_loop().time() - batch_start < self._batch_interval
                ):
                    try:
                        device_id, tags = await asyncio.wait_for(
                            self._data_queue.get(), timeout=0.01
                        )
                        if device_id in batch:
                            batch[device_id].update(tags)
                        else:
                            batch[device_id] = tags.copy()
                    except TimeoutError:
                        break

                if batch:
                    await self._write_batch(batch)

                await asyncio.sleep(0.05)  # 50ms cycle

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Batch write error: {e}")
                await asyncio.sleep(0.1)

    async def _write_batch(self, batch: dict[str, dict[str, Any]]) -> None:
        """Write a batch of device data to DB (upsert logic).

        Auto-creates DataPoint rows for unknown tags (no silent data loss).
        For push-mode devices, this ensures all reported tags are stored.
        """
        async with self.session_factory() as session:
            device_ids = list(batch.keys())
            result = await session.execute(
                select(DataPoint).where(DataPoint.device_id.in_(device_ids))
            )
            points = result.scalars().all()

            # Group points by (device_id, address) for fast lookup
            points_map: dict[tuple[str, str], DataPoint] = {}
            for point in points:
                points_map[(point.device_id, point.address)] = point

            updated_count = 0
            created_count = 0

            for device_id, tags in batch.items():
                for tag_addr, value in tags.items():
                    if value is None:
                        continue

                    key = (device_id, tag_addr)
                    point = points_map.get(key)

                    if point is None:
                        # Auto-create missing data point (upsert)
                        point = DataPoint(
                            device_id=device_id,
                            name=tag_addr,
                            address=tag_addr,
                            data_type=_infer_data_type(value),
                        )
                        session.add(point)
                        points_map[key] = point
                        created_count += 1
                    else:
                        # 更新类型以反映当前值的真实类型
                        # （避免历史硬编码的 "float" 与实际 str/json 值不一致）
                        point.data_type = _infer_data_type(value)

                    # value 字段仅存数值类型（DB schema 限定为 Float）；
                    # str/dict/list 走 raw_value，value 置 None。
                    if isinstance(value, (bool, int, float)):
                        point.value = float(value)
                    else:
                        point.value = None
                    # Store dicts/lists as JSON. default=str handles
                    # datetime and other non-serializable types by calling
                    # str() on them (e.g., datetime → "2026-07-09 10:30:00").
                    if isinstance(value, (dict, list)):
                        point.raw_value = json.dumps(
                            value, ensure_ascii=False, default=str
                        )
                    else:
                        point.raw_value = str(value)
                    point.updated_at = datetime.utcnow()
                    updated_count += 1

            if updated_count or created_count:
                await session.commit()
                logger.debug(
                    f"Batch: updated {updated_count}, created {created_count} points "
                    f"for {len(batch)} devices"
                )

    async def _on_status_change(self, device_id: str, status: DeviceStatus) -> None:
        """Handle device status change (with deduplication)."""
        cached_status = self._status_cache.get(device_id)
        if cached_status == status:
            return

        self._status_cache[device_id] = status
        level = "info" if status != DeviceStatus.ERROR else "error"
        logger.log(level.upper(), f"Device {device_id} status -> {status.value}")

        async with self.session_factory() as session:
            await self._update_device_status(session, device_id, status)

        try:
            from HighwayView.web.api.ws import ws_manager

            driver_running = device_id in self.tasks
            reachable = status != DeviceStatus.OFFLINE
            await ws_manager.broadcast_status(device_id, driver_running, reachable)
        except Exception as e:
            logger.warning(f"Failed to broadcast status for device {device_id}: {e}")

    async def _update_device_status(
        self, session: AsyncSession, device_id: str, status: DeviceStatus
    ) -> None:
        """Update device status in DB."""
        device = await session.get(Device, device_id)
        if device:
            device.status = status
            device.last_seen = datetime.utcnow()
            await session.commit()

    async def _log_device_event(
        self,
        session: AsyncSession,
        device_id: str,
        event_type: str,
        payload: str,
        direction: str = "in",
        level: str = "info",
    ) -> None:
        """Log a device event to DB with severity level."""
        log = DeviceLog(
            device_id=device_id,
            event_type=event_type,
            direction=direction,
            level=level,
            payload=payload,
        )
        session.add(log)
        await session.commit()

    # ── On-demand reachability check (manual refresh) ────────────────────

    async def refresh_all_reachability(self) -> list[dict[str, Any]]:
        """Check IP + port reachability for ALL devices on demand.

        Updates the DB and returns a summary list. Called by the
        POST /devices/refresh-status endpoint when the user clicks
        "刷新通信状态".

        Uses asyncio.Semaphore(20) to bound concurrent TCP connects for
        1000+ device scalability.
        """
        async with self.session_factory() as session:
            result = await session.execute(select(Device))
            devices = list(result.scalars().all())

        sem = asyncio.Semaphore(20)

        async def check_one(d: Device) -> tuple[str, str, bool, bool] | None:
            config = d.config or {}
            host = config.get("host")
            port = config.get("port", 5000)
            if not host:
                return (d.id, d.name, False, False)
            async with sem:
                ip_r, port_o = await self._check_reachability(host, port)
            return (d.id, d.name, ip_r, port_o)

        results = await asyncio.gather(
            *[check_one(d) for d in devices], return_exceptions=True
        )

        summary: list[dict[str, Any]] = []
        async with self.session_factory() as session:
            for r in results:
                if not isinstance(r, tuple):
                    continue
                dev_id, dev_name, ip_r, port_o = r
                device = await session.get(Device, dev_id)
                if not device:
                    continue
                device.ip_reachable = ip_r
                device.reachable = port_o
                summary.append(
                    {
                        "device_id": dev_id,
                        "device_name": dev_name,
                        "ip_reachable": ip_r,
                        "port_open": port_o,
                    }
                )
            await session.commit()

        return summary

    async def _check_reachability(self, host: str, port: int) -> tuple[bool, bool]:
        """Check IP and port reachability. Delegates to module-level helper."""
        return await _probe_reachability(host, port)
