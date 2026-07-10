"""rename vms to cms

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-07-08 18:00:00

NOTE: SQLAlchemy Enum(PythonEnum) stores the enum NAME (uppercase) in the DB,
not the value (lowercase). All UPDATE statements and sa.Enum() declarations
must use uppercase names (VMS_DIANMING, CMS_DIANMING, etc.).
"""

import sqlalchemy as sa
from alembic import op

revision = "d4e5f6a7b8c9"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Rename protocol_type enum values from VMS_* to CMS_*.

    SQLite CHECK constraint requires a 3-step dance:
    1. Widen CHECK to allow both VMS_* and CMS_* (so data copy doesn't fail)
    2. UPDATE data VMS_* -> CMS_* (also fix sanxi typo -> sansi)
    3. Tighten CHECK to only allow CMS_*
    """
    # Step 1: widen CHECK to allow both old and new values
    with op.batch_alter_table("device", schema=None) as batch_op:
        batch_op.alter_column(
            "protocol_type",
            existing_type=sa.Enum(
                "MQTT", "MODBUS_TCP", "TCP", "UDP", "HTTP", "WEBSOCKET", "OPC_UA",
                "VMS_DIANMING", "VMS_FENGHAI", "VMS_SANXI", "VMS_NOVA", "VMS_XIANKE",
                name="protocoltype",
            ),
            type_=sa.Enum(
                "MQTT", "MODBUS_TCP", "TCP", "UDP", "HTTP", "WEBSOCKET", "OPC_UA",
                "VMS_DIANMING", "VMS_FENGHAI", "VMS_SANXI", "VMS_NOVA", "VMS_XIANKE",
                "CMS_DIANMING", "CMS_FENGHAI", "CMS_SANSI", "CMS_NOVA", "CMS_XIANKE",
                name="protocoltype",
            ),
            server_default=None,
            existing_nullable=False,
        )

    # Step 2: update data (uppercase enum names; also fix sanxi -> sansi)
    op.execute("UPDATE device SET protocol_type = 'CMS_DIANMING' WHERE protocol_type = 'VMS_DIANMING'")
    op.execute("UPDATE device SET protocol_type = 'CMS_FENGHAI' WHERE protocol_type = 'VMS_FENGHAI'")
    op.execute("UPDATE device SET protocol_type = 'CMS_SANSI' WHERE protocol_type = 'VMS_SANXI'")
    op.execute("UPDATE device SET protocol_type = 'CMS_NOVA' WHERE protocol_type = 'VMS_NOVA'")
    op.execute("UPDATE device SET protocol_type = 'CMS_XIANKE' WHERE protocol_type = 'VMS_XIANKE'")

    # Step 3: tighten CHECK to only allow CMS_* values
    with op.batch_alter_table("device", schema=None) as batch_op:
        batch_op.alter_column(
            "protocol_type",
            existing_type=sa.Enum(
                "MQTT", "MODBUS_TCP", "TCP", "UDP", "HTTP", "WEBSOCKET", "OPC_UA",
                "VMS_DIANMING", "VMS_FENGHAI", "VMS_SANXI", "VMS_NOVA", "VMS_XIANKE",
                "CMS_DIANMING", "CMS_FENGHAI", "CMS_SANSI", "CMS_NOVA", "CMS_XIANKE",
                name="protocoltype",
            ),
            type_=sa.Enum(
                "MQTT", "MODBUS_TCP", "TCP", "UDP", "HTTP", "WEBSOCKET", "OPC_UA",
                "CMS_DIANMING", "CMS_FENGHAI", "CMS_SANSI", "CMS_NOVA", "CMS_XIANKE",
                name="protocoltype",
            ),
            server_default=None,
            existing_nullable=False,
        )


def downgrade() -> None:
    """Revert CMS_* back to VMS_*."""
    # Step 1: widen CHECK to allow both
    with op.batch_alter_table("device", schema=None) as batch_op:
        batch_op.alter_column(
            "protocol_type",
            existing_type=sa.Enum(
                "MQTT", "MODBUS_TCP", "TCP", "UDP", "HTTP", "WEBSOCKET", "OPC_UA",
                "CMS_DIANMING", "CMS_FENGHAI", "CMS_SANSI", "CMS_NOVA", "CMS_XIANKE",
                name="protocoltype",
            ),
            type_=sa.Enum(
                "MQTT", "MODBUS_TCP", "TCP", "UDP", "HTTP", "WEBSOCKET", "OPC_UA",
                "VMS_DIANMING", "VMS_FENGHAI", "VMS_SANXI", "VMS_NOVA", "VMS_XIANKE",
                "CMS_DIANMING", "CMS_FENGHAI", "CMS_SANSI", "CMS_NOVA", "CMS_XIANKE",
                name="protocoltype",
            ),
            server_default=None,
            existing_nullable=False,
        )

    # Step 2: revert data (CMS_SANSI -> VMS_SANXI restores the original typo)
    op.execute("UPDATE device SET protocol_type = 'VMS_DIANMING' WHERE protocol_type = 'CMS_DIANMING'")
    op.execute("UPDATE device SET protocol_type = 'VMS_FENGHAI' WHERE protocol_type = 'CMS_FENGHAI'")
    op.execute("UPDATE device SET protocol_type = 'VMS_SANXI' WHERE protocol_type = 'CMS_SANSI'")
    op.execute("UPDATE device SET protocol_type = 'VMS_NOVA' WHERE protocol_type = 'CMS_NOVA'")
    op.execute("UPDATE device SET protocol_type = 'VMS_XIANKE' WHERE protocol_type = 'CMS_XIANKE'")

    # Step 3: tighten CHECK to only allow VMS_* values
    with op.batch_alter_table("device", schema=None) as batch_op:
        batch_op.alter_column(
            "protocol_type",
            existing_type=sa.Enum(
                "MQTT", "MODBUS_TCP", "TCP", "UDP", "HTTP", "WEBSOCKET", "OPC_UA",
                "VMS_DIANMING", "VMS_FENGHAI", "VMS_SANXI", "VMS_NOVA", "VMS_XIANKE",
                "CMS_DIANMING", "CMS_FENGHAI", "CMS_SANSI", "CMS_NOVA", "CMS_XIANKE",
                name="protocoltype",
            ),
            type_=sa.Enum(
                "MQTT", "MODBUS_TCP", "TCP", "UDP", "HTTP", "WEBSOCKET", "OPC_UA",
                "VMS_DIANMING", "VMS_FENGHAI", "VMS_SANXI", "VMS_NOVA", "VMS_XIANKE",
                name="protocoltype",
            ),
            server_default=None,
            existing_nullable=False,
        )
