"""Rule engine for IoT condition-based triggers."""
import asyncio
import json
from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from HighwayView.db.models.iot import (
    DataPoint,
    PipelineLog,
    Rule,
)


class RuleEngine:
    """Engine for evaluating and executing rules."""

    def __init__(self, session_factory):
        self.session_factory = session_factory
        self.running = False
        self.task = None

    async def start(self):
        """Start the rule engine."""
        self.running = True
        self.task = asyncio.create_task(self._evaluate_loop())
        logger.info("Rule engine started")

    async def stop(self):
        """Stop the rule engine."""
        self.running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        logger.info("Rule engine stopped")

    async def _evaluate_loop(self):
        """Main evaluation loop."""
        while self.running:
            try:
                await self._evaluate_rules()
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in rule engine loop: {e}")
                await asyncio.sleep(1)

    async def _evaluate_rules(self):
        """Evaluate all enabled rules."""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Rule).where(Rule.enabled == True)
            )
            rules = result.scalars().all()

            for rule in rules:
                try:
                    await self._evaluate_rule(session, rule)
                except Exception as e:
                    logger.error(f"Error evaluating rule {rule.name}: {e}")

    async def _evaluate_rule(self, session: AsyncSession, rule: Rule):
        """Evaluate a single rule."""
        # Get data points to evaluate
        if rule.source_device_id:
            result = await session.execute(
                select(DataPoint).where(DataPoint.device_id == rule.source_device_id)
            )
        else:
            result = await session.execute(select(DataPoint))

        points = result.scalars().all()

        for point in points:
            try:
                if self._evaluate_condition(rule.condition, point):
                    await self._execute_action(session, rule, point)
            except Exception as e:
                logger.error(f"Error evaluating point {point.name} for rule {rule.name}: {e}")

    def _evaluate_condition(self, condition: str, point: DataPoint) -> bool:
        """Evaluate rule condition."""
        try:
            context = {
                "value": point.value,
                "point_name": point.name,
                "device_id": point.device_id,
                "unit": point.unit,
            }
            return bool(eval(condition, {"__builtins__": {}}, context))
        except Exception:
            return False

    async def _execute_action(self, session: AsyncSession, rule: Rule, point: DataPoint):
        """Execute rule action when condition is met."""
        action = rule.action
        action_type = action.get("type")
        config = action.get("config", {})

        input_data = json.dumps({
            "point": point.name,
            "value": point.value,
            "device_id": point.device_id,
            "condition": rule.condition,
        })

        try:
            if action_type == "webhook":
                await self._execute_webhook(config, point, rule)
            elif action_type == "forward_mqtt":
                await self._execute_mqtt(config, point, rule)
            elif action_type == "log":
                logger.warning(f"Rule triggered: {rule.name} - Point {point.name} = {point.value}")

            output_data = json.dumps({"action": action_type, "triggered": True})
            await self._log_rule(session, rule.id, point.device_id, input_data, output_data, "success")

        except Exception as e:
            await self._log_rule(session, rule.id, point.device_id, input_data, None, "failed", str(e))
            raise

    async def _execute_webhook(self, config: dict, point: DataPoint, rule: Rule):
        """Execute webhook action."""
        import httpx

        url = config.get("url")
        if not url:
            return

        payload = {
            "rule": rule.name,
            "point": point.name,
            "value": point.value,
            "device_id": point.device_id,
            "timestamp": datetime.utcnow().isoformat(),
        }

        async with httpx.AsyncClient() as client:
            await client.post(url, json=payload, timeout=5.0)

    async def _execute_mqtt(self, config: dict, point: DataPoint, rule: Rule):
        """Execute MQTT action."""
        import paho.mqtt.client as mqtt

        host = config.get("host", "localhost")
        port = config.get("port", 1883)
        topic = config.get("topic", f"iot/rules/{rule.name}")

        client = mqtt.Client()
        client.connect(host, port)
        payload = json.dumps({
            "rule": rule.name,
            "point": point.name,
            "value": point.value,
            "device_id": point.device_id,
            "timestamp": datetime.utcnow().isoformat(),
        })
        client.publish(topic, payload)
        client.disconnect()

    async def _log_rule(
        self,
        session: AsyncSession,
        rule_id: str,
        device_id: str,
        input_data: str,
        output_data: str | None,
        status: str,
        error_msg: str | None = None,
    ):
        """Log rule execution."""
        log = PipelineLog(
            rule_id=rule_id,
            device_id=device_id,
            input_data=input_data,
            output_data=output_data,
            status=status,
            error_msg=error_msg,
        )
        session.add(log)
        await session.commit()
