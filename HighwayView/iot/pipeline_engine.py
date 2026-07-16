"""Data pipeline engine for IoT data forwarding.

Event-driven architecture: DeviceManager._handle_data calls
PipelineEngine.forward(device_id, tags) when new data arrives.
No polling loop — data is forwarded exactly once when received.

Transport types (config.type):
  mqtt:     MQTT 发布/订阅, 长连接缓存
  kafka:    Kafka 生产者, 长连接缓存
  webhook:  HTTP POST 回调, 无状态

MQTT 模板 (config.template):
  default:   通用 payload {device_id, point_name, value, timestamp}
  supaiot:   物联智控平台格式, topic=/edge/{series}/{sn}/{version}/data,
             payload={series,sn,version,time,timestamp,data:{mapped:value}}
             支持点位映射 config.point_mapping={local_name: supaiot_name}
"""

import contextlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from loguru import logger
from sqlalchemy import select

from HighwayView.db.models.iot import DataPoint, Device, Pipeline, PipelineLog


class PipelineEngine:
    """Engine for forwarding device data via configured pipelines."""

    def __init__(self, session_factory: Callable[[], Any]) -> None:
        self.session_factory = session_factory
        # Cache long-lived clients by connection identity
        self._mqtt_clients: dict[str, Any] = {}
        self._kafka_producers: dict[str, Any] = {}

    async def start(self) -> None:
        """Start the pipeline engine (no background task needed)."""
        logger.info("Pipeline engine started (event-driven)")

    async def stop(self) -> None:
        """Stop the pipeline engine and close all cached clients."""
        for client in self._mqtt_clients.values():
            with contextlib.suppress(Exception):
                await client.__aexit__(None, None, None)
        self._mqtt_clients.clear()
        for producer in self._kafka_producers.values():
            with contextlib.suppress(Exception):
                await producer.stop()
        self._kafka_producers.clear()
        logger.info("Pipeline engine stopped")

    async def forward(self, device_id: str, tags: dict[str, Any]) -> None:
        """Forward new data to enabled pipelines (device-level batching).

        第一性原理：MQTT/Kafka 主题是设备级的，一次发布 = 一次设备数据
        快照。每个 pipeline 对每条 forward(device_id, tags) 只发布一次，
        把映射后的所有点位合并到一个 payload，而非逐点发布。

        Point mapping is applied per pipeline:
        - Explicit ``point_mapping`` (if present) acts as a whitelist: only
          listed points are forwarded, renamed by the mapping.
        - ``use_point_aliases`` (if enabled, no explicit mapping): rename
          points that have a canonical alias on the 数据点位 page; points
          without an alias are forwarded under their original name.
        - Both may combine: explicit mapping wins on name conflicts.

        For supaiot template, series/sn are fetched from device config at
        runtime (not stored in pipeline action).
        """
        if not tags:
            return

        async with self.session_factory() as session:
            result = await session.execute(
                select(Pipeline).where(Pipeline.enabled == True)  # noqa: E712
            )
            pipelines = result.scalars().all()

            for pipeline in pipelines:
                # Filter by source device (None = all devices)
                if pipeline.source_device_id and pipeline.source_device_id != device_id:
                    continue

                action = pipeline.action or {}
                action_type = action.get("type")

                # supaiot template: fetch series/sn from device config
                device_config: dict[str, Any] = {}
                if (
                    action_type == "mqtt"
                    and action.get("template") == "supaiot"
                ):
                    device = await session.get(Device, device_id)
                    if device:
                        device_config = device.config or {}

                # Unified point mapping (applies to all transport types)
                explicit_map = action.get("point_mapping") or {}

                # 数据点位映射驱动流转：启用 use_point_aliases 时，自动从数据点位
                # 定义中按「真实来源设备」构建别名映射（{点位名: canonical 别名}），
                # 一份映射全局复用，无需在每个流转里重复填写。
                # 显式 point_mapping 优先于别名映射（rename 合并时后者覆盖前者）。
                alias_map: dict[str, str] = {}
                if action.get("use_point_aliases"):
                    alias_map = await self._build_alias_mapping(
                        session, device_id
                    )
                    if alias_map:
                        logger.debug(
                            f"Pipeline {pipeline.name} 启用点位别名映射: {alias_map}"
                        )

                # rename: 别名映射 + 显式映射，显式优先
                rename = {**alias_map, **explicit_map}
                has_explicit = bool(explicit_map)

                # 第一性原理：收集映射后的所有点位，一次发布（设备级快照）
                mapped_points: dict[str, Any] = {}
                for point_name, value in tags.items():
                    if value is None:
                        continue
                    if has_explicit:
                        # 显式映射 = 白名单：仅转发列出的点位，并按映射改名
                        if point_name not in explicit_map:
                            continue
                        mapped_name = rename.get(point_name, point_name)
                    elif alias_map:
                        # 仅启用别名：有别名的改名，无别名的原样透传
                        mapped_name = alias_map.get(point_name, point_name)
                    else:
                        mapped_name = point_name
                    mapped_points[mapped_name] = value

                if not mapped_points:
                    continue

                input_data = json.dumps(
                    {"device_id": device_id, "points": mapped_points},
                    default=str,
                )
                try:
                    if action_type == "mqtt":
                        await self._forward_mqtt(
                            action, device_id, mapped_points, device_config,
                        )
                    elif action_type == "kafka":
                        await self._forward_kafka(
                            action, device_id, mapped_points
                        )
                    elif action_type == "webhook":
                        await self._forward_webhook(
                            action, device_id, mapped_points
                        )
                    else:
                        logger.warning(f"Unknown action type: {action_type}")
                        continue

                    await self._log_pipeline(
                        session,
                        pipeline.id,
                        device_id,
                        input_data,
                        json.dumps(
                            {"action": action_type, "points": len(mapped_points)}
                        ),
                        "success",
                    )
                except Exception as e:
                    logger.error(
                        f"Pipeline {pipeline.name} forward error "
                        f"({len(mapped_points)} points): {e}"
                    )
                    await self._log_pipeline(
                        session,
                        pipeline.id,
                        device_id,
                        input_data,
                        None,
                        "failed",
                        str(e),
                    )

    async def _build_alias_mapping(
        self, session: Any, device_id: str
    ) -> dict[str, str]:
        """Build {point_name: canonical_alias} from data-point mappings.

        Used when a pipeline opts into ``use_point_aliases``. Only points that
        have a canonical ``alias`` defined on the 数据点位 page are included,
        so operators map once and every flow reuses it.
        """
        if not device_id:
            return {}
        result = await session.execute(
            select(DataPoint).where(DataPoint.device_id == device_id)
        )
        alias_map: dict[str, str] = {}
        for dp in result.scalars().all():
            mapping = dp.mapping or {}
            alias = mapping.get("alias")
            if alias:
                alias_map[dp.name] = alias
        return alias_map

    async def _get_mqtt_client(self, config: dict[str, Any]) -> tuple[Any, str]:
        """Get or create a cached aiomqtt client. Returns (client, cache_key)."""
        import aiomqtt  # noqa: PLC0415

        broker = config.get("broker", "localhost")
        port = int(config.get("port", 1883))
        client_id = config.get("client_id") or None
        username = config.get("username") or None
        password = config.get("password") or None

        cache_key = f"{broker}:{port}:{username or ''}"
        client = self._mqtt_clients.get(cache_key)

        if client is None:
            client = aiomqtt.Client(
                hostname=broker,
                port=port,
                identifier=client_id,
                username=username,
                password=password,
            )
            # ponytail: __aenter__ connects + awaits CONNACK; cached for reuse
            await client.__aenter__()
            self._mqtt_clients[cache_key] = client
            logger.info(f"MQTT connected to {broker}:{port}")

        return client, cache_key

    async def _forward_mqtt(
        self,
        config: dict[str, Any],
        device_id: str,
        points: dict[str, Any],
        device_config: dict[str, Any] | None = None,
    ) -> None:
        """Forward device data snapshot to MQTT broker (one publish per device).

        第一性原理：MQTT 主题是设备级的，一次 publish = 一次设备数据快照。
        所有映射后的点位合并到 payload.data 中一次发布，保证同一时刻数据
        一致性，减少网络往返。

        Template 'supaiot': 物联智控平台格式, series/sn fetched from device_config.
        Template 'default' (or unset): 通用 payload.
        point names are already mapped by caller.
        """
        import aiomqtt  # noqa: PLC0415

        client, cache_key = await self._get_mqtt_client(config)
        template = config.get("template", "default")

        if template == "supaiot":
            # 物联智控格式: series/sn 从设备实例 config 自动获取
            device_config = device_config or {}
            series = device_config.get("series", "")
            sn = device_config.get("sn", "")
            version = config.get("version", "1.0")

            if not series or not sn:
                raise RuntimeError(
                    "物联智控模板需要设备配置 series 和 sn"
                    "（请在设备管理中设置）"
                )

            topic = f"/edge/{series}/{sn}/{version}/data"
            now = datetime.now()
            payload = json.dumps(
                {
                    "series": series,
                    "sn": sn,
                    "version": version,
                    "time": now.strftime("%Y-%m-%d %H:%M:%S"),
                    "timestamp": int(now.timestamp() * 1000),
                    "data": points,
                },
                default=str,
            )
        else:
            # 通用格式：一次发布设备所有点位
            topic = config.get("topic") or config.get("topic_prefix", "highwayview")
            payload = json.dumps(
                {
                    "device_id": device_id,
                    "data": points,
                    "timestamp": datetime.now(UTC).isoformat(),
                },
                default=str,
            )

        try:
            await client.publish(topic, payload=payload)
        except aiomqtt.MqttError as e:
            self._mqtt_clients.pop(cache_key, None)
            with contextlib.suppress(Exception):
                await client.__aexit__(None, None, None)
            raise RuntimeError(
                f"MQTT publish failed to topic={topic}"
            ) from e
        logger.debug(
            f"MQTT published to {topic}: {len(points)} points"
        )

    async def _forward_kafka(
        self,
        config: dict[str, Any],
        device_id: str,
        points: dict[str, Any],
    ) -> None:
        """Forward device data snapshot to Kafka topic (one send per device)."""
        from aiokafka import AIOKafkaProducer  # noqa: PLC0415

        bootstrap = config.get("bootstrap_servers", "localhost:9092")
        topic = config.get("topic", "highwayview")
        client_id = config.get("client_id") or "highwayview-pipeline"

        cache_key = f"{bootstrap}:{client_id}"
        producer = self._kafka_producers.get(cache_key)

        if producer is None:
            producer = AIOKafkaProducer(
                bootstrap_servers=bootstrap,
                client_id=client_id,
                value_serializer=lambda v: json.dumps(v, default=str).encode(),
            )
            await producer.start()
            self._kafka_producers[cache_key] = producer
            logger.info(f"Kafka producer started: {bootstrap}")

        payload = {
            "device_id": device_id,
            "data": points,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        try:
            await producer.send_and_wait(topic, payload)
        except Exception as e:
            self._kafka_producers.pop(cache_key, None)
            with contextlib.suppress(Exception):
                await producer.stop()
            raise RuntimeError(
                f"Kafka send failed to {bootstrap} topic={topic}"
            ) from e
        logger.debug(
            f"Kafka sent to {topic}: {len(points)} points"
        )

    async def _forward_webhook(
        self,
        config: dict[str, Any],
        device_id: str,
        points: dict[str, Any],
    ) -> None:
        """Forward device data snapshot via HTTP POST webhook (one request)."""
        import httpx  # noqa: PLC0415

        url = config.get("url", "")
        if not url:
            raise RuntimeError("Webhook URL not configured")

        method = config.get("method", "POST").upper()
        headers = config.get("headers") or {"Content-Type": "application/json"}
        timeout = float(config.get("timeout", 10))

        payload = {
            "device_id": device_id,
            "data": points,
            "timestamp": datetime.now(UTC).isoformat(),
        }

        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.request(
                method,
                url,
                json=payload,
                headers=headers,
            )
            if resp.status_code >= 400:
                raise RuntimeError(
                    f"Webhook {method} {url} returned {resp.status_code}: "
                    f"{resp.text[:200]}"
                )
        logger.debug(
            f"Webhook {method} {url}: {len(points)} points ({resp.status_code})"
        )

    async def _log_pipeline(
        self,
        session: Any,
        pipeline_id: str,
        device_id: str,
        input_data: str,
        output_data: str | None,
        status: str,
        error_msg: str | None = None,
    ) -> None:
        """Log pipeline execution."""
        log = PipelineLog(
            pipeline_id=pipeline_id,
            device_id=device_id,
            input_data=input_data,
            output_data=output_data,
            status=status,
            error_msg=error_msg,
        )
        session.add(log)
        await session.commit()
