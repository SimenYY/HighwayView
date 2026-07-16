"""Alerting, notification and analytics models.

Adds the survival-level alerting layer (R1/R2/R3) and the minimal
behavior-analytics sink (R7) on top of the existing IoT platform.

Design note: the responsibility chain (R2) is modelled directly on
``AlertEvent`` (assigned_to / escalated_to / escalated_at / acked_at)
instead of a separate assignment table. This keeps escalation history
inline with the alert and avoids an extra join on the hot path. The audit
log promised in the PRD is intentionally deferred to Q4 (Non-goals).
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from HighwayView.db.base import Base


class AlertSeverity(enum.StrEnum):
    """Severity levels for an alert rule / event."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertRule(Base):
    """A threshold rule that drives proactive alerting (R1).

    target_type 'point' evaluates a data point's current value;
    target_type 'device' evaluates a device-level metric (offline /
    unreachable) derived to a 0/1 numeric so the same op/threshold
    comparison works uniformly.
    """

    __tablename__ = "alert_rule"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(200))
    target_type: Mapped[str] = mapped_column(
        String(20), default="point", comment="point | device"
    )
    target_id: Mapped[str] = mapped_column(String(36), comment="point_id or device_id")
    metric: Mapped[str] = mapped_column(
        String(50), default="value", comment="value | offline | unreachable"
    )
    op: Mapped[str] = mapped_column(String(10), default=">", comment="> >= < <= == !=")
    threshold: Mapped[float] = mapped_column(Float, default=0.0)
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity), default=AlertSeverity.MEDIUM
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    channels: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # Default on-call assignee for the responsibility chain (R2); empty = unassigned.
    default_assignee: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AlertEvent(Base):
    """A fired alert instance, carrying the responsibility-chain state (R2)."""

    __tablename__ = "alert_event"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    rule_id: Mapped[str] = mapped_column(ForeignKey("alert_rule.id"))
    device_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    point_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(
        String(20), default="active", comment="active | acked | resolved"
    )
    assigned_to: Mapped[str | None] = mapped_column(String(120), nullable=True)
    escalated_to: Mapped[str | None] = mapped_column(String(120), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class NotificationLog(Base):
    """Delivery record for each notification dispatched by an alert (R3)."""

    __tablename__ = "notification_log"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    alert_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    channel: Mapped[str] = mapped_column(String(20), comment="in_app | webhook")
    target: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(
        String(20), default="pending", comment="pending | sent | failed"
    )
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AnalyticsEvent(Base):
    """Minimal behavior-analytics sink (R7). No user PII by design."""

    __tablename__ = "analytics_event"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    event: Mapped[str] = mapped_column(String(80))
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    session_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
