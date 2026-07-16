"""设备自动发现扫描器。

两阶段扫描：
1. 网段 TCP 端口扫描（asyncio.open_connection + Semaphore 限流）
2. 对开放端口并行尝试 5 个 CMS 厂商驱动识别（create_device + get_brightness）

纯异步，无 DB 依赖。调用方负责任务生命周期管理。
"""

import asyncio
import contextlib
import ipaddress
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from loguru import logger


@dataclass(slots=True)
class DiscoveredDevice:
    """识别成功的设备。"""

    ip: str
    port: int
    vendor: str  # "dianming" / "fenghai" / ...
    protocol_type: str  # "cms_dianming" / ...
    display_name: str  # "电明" / "风海" / ...
    brightness: int | None = None  # 探测时读到的亮度（成功证据）


@dataclass(slots=True)
class ScanProgress:
    """扫描进度。"""

    phase: str  # "port_scan" / "vendor_probe" / "done" / "error"
    total: int = 0
    done: int = 0
    found: int = 0


@dataclass(slots=True)
class ScanTask:
    """扫描任务状态（内存暂存）。"""

    task_id: str
    status: str  # "running" / "done" / "error"
    progress: ScanProgress = field(
        default_factory=lambda: ScanProgress(phase="port_scan")
    )
    devices: list[DiscoveredDevice] = field(default_factory=list)
    started_at: Any = None  # datetime
    finished_at: Any | None = None  # datetime
    error: str | None = None


# 已注册的 CMS 厂商列表（与 drivers/registry.py 保持一致）
_CMS_VENDORS = ["dianming", "fenghai", "sansi", "nova", "xianke"]


def _get_vendor_display_name(vendor: str) -> str:
    """从 highway_sdk VendorRegistry 获取厂商中文显示名。"""
    try:
        from highway_sdk.vendors.registry import registry as vendor_registry

        return vendor_registry.get(vendor).display_name
    except (KeyError, ImportError) as e:
        logger.warning(f"获取厂商 {vendor} 显示名失败: {e}")
        return vendor


async def _tcp_port_open(host: str, port: int, timeout: float) -> bool:
    """TCP connect 探测端口是否开放。"""
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=timeout,
        )
        writer.close()
        await writer.wait_closed()
        return True
    except (TimeoutError, OSError):
        return False


async def _probe_vendor(
    vendor: str,
    ip: str,
    port: int,
    timeout: float,
) -> DiscoveredDevice | None:
    """用单个厂商驱动探测 (ip, port)。

    成功返回 DiscoveredDevice，失败（连接失败/超时/协议不匹配）返回 None。
    """
    try:
        from highway_sdk.core.exceptions import HighwaySDKError
        from highway_sdk.vendors import create_device
    except ImportError as e:
        logger.error(f"highway_sdk 导入失败，无法进行厂商探测: {e}")
        return None

    try:
        device = create_device(vendor, ip, port, timeout=timeout)
    except KeyError:
        logger.warning(f"厂商 {vendor} 未注册")
        return None

    try:
        await device.transport.connect()
        tags = await device.get_brightness()
        # get_brightness 返回 CmsTags，flatten 后含 brightness 字段
        brightness = None
        if hasattr(tags, "brightness"):
            brightness = tags.brightness
        elif hasattr(tags, "flatten"):
            flattened = tags.flatten()
            brightness = flattened.get("brightness")
        return DiscoveredDevice(
            ip=ip,
            port=port,
            vendor=vendor,
            protocol_type=f"cms_{vendor}",
            display_name=_get_vendor_display_name(vendor),
            brightness=brightness,
        )
    except HighwaySDKError:
        # 连接失败/超时/CRC错误/解析错误，均视为该厂商不匹配
        return None
    except Exception as e:
        logger.debug(f"探测 {vendor}@{ip}:{port} 异常: {e}")
        return None
    finally:
        with contextlib.suppress(Exception):
            await device.disconnect()


async def _identify_device(
    ip: str,
    port: int,
    timeout: float,
) -> DiscoveredDevice | None:
    """对单个 (ip, port) 并行尝试所有厂商，返回首个匹配。"""
    tasks = [_probe_vendor(v, ip, port, timeout) for v in _CMS_VENDORS]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for r in results:
        if isinstance(r, DiscoveredDevice):
            return r
    return None


async def scan_network(
    cidr: str,
    ports: list[int],
    probe_timeout: float = 1.0,
    concurrency: int = 50,
    on_progress: Callable[[ScanProgress], None] | None = None,
) -> list[DiscoveredDevice]:
    """两阶段扫描网段内设备。

    Args:
        cidr: 网段，如 "192.168.1.0/24"
        ports: 待扫描端口列表
        probe_timeout: 单次探测超时秒数
        concurrency: 并发数
        on_progress: 进度回调

    Returns:
        识别成功的设备列表
    """
    # 解析 CIDR
    network = ipaddress.ip_network(cidr, strict=False)
    ip_list = [str(ip) for ip in network.hosts()]
    if not ip_list:
        ip_list = [str(network.network_address)]

    total_ports = len(ip_list) * len(ports)
    logger.info(
        f"开始扫描: {cidr} ({len(ip_list)} IP × {len(ports)} 端口 = {total_ports} 探测)"
    )

    sem = asyncio.Semaphore(concurrency)
    open_endpoints: list[tuple[str, int]] = []
    port_done = 0

    async def _scan_port(ip: str, port: int) -> None:
        nonlocal port_done
        async with sem:
            if await _tcp_port_open(ip, port, probe_timeout):
                open_endpoints.append((ip, port))
        port_done += 1
        if on_progress:
            on_progress(
                ScanProgress(
                    phase="port_scan",
                    total=total_ports,
                    done=port_done,
                    found=len(open_endpoints),
                )
            )

    port_tasks = [_scan_port(ip, port) for ip in ip_list for port in ports]
    await asyncio.gather(*port_tasks)

    logger.info(f"端口扫描完成: {len(open_endpoints)} 个开放端口")

    if not open_endpoints:
        if on_progress:
            on_progress(ScanProgress(phase="done", total=0, done=0, found=0))
        return []

    # 阶段2: 厂商识别（并行）
    total_probes = len(open_endpoints)
    probe_done = 0
    found_devices: list[DiscoveredDevice] = []

    async def _identify(ip: str, port: int) -> None:
        nonlocal probe_done
        async with sem:
            result = await _identify_device(ip, port, probe_timeout)
        probe_done += 1
        if result:
            found_devices.append(result)
            logger.info(f"识别成功: {ip}:{port} -> {result.display_name}")
        if on_progress:
            on_progress(
                ScanProgress(
                    phase="vendor_probe",
                    total=total_probes,
                    done=probe_done,
                    found=len(found_devices),
                )
            )

    identify_tasks = [_identify(ip, port) for ip, port in open_endpoints]
    await asyncio.gather(*identify_tasks)

    if on_progress:
        on_progress(
            ScanProgress(
                phase="done",
                total=total_probes,
                done=total_probes,
                found=len(found_devices),
            )
        )

    logger.info(f"扫描完成: 识别到 {len(found_devices)} 台设备")
    return found_devices
