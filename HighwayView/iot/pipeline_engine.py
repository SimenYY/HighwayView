"""Data pipeline engine for IoT data flow."""
import asyncio
import json
from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from HighwayView.db.models.iot import (
    DataPoint,
    Device,
    Pipeline,
    PipelineLog,
)


class PipelineEngine:
    """Engine for processing data through pipelines."""

    def __init__(self, session_factory):
        self.session_factory = session_factory
        self.running = False
        self.task = None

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
        logger.info("Pipeline engine stopped")

    async def _process_loop(self):
        """Main processing loop."""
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
        """Process a single pipeline."""
        # Get data points to process
        if pipeline.source_device_id:
            result = await session.execute(
                select(DataPoint).where(DataPoint.device_id == pipeline.source_device_id)
            )
        else:
            result = await session.execute(select(DataPoint))

        points = result.scalars().all()

        for point in points:
            try:
                # Apply filter
                if pipeline.filter_expr:
                    if not self._evaluate_filter(pipeline.filter_expr, point):
                        continue

                # Apply transform
                transformed_value = point.value
                if pipeline.transform_expr:
                    transformed_value = self._evaluate_transform(
                        pipeline.transform_expr, point
                    )

                # Execute action
                await self._execute_action(session, pipeline, point, transformed_value)

            except Exception as e:
                logger.error(f"Error processing point {point.name} in pipeline {pipeline.name}: {e}")

    def _evaluate_filter(self, filter_expr: str, point: DataPoint) -> bool:
        """Evaluate filter expression."""
        try:
            context = {
                "value": point.value,
                "point_name": point.name,
                "device_id": point.device_id,
                "unit": point.unit,
            }
            return bool(eval(filter_expr, {"__builtins__": {}}, context))
        except Exception:
            return False

    def _evaluate_transform(self, transform_expr: str, point: DataPoint) -> Any:
        """Evaluate transform expression."""
        try:
            context = {
                "value": point.value,
                "point_name": point.name,
                "device_id": point.device_id,
                "unit": point.unit,
            }
            return eval(transform_expr, {"__builtins__": {}}, context)
        except Exception:
            return point.value

    async def _execute_action(
        self, session: AsyncSession, pipeline: Pipeline, point: DataPoint, value: Any
    ):
        """Execute pipeline action."""
        action = pipeline.action
        action_type = action.get("type")
        config = action.get("config", {})

        input_data = json.dumps({
            "point": point.name,
            "value": point.value,
            "device_id": point.device_id,
        })

        try:
            if action_type == "forward_mqtt":
                await self._forward_mqtt(config, point, value)
            elif action_type == "forward_kafka":
                await self._forward_kafka(config, point, value)
            elif action_type == "webhook":
                await self._forward_webhook(config, point, value)
            elif action_type == "store_db":
                pass  # Already stored in database

            output_data = json.dumps({"value": value, "action": action_type})
            await self._log_pipeline(session, pipeline.id, point.device_id, input_data, output_data, "success")

        except Exception as e:
            await self._log_pipeline(session, pipeline.id, point.device_id, input_data, None, "failed", str(e))
            raise

    async def _forward_mqtt(self, config: dict, point: DataPoint, value: Any):
        """Forward data to MQTT broker."""
        import paho.mqtt.client as mqtt

        host = config.get("host", "localhost")
        port = config.get("port", 1883)
        topic = config.get("topic", f"iot/{point.device_id}/{point.name}")

        client = mqtt.Client()
        client.connect(host, port)
        payload = json.dumps({"value": value, "timestamp": datetime.utcnow().isoformat()})
        client.publish(topic, payload)
        client.disconnect()

    async def _forward_kafka(self, config: dict, point: DataPoint, value: Any):
        """Forward data to Kafka."""
        # Placeholder for Kafka forwarding
        logger.info(f"Would forward to Kafka: {value}")

    async def _forward_webhook(self, config: dict, point: DataPoint, value: Any):
        """Forward data to webhook."""
        import httpx

        url = config.get("url")
        if not url:
            return

        payload = {
            "point": point.name,
            "value": value,
            "device_id": point.device_id,
            "timestamp": datetime.utcnow().isoformat(),
        }

        async with httpx.AsyncClient() as client:
            await client.post(url, json=payload, timeout=5.0)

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
