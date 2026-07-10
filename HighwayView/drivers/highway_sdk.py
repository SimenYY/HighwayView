"""HighwaySDKDriver - 统一设备驱动接口

从第一性原理设计，支持三种通信模式：
1. 纯拉模式（Pull）：平台主动请求，设备响应（如 CMS 设备）
2. 纯推模式（Push）：设备主动推送数据（如某些 TCP 设备）
3. 混合模式（Mixed）：同时支持拉和推

核心设计：
- 单连接多路复用：一个 TCP 连接同时处理请求响应和主动推送
- 智能模式检测：自动识别设备支持的通信模式
- 数据路由：区分响应数据和推送数据
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from highway_sdk.core.device import BaseDevice
from highway_sdk.core.tags import BaseTags
from highway_sdk.core.transport import Transport
from pydantic import BaseModel

from HighwayView.drivers.base import DeviceDriver

logger = logging.getLogger(__name__)


def _normalize_sdk_value(value: Any) -> Any:
    """Recursively convert highway_sdk return values to JSON-safe types.

    highway_sdk v5 ``get_xxx`` methods return ``dict`` s that may contain
    nested pydantic models (e.g. ``CmsPlayItem``) and ``datetime`` objects.
    The driver forwards values downstream to the DB layer and the WebSocket
    broadcast, both of which require JSON-serializable structures. We
    normalize once, here, so every consumer gets clean data.

    The previous SDK generation returned flat ``BaseTags`` (primitive
    fields only); v5 enriches results with structured sub-objects. This
    helper is what makes the upgrade transparent to the rest of the stack.
    """
    if isinstance(value, BaseModel):
        return {
            k: _normalize_sdk_value(v) for k, v in value.model_dump().items()
        }
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _normalize_sdk_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_normalize_sdk_value(v) for v in value]
    return value


class HighwaySDKDriver(DeviceDriver):
    """统一 highway_sdk 设备驱动，支持拉/推/混合模式。"""

    def __init__(
        self,
        vendor: str,
        host: str,
        port: int,
        config: dict[str, Any] | None = None,
    ) -> None:
        """初始化驱动。

        Args:
            vendor: 厂商标识（如 "dianming", "fenghai"）
            host: 设备 IP 地址
            port: 设备端口
            config: 额外配置（timeout, auto_reconnect 等）
        """
        self._vendor = vendor
        self._host = host
        self._port = port
        self._config = config or {}

        # 连接状态
        self._device: BaseDevice | None = None
        self._transport: Transport | None = None

        # 模式标识
        self._pull_mode = False  # 支持主动请求
        self._push_mode = False  # 支持主动推送

        # 数据缓存和回调
        self._last_tags: dict[str, Any] = {}
        self._data_callback: Callable[[dict[str, Any]], None] | None = None

        # 并发控制
        self._request_lock = asyncio.Lock()  # 序列化请求
        self._listener_task: asyncio.Task[None] | None = None
        self._listener_paused = False  # 拉模式请求时暂停推送监听

        # 设备能力
        self._read_methods: list[str] = []  # get_xxx 方法列表
        self._write_methods: list[str] = []  # set_xxx 方法列表

    @property
    def device(self) -> BaseDevice | None:
        """获取底层 highway_sdk 设备实例。"""
        return self._device

    @property
    def push_mode(self) -> bool:
        """是否为推模式（用于 DeviceTask 选择循环）。"""
        return self._push_mode and not self._pull_mode

    async def connect(self) -> bool:
        """建立设备连接并检测通信模式。

        使用 highway_sdk v5 官方工厂函数 ``connect_device`` 完成
        ``Transport`` 创建、连接与 ``BaseDevice`` 构造，避免直接依赖
        内部构造细节，提升对 SDK 后续小版本升级的兼容性。
        """
        try:
            # 通过 v5 公共 API 创建并连接设备
            from highway_sdk.vendors import connect_device

            self._device = await connect_device(
                self._vendor,
                self._host,
                self._port,
                timeout=self._config.get("timeout", 3.0),
                auto_reconnect=self._config.get("auto_reconnect", False),
            )
            # 保留传输层引用，供 is_connected / cleanup / 原始监听使用
            self._transport = self._device.transport

            # 检测设备能力
            self._detect_capabilities()

            logger.info(
                "已连接 %s:%s (厂商=%s, 拉模式=%s, 推模式=%s, 读取方法=%d)",
                self._host,
                self._port,
                self._vendor,
                self._pull_mode,
                self._push_mode,
                len(self._read_methods),
            )

            # 启动推送监听器（如果设备支持推模式）
            if self._push_mode:
                await self._start_push_listener()

            return True

        except Exception as e:
            logger.error("连接失败 %s:%s — %s", self._host, self._port, e)
            await self._cleanup()
            return False

    def _detect_capabilities(self) -> None:
        """检测设备支持的通信模式和可用方法。"""
        if not self._device:
            return

        # 发现读取方法（get_xxx）
        self._read_methods = []
        for name in dir(self._device):
            if name.startswith("get_") and not name.startswith("_"):
                attr = getattr(self._device, name)
                if callable(attr) and asyncio.iscoroutinefunction(attr):
                    self._read_methods.append(name)
                    self._pull_mode = True  # 有 get 方法说明支持拉模式

        # 发现写入方法（set_xxx）
        self._write_methods = []
        for name in dir(self._device):
            if name.startswith("set_") and not name.startswith("_"):
                attr = getattr(self._device, name)
                if callable(attr) and asyncio.iscoroutinefunction(attr):
                    self._write_methods.append(name)

        # 检测推模式支持
        # 方式1：显式声明 push_mode 属性
        if hasattr(self._device, "push_mode"):
            self._push_mode = bool(getattr(self._device, "push_mode", False))
        # 方式2：有 subscribe/listen 方法
        elif any(
            hasattr(self._device, method)
            for method in ["subscribe", "listen", "on_data", "start_listening"]
        ) or self._config.get("push_mode", False):
            self._push_mode = True

    async def _start_push_listener(self) -> None:
        """启动后台推送监听器。"""
        if not self._device or not self._push_mode:
            return

        # 根据设备提供的接口选择监听方式
        if hasattr(self._device, "subscribe"):
            self._listener_task = asyncio.create_task(self._listen_subscribe())
        elif hasattr(self._device, "listen"):
            self._listener_task = asyncio.create_task(self._listen_iterator())
        else:
            # 默认监听方式：持续读取传输层数据
            self._listener_task = asyncio.create_task(self._listen_raw())

        logger.info("已启动推送监听器 %s:%s", self._host, self._port)

    async def _listen_subscribe(self) -> None:
        """使用 subscribe 模式监听。"""
        if not self._device:
            return

        try:
            await self._device.subscribe(self._on_push_data)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("推送监听错误: %s", e)

    async def _listen_iterator(self) -> None:
        """使用异步迭代器模式监听。"""
        if not self._device:
            return

        try:
            async for data in self._device.listen():
                self._on_push_data(data)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("推送迭代器错误: %s", e)

    async def _listen_raw(self) -> None:
        """原始数据监听（适用于简单推送设备）。

        混合模式下，当有拉模式请求时会暂停监听，避免消费掉请求的响应数据。
        """
        if not self._transport:
            return

        try:
            while self._transport.is_connected:
                # 如果拉模式请求正在进行，暂停监听
                if self._listener_paused:
                    await asyncio.sleep(0.01)
                    continue

                try:
                    data = await self._transport.receive()
                    if data and self._device is not None and hasattr(
                        self._device, "parse_push_data"
                    ):
                        parsed = await self._device.parse_push_data(data)
                        if parsed:
                            self._on_push_data(parsed)
                except TimeoutError:
                    continue
                except Exception as e:
                    logger.debug("接收数据错误: %s", e)
                    break
        except asyncio.CancelledError:
            pass

    def _on_push_data(self, data: dict[str, Any] | BaseTags) -> None:
        """处理推送数据。"""
        # 转换为字典并归一化（v5 可能携带嵌套 pydantic / datetime）
        tags_dict = data.model_dump() if isinstance(data, BaseTags) else data
        tags_dict = _normalize_sdk_value(tags_dict)

        # 更新缓存
        self._last_tags.update(tags_dict)

        # 触发回调
        if self._data_callback:
            try:
                self._data_callback(tags_dict)
            except Exception as e:
                logger.error("推送数据回调失败: %s", e)

    async def disconnect(self) -> None:
        """断开设备连接。"""
        # 停止监听器
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._listener_task
            self._listener_task = None

        # 清理连接
        await self._cleanup()
        logger.info("已断开 %s:%s", self._host, self._port)

    async def _cleanup(self) -> None:
        """清理连接资源。"""
        if self._transport:
            try:
                await self._transport.disconnect()
            except Exception as e:
                logger.error("断开传输层错误: %s", e)

        self._device = None
        self._transport = None
        self._last_tags.clear()

    async def is_connected(self) -> bool:
        """检查连接状态。"""
        return self._transport is not None and self._transport.is_connected

    async def read(self, point_address: str) -> Any:
        """读取数据点。

        拉模式：主动调用 device.get_xxx() 获取数据
        推模式：返回缓存的最新值
        混合模式：暂停推送监听，执行拉请求，恢复监听
        """
        if not await self.is_connected():
            logger.error("未连接 %s:%s", self._host, self._port)
            return None

        # 纯推模式：返回缓存值
        if self._push_mode and not self._pull_mode:
            return self._last_tags.get(point_address)

        # 拉模式：主动请求
        method_name = f"get_{point_address}"
        if method_name not in self._read_methods:
            logger.error("设备不支持读取 %s", point_address)
            return None

        async with self._request_lock:  # 序列化请求
            # 混合模式下，暂停推送监听器，避免消费掉响应数据
            if self._push_mode and self._pull_mode:
                self._listener_paused = True
                await asyncio.sleep(0.05)  # 等待监听器暂停

            try:
                method = getattr(self._device, method_name)
                result = await method()

                # 归一化 v5 结构化返回（嵌套 pydantic / datetime → JSON 安全）
                if isinstance(result, BaseTags):
                    # 旧版残留路径：BaseTags 已是空基类，转 dict 兜底
                    result = result.model_dump()
                result = _normalize_sdk_value(result)

                # 转换结果
                if isinstance(result, dict):
                    self._last_tags.update(result)
                    return result.get(point_address, result)
                self._last_tags[point_address] = result
                return result

            except Exception as e:
                logger.error("读取 %s 失败: %s", point_address, e)
                return None
            finally:
                # 恢复推送监听器
                if self._push_mode and self._pull_mode:
                    self._listener_paused = False

    async def write(self, point_address: str, value: Any) -> bool:
        """写入数据点。"""
        if not await self.is_connected():
            logger.error("未连接 %s:%s", self._host, self._port)
            return False

        method_name = f"set_{point_address}"
        if method_name not in self._write_methods:
            logger.error("设备不支持写入 %s", point_address)
            return False

        async with self._request_lock:  # 序列化请求
            # 混合模式下，暂停推送监听器
            if self._push_mode and self._pull_mode:
                self._listener_paused = True
                await asyncio.sleep(0.05)

            try:
                method = getattr(self._device, method_name)
                result = await method(value)

                # 检查操作结果（兼容 v5 可能返回结构化结果的情况）
                if isinstance(result, BaseTags):
                    tags_dict = result.model_dump()
                    return tags_dict.get("is_ok", True)
                if isinstance(result, dict):
                    return result.get("is_ok", True)

                return True

            except Exception as e:
                logger.error("写入 %s=%s 失败: %s", point_address, value, e)
                return False
            finally:
                # 恢复推送监听器
                if self._push_mode and self._pull_mode:
                    self._listener_paused = False

    def set_data_callback(self, callback: Callable[[dict[str, Any]], None]) -> None:
        """设置推送数据回调。"""
        self._data_callback = callback

    async def poll_all_points(self) -> dict[str, Any]:
        """轮询所有数据点。

        拉模式：调用所有 get_xxx 方法
        推模式：返回缓存值

        若 config.tasks 已配置，则只轮询选中的采集任务。
        """
        if not await self.is_connected():
            return {}

        # 纯推模式：返回缓存
        if self._push_mode and not self._pull_mode:
            return self._last_tags.copy()

        # 拉模式：轮询所有点（按 config.tasks 过滤）
        selected_tasks = self._config.get("tasks")
        results = {}
        for method_name in self._read_methods:
            point_name = method_name.replace("get_", "")
            if selected_tasks and point_name not in selected_tasks:
                continue
            try:
                value = await self.read(point_name)
                if value is not None:
                    results[point_name] = value
            except Exception as e:
                logger.error("轮询 %s 失败: %s", point_name, e)

        return results
