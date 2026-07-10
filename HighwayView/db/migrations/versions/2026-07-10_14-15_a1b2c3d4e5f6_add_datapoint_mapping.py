"""Add data_point mapping column.

Per-point mapping configuration for downstream data flow. Stores a JSON
object like {"alias": "<canonical name>", "topic": "<optional>"}. The 数据点位
page lets operators define canonical aliases once; pipelines can then reuse
them via "use_point_aliases" instead of re-entering mappings per pipeline.

Revision ID: a1b2c3d4e5f6
Revises: e5f6a7b8c9d0
Create Date: 2026-07-10 14:15:00
"""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "data_point",
        sa.Column("mapping", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("data_point", "mapping")
