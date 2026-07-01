"""Data pipeline engine for IoT data forwarding.

Simplified per first-principles review:
- Removed eval-based filter/transform (overkill for simple IoT forwarding)
- Removed Kafka/webhook actions (YAGNI - only MQTT forwarding needed)
- Pipeline action config: {"type":"forward_mqtt","broker":"...","port":1883,"topic_prefix":"..."}
"""

import asyncio
import json
from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from HighwayView.db.models.iot import DataPoint, Pipeline, PipelineLog


class PipelineEngine:
    """Engine for forwarding device data via configured pipelines."""

    def __init__(self, session_factory):
        self.session_factory = session_factory
        self.running = False
        self.task = None
        # Cache MQTT clients by broker config to avoid reconnect every cycle
        self._mqtt_clients: dict[str, Any] = {}

    async def start(self):
        """Start the pipeline engine."""
        self.running = True
        self.task = asyncio.create_task(self._process_loop())
        logger.info("Pipeline engine started")

    async def stop(self):
        """Stop the pipeline engine."""
        self.running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        # Disconnect cached MQTT clients
        for client in self._mqtt_clients.values():
            try:
                client.disconnect()
            except Exception:
                pass
        self._mqtt_clients.clear()
        logger.info("Pipeline engine stopped")

    async def _process_loop(self):
        """Main processing loop - polls data points and forwards via pipelines."""
        while self.running:
            try:
                await self._process_pipelines()
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in pipeline loop: {e}")
                await asyncio.sleep(1)

    async def _process_pipelines(self):
        """Process all enabled pipelines."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Pipeline).where(Pipeline.enabled == True)
            )
            pipelines = result.scalars().all()

            for pipeline in pipelines:
                try:
                    await self._process_pipeline(session, pipeline)
                except Exception as e:
                    logger.error(f"Error processing pipeline {pipeline.name}: {e}")

    async def _process_pipeline(self, session: AsyncSession, pipeline: Pipeline):
        """Process a single pipeline - forward data points to configured action."""
        # Get data points to process
        if pipeline.source_device_id:
            result = await session.execute(
                select(DataPoint).where(DataPoint.device_id == pipeline.source_device_id)
            )
        else:
            result = await session.execute(select(DataPoint))

        points = result.scalars().all()

        for point in points:
            if point.value is None:
                continue
            try:
                await self._execute_action(session, pipeline, point)
            except Exception as e:
                logger.error(
                    f"Error forwarding point {point.name} in pipeline {pipeline.name}: {e}"
                )

    async def _execute_action(
        self, session: AsyncSession, pipeline: Pipeline, point: DataPoint
    ):
        """Execute pipeline forwarding action."""
        action = pipeline.action or {}
        action_type = action.get("type")

        input_data = json.dumps({
            "point": point.name,
            "value": point.value,
            "device_id": point.device_id,
        })

        try:
            if action_type == "forward_mqtt":
                await self._forward_mqtt(action, point)
            else:
                logger.warning(f"Unknown action type: {action_type}")
                return

            output_data = json.dumps({"value": point.value, "action": action_type})
            await self._log_pipeline(
                session, pipeline.id, point.device_id, input_data, output_data, "success"
            )

        except Exception as e:
            await self._log_pipeline(
                session, pipeline.id, point.device_id, input_data, None, "failed", str(e)
            )
            raise

    async def _forward_mqtt(self, config: dict, point: DataPoint):
        """Forward data to MQTT broker.

        Config: {"broker": "localhost", "port": 1883, "topic_prefix": "highwayview"}
        Topic: {topic_prefix}/{device_id}/{point_name}
        """
        import paho.mqtt.client as mqtt

        broker = config.get("broker", "localhost")
        port = config.get("port", 1883)
        topic_prefix = config.get("topic_prefix", "highwayview")
        topic = f"{topic_prefix}/{point.device_id}/{point.name}"

        # Cache key by broker:port to reuse connection
        cache_key = f"{broker}:{port}"
        client = self._mqtt_clients.get(cache_key)

        if client is None:
            client = mqtt.Client()
            client.connect(broker, port)
            self._mqtt_clients[cache_key] = client

        payload = json.dumps({
            "value": point.value,
            "raw_value": point.raw_value,
            "timestamp": datetime.utcnow().isoformat(),
        })
        client.publish(topic, payload)

    async def _log_pipeline(
        self,
        session: AsyncSession,
        pipeline_id: str,
        device_id: str,
        input_data: str,
        output_data: str | None,
        status: str,
        error_msg: str | None = None,
    ):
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
