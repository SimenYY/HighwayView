"""Alert evaluation engine (R1/R2/R3).

Runs a single background task that periodically evaluates all enabled
``AlertRule``s against the latest device / data-point state stored in the
DB (values are persisted by the device tasks, so we read them directly
rather than opening a new connection to the driver).

When a rule fires it:
  * creates an ``AlertEvent`` (deduplicated per rule while active),
  * dispatches notifications per the rule's ``channels`` (in_app -> logged,
    webhook -> POSTed) recording each in ``NotificationLog``,
  * auto-assigns to the rule's ``default_assignee`` when present.

A separate escalation pass promotes un-acknowledged, un-escalated active
alerts past the timeout to the responsibility-chain next level (R2).
"""

from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime, timedelta
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from HighwayView.db.models.alerts import (
    AlertEvent,
    AlertRule,
    NotificationLog,
)
from HighwayView.db.models.iot import DataPoint, Device

# Evaluation cadence and responsibility-chain escalation timeout.
EVAL_INTERVAL = 30  # seconds
ESCALATION_TIMEOUT = timedelta(minutes=30)


def _compare(value: float | None, op: str, threshold: float) -> bool:
    if value is None:
        return False
    return {
        ">": value > threshold,
        ">=": value >= threshold,
        "<": value < threshold,
        "<=": value <= threshold,
        "==": abs(value - threshold) < 1e-9,
        "!=": abs(value - threshold) >= 1e-9,
    }.get(op, False)


class AlertEngine:
    """Periodic threshold evaluator + notification dispatcher."""

    def __init__(self, session_factory: async_sessionmaker[Any]) -> None:
        self._session_factory = session_factory
        self._task: asyncio.Task[None] | None = None
        self._running = False

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())
        logger.info("AlertEngine started")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        logger.info("AlertEngine stopped")

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._evaluate_all()
                await self._escalate_all()
            except asyncio.CancelledError:
                break
            except Exception as e:  # keep the loop alive
                logger.error("AlertEngine iteration failed: {}", e)
            try:
                await asyncio.sleep(EVAL_INTERVAL)
            except asyncio.CancelledError:
                break

    async def _evaluate_all(self) -> None:
        async with self._session_factory() as session:
            rules = (
                (await session.execute(select(AlertRule).where(AlertRule.enabled)))
                .scalars()
                .all()
            )
            for rule in rules:
                try:
                    await self._evaluate_rule(session, rule)
                except Exception as e:
                    logger.warning("Alert rule {} eval error: {}", rule.id, e)
            # session_factory 上下文不会自动提交，必须显式提交以落库
            await session.commit()

    async def _evaluate_rule(self, session: AsyncSession, rule: AlertRule) -> None:
        triggered, value, device_id, point_id, message = await self._read_state(
            session, rule
        )

        active = (
            (
                await session.execute(
                    select(AlertEvent)
                    .where(AlertEvent.rule_id == rule.id, AlertEvent.status == "active")
                    .order_by(AlertEvent.created_at.desc())
                    .limit(1)
                )
            )
            .scalars()
            .first()
        )

        if triggered:
            if active is None:
                alert = AlertEvent(
                    rule_id=rule.id,
                    device_id=device_id,
                    point_id=point_id,
                    value=value,
                    message=message,
                    status="active",
                    assigned_to=rule.default_assignee,
                )
                session.add(alert)
                await session.flush()
                await self._dispatch(session, alert, rule)
                logger.info("Alert fired for rule {} (value={})", rule.id, value)
            else:
                active.value = value
                active.message = message
        elif active is not None:
            active.status = "resolved"
            logger.info("Alert resolved for rule {}", rule.id)

    async def _read_state(
        self, session: AsyncSession, rule: AlertRule
    ) -> tuple[bool, float | None, str | None, str | None, str]:
        """Resolve current value + context for a rule.

        Returns (triggered, value, device_id, point_id, message).
        """
        if rule.target_type == "device":
            device = await session.get(Device, rule.target_id)
            if not device:
                return False, None, None, None, ""
            if rule.metric == "unreachable":
                current: float | None = 0.0 if device.reachable else 1.0
                msg = f"设备 {device.name} 通信不可达"
            else:  # offline (default)
                current = 0.0 if device.status.value == "online" else 1.0
                msg = f"设备 {device.name} 离线"
            triggered = _compare(current, rule.op, rule.threshold)
            return triggered, current, device.id, None, msg

        # point value (default)
        point = await session.get(DataPoint, rule.target_id)
        if not point:
            return False, None, None, None, ""
        current = point.value
        device_id = point.device_id
        msg = f"点位 {point.name} 当前值 {current} {rule.op} 阈值 {rule.threshold}"
        triggered = _compare(current, rule.op, rule.threshold)
        return triggered, current, device_id, point.id, msg

    async def _escalate_all(self) -> None:
        async with self._session_factory() as session:
            now = datetime.utcnow()
            due = (
                (
                    await session.execute(
                        select(AlertEvent).where(
                            AlertEvent.status == "active",
                            AlertEvent.acked_at.is_(None),
                            AlertEvent.escalated_at.is_(None),
                            AlertEvent.created_at < now - ESCALATION_TIMEOUT,
                        )
                    )
                )
                .scalars()
                .all()
            )
            for alert in due:
                rule = await session.get(AlertRule, alert.rule_id)
                target = (rule.default_assignee if rule else None) or "值班主管"
                if not alert.assigned_to:
                    alert.assigned_to = target
                    note = f"告警自动指派给 {target}"
                else:
                    alert.escalated_to = target
                    note = f"告警升级：{alert.assigned_to} → {target}（超时未确认）"
                alert.escalated_at = now
                await self._notify_in_app(session, alert, note)
                logger.info("Alert {} escalated: {}", alert.id, note)
            # 显式提交（session_factory 上下文不会自动提交）
            await session.commit()

    # —— notification dispatch ————————————————————————————————————————————

    async def _dispatch(
        self, session: AsyncSession, alert: AlertEvent, rule: AlertRule
    ) -> None:
        for ch in rule.channels or []:
            chan_type = ch.get("type")
            if chan_type == "webhook":
                await self._send_webhook(session, alert, rule, ch)
            else:
                await self._notify_in_app(session, alert, rule=rule)

    async def _notify_in_app(
        self,
        session: AsyncSession,
        alert: AlertEvent,
        note: str | None = None,
        rule: AlertRule | None = None,
    ) -> None:
        target = alert.assigned_to or (rule.default_assignee if rule else "") or ""
        session.add(
            NotificationLog(
                alert_id=alert.id,
                channel="in_app",
                target=target,
                status="sent",
                payload_json={"note": note or alert.message},
            )
        )

    async def _send_webhook(
        self,
        session: AsyncSession,
        alert: AlertEvent,
        rule: AlertRule,
        ch: dict[str, Any],
    ) -> None:

        url = ch.get("url", "")
        payload = {
            "alert_id": alert.id,
            "rule": rule.name,
            "device_id": alert.device_id,
            "point_id": alert.point_id,
            "value": alert.value,
            "message": alert.message,
            "severity": rule.severity.value if rule else "medium",
        }
        log = NotificationLog(
            alert_id=alert.id,
            channel="webhook",
            target=url,
            status="pending",
            payload_json=payload,
        )
        session.add(log)
        await session.flush()
        try:
            import httpx

            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(url, json=payload)
                log.status = "sent" if resp.status_code < 400 else "failed"
                if log.status == "failed":
                    log.error = f"HTTP {resp.status_code}"
        except Exception as e:
            log.status = "failed"
            log.error = str(e)[:500]
            logger.warning("Webhook notify failed for alert {}: {}", alert.id, e)
