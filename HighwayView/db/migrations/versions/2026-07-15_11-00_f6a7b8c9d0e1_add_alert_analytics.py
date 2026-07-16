"""Add alerting, notification and analytics tables.

Implements the Q3 survival-level alerting layer (AlertRule / AlertEvent /
NotificationLog) and the minimal behavior-analytics sink (AnalyticsEvent).
See deliverables/product-strategy/prd-q3-engineering-plan-2026-07-15.md.

Revision ID: f6a7b8c9d0e1
Revises: a1b2c3d4e5f6
Create Date: 2026-07-15 11:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "f6a7b8c9d0e1"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_rule",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("target_type", sa.String(length=20), nullable=False, server_default="point"),
        sa.Column("target_id", sa.String(length=36), nullable=False),
        sa.Column("metric", sa.String(length=50), nullable=False, server_default="value"),
        sa.Column("op", sa.String(length=10), nullable=False, server_default=">"),
        sa.Column("threshold", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column(
            "severity",
            sa.Enum("low", "medium", "high", "critical", name="alertseverity"),
            nullable=False,
            server_default="medium",
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("channels", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("default_assignee", sa.String(length=120), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_table(
        "alert_event",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("rule_id", sa.String(length=36), sa.ForeignKey("alert_rule.id"), nullable=False),
        sa.Column("device_id", sa.String(length=36), nullable=True),
        sa.Column("point_id", sa.String(length=36), nullable=True),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("assigned_to", sa.String(length=120), nullable=True),
        sa.Column("escalated_to", sa.String(length=120), nullable=True),
        sa.Column("escalated_at", sa.DateTime(), nullable=True),
        sa.Column("acked_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_table(
        "notification_log",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("alert_id", sa.String(length=36), nullable=True),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("target", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_table(
        "analytics_event",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("event", sa.String(length=80), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("session_id", sa.String(length=80), nullable=True),
        sa.Column("user_id", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("analytics_event")
    op.drop_table("notification_log")
    op.drop_table("alert_event")
    op.drop_table("alert_rule")
    sa.Enum(name="alertseverity").drop(op.get_bind(), checkfirst=True)
