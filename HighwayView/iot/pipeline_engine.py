"""Data pipeline engine for IoT data forwarding.

Event-driven architecture: DeviceManager._handle_data calls
PipelineEngine.forward(device_id, tags) when new data arrives.
No polling loop — data is forwarded exactly once when received.

Action config: {"type":"forward_mqtt","broker":"...","port":1883,"topic":"..."}
"""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from loguru import logger
from sqlalchemy import select

from HighwayView.db.models.iot import Pipeline, PipelineLog


class PipelineEngine:
    """Engine for forwarding device data via configured pipelines."""

    def __init__(self, session_factory: Callable[[], Any]) -> None:
        self.session_factory = session_factory
        # Cache MQTT clients by broker:port to avoid reconnect every cycle
        self._mqtt_clients: dict[str, Any] = {}

    async def start(self) -> None:
        """Start the pipeline engine (no background task needed)."""
        logger.info("Pipeline engine started (event-driven)")

    async def stop(self) -> None:
        """Stop the pipeline engine and disconnect MQTT clients."""
        for client in self._mqtt_clients.values():
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:  # noqa: S110 - best-effort cleanup on shutdown
                pass
        self._mqtt_clients.clear()
        logger.info("Pipeline engine stopped")

    async def forward(self, device_id: str, tags: dict[str, Any]) -> None:
        """Forward new data to enabled pipelines.

        Called by DeviceManager._handle_data when a device reports new values.
        Loads enabled pipelines, filters by source_device_id, and forwards
        each tag via the configured action (currently only forward_mqtt).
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

                for point_name, value in tags.items():
                    if value is None:
                        continue
                    input_data = json.dumps(
                        {"point": point_name, "value": value},
                        default=str,
                    )
                    try:
                        if action_type == "forward_mqtt":
                            await self._forward_mqtt(
                                action, device_id, point_name, value
                            )
                        else:
                            logger.warning(f"Unknown action type: {action_type}")
                            continue

                        await self._log_pipeline(
                            session,
                            pipeline.id,
                            device_id,
                            input_data,
                            json.dumps({"action": action_type}),
                            "success",
                        )
                    except Exception as e:
                        logger.error(
                            f"Pipeline {pipeline.name} forward error "
                            f"({point_name}): {e}"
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

    async def _forward_mqtt(
        self,
        config: dict[str, Any],
        device_id: str,
        point_name: str,
        value: Any,
    ) -> None:
        """Forward a single data point to MQTT broker.

        Uses paho-mqtt with loop_start() for non-blocking network I/O.
        Waits for CONNACK before publishing to avoid MQTT_ERR_NO_CONN.
        Topic is used as-is (not a prefix).
        """
        import paho.mqtt.client as mqtt  # noqa: PLC0415

        broker = config.get("broker", "localhost")
        port = int(config.get("port", 1883))
        topic = config.get("topic") or config.get("topic_prefix", "highwayview")

        cache_key = f"{broker}:{port}"
        client = self._mqtt_clients.get(cache_key)

        if client is None:
            loop = asyncio.get_running_loop()
            connected = asyncio.Event()

            def _on_connect(*args: Any, **kwargs: Any) -> None:
                # Runs in paho background thread — signal asyncio safely
                loop.call_soon_threadsafe(connected.set)

            # paho-mqtt 2.x requires callback_api_version; 1.x does not have it
            try:
                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)  # type: ignore[attr-defined]
            except (AttributeError, TypeError):
                client = mqtt.Client()  # paho-mqtt 1.x fallback
            client.on_connect = _on_connect
            # connect() is blocking — run in thread executor
            await asyncio.to_thread(client.connect, broker, port)
            client.loop_start()  # Background thread for network I/O
            # Wait for CONNACK before publishing (up to 5s)
            try:
                await asyncio.wait_for(connected.wait(), timeout=5.0)
            except TimeoutError:
                client.loop_stop()
                client.disconnect()
                raise RuntimeError(f"MQTT connect timeout to {broker}:{port}") from None
            self._mqtt_clients[cache_key] = client
            logger.info(f"MQTT connected to {broker}:{port}")

        payload = json.dumps(
            {
                "device_id": device_id,
                "point_name": point_name,
                "value": value,
                "timestamp": datetime.now(UTC).isoformat(),
            },
            default=str,
        )
        result = client.publish(topic, payload, qos=0)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            # Remove stale client so next call reconnects
            self._mqtt_clients.pop(cache_key, None)
            raise RuntimeError(
                f"MQTT publish failed (rc={result.rc}) to {broker}:{port} topic={topic}"
            )
        # Wait briefly for QoS 0 message to be written to socket
        await asyncio.to_thread(result.wait_for_publish, 5.0)
        logger.debug(
            f"MQTT published to {topic}: device={device_id} point={point_name}"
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
