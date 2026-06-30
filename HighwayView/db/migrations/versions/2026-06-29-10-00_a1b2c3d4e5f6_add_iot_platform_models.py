"""Add IoT platform models.

Revision ID: a1b2c3d4e5f6
Revises: 2b7380507a71
Create Date: 2026-06-29 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '2b7380507a71'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # DeviceTemplate table
    op.create_table(
        'device_template',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('protocol', sa.String(50), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('config_schema', sa.JSON(), nullable=True),
        sa.Column('points_schema', sa.JSON(), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
    )

    # Device table
    op.create_table(
        'device',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('template_id', sa.String(36), nullable=False),
        sa.Column('config', sa.JSON(), nullable=True),
        sa.Column('status', sa.String(50), nullable=False, server_default='offline'),
        sa.Column('poll_interval', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('last_seen', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['template_id'], ['device_template.id'])
    )

    # DataPoint table
    op.create_table(
        'data_point',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('device_id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('address', sa.String(500), nullable=False),
        sa.Column('data_type', sa.String(50), nullable=False, server_default='float'),
        sa.Column('unit', sa.String(50), nullable=True),
        sa.Column('value', sa.Float(), nullable=True),
        sa.Column('raw_value', sa.Text(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['device_id'], ['device.id'])
    )

    # Pipeline table
    op.create_table(
        'pipeline',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('source_device_id', sa.String(36), nullable=True),
        sa.Column('filter_expr', sa.Text(), nullable=True),
        sa.Column('transform_expr', sa.Text(), nullable=True),
        sa.Column('action', sa.JSON(), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
        sa.ForeignKeyConstraint(['source_device_id'], ['device.id'])
    )

    # Rule table
    op.create_table(
        'rule',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('source_device_id', sa.String(36), nullable=True),
        sa.Column('condition', sa.Text(), nullable=False),
        sa.Column('action', sa.JSON(), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
        sa.ForeignKeyConstraint(['source_device_id'], ['device.id'])
    )

    # DeviceLog table
    op.create_table(
        'device_log',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('device_id', sa.String(36), nullable=False),
        sa.Column('event_type', sa.String(50), nullable=False),
        sa.Column('direction', sa.String(10), nullable=False, server_default='in'),
        sa.Column('payload', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['device_id'], ['device.id'])
    )

    # PipelineLog table
    op.create_table(
        'pipeline_log',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('pipeline_id', sa.String(36), nullable=True),
        sa.Column('rule_id', sa.String(36), nullable=True),
        sa.Column('device_id', sa.String(36), nullable=True),
        sa.Column('input_data', sa.Text(), nullable=True),
        sa.Column('output_data', sa.Text(), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='success'),
        sa.Column('error_msg', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['pipeline_id'], ['pipeline.id']),
        sa.ForeignKeyConstraint(['rule_id'], ['rule.id']),
        sa.ForeignKeyConstraint(['device_id'], ['device.id'])
    )


def downgrade() -> None:
    op.drop_table('pipeline_log')
    op.drop_table('device_log')
    op.drop_table('rule')
    op.drop_table('pipeline')
    op.drop_table('data_point')
    op.drop_table('device')
    op.drop_table('device_template')
