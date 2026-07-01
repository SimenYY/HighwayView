"""Add IoT platform models (refactored, first-principles).

Removes DeviceTemplate/Rule/PipelineAction enum abstractions.
Device stores protocol_type directly; DeviceLog has level field;
Pipeline simplified (no filter_expr/transform_expr).

Revision ID: b2c3d4e5f6a7
Revises: 2b7380507a71
Create Date: 2026-07-01 19:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b2c3d4e5f6a7'
down_revision = '2b7380507a71'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Device table - protocol_type stored directly (no template FK)
    op.create_table(
        'device',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('protocol_type', sa.Enum(
            'mqtt', 'modbus_tcp', 'tcp', 'udp', 'http', 'websocket', 'opcua',
            'vms_dianming', 'vms_fenghai', 'vms_sanxi', 'vms_nova', 'vms_xianke',
            name='protocoltype',
        ), nullable=False),
        sa.Column('config', sa.JSON(), nullable=True),
        sa.Column('status', sa.Enum('online', 'offline', 'error', name='devicestatus'),
                  nullable=False, server_default='offline'),
        sa.Column('poll_interval', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('last_seen', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )

    # DataPoint table - auto-discovered from device interface
    op.create_table(
        'data_point',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('device_id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('address', sa.String(500), nullable=False),
        sa.Column('data_type', sa.String(50), nullable=False, server_default='float'),
        sa.Column('unit', sa.String(50), nullable=True, server_default=''),
        sa.Column('value', sa.Float(), nullable=True),
        sa.Column('raw_value', sa.Text(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['device_id'], ['device.id']),
    )

    # Pipeline table - simplified (no filter_expr/transform_expr)
    op.create_table(
        'pipeline',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('source_device_id', sa.String(36), nullable=True),
        sa.Column('action', sa.JSON(), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
        sa.ForeignKeyConstraint(['source_device_id'], ['device.id']),
    )

    # DeviceLog table - with level field for log level filtering
    op.create_table(
        'device_log',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('device_id', sa.String(36), nullable=False),
        sa.Column('event_type', sa.String(50), nullable=False),
        sa.Column('direction', sa.String(10), nullable=False, server_default='in'),
        sa.Column('level', sa.String(20), nullable=False, server_default='info'),
        sa.Column('payload', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['device_id'], ['device.id']),
    )
    op.create_index(
        'idx_device_log_filter', 'device_log',
        ['device_id', 'level', 'created_at'],
    )

    # PipelineLog table - no rule_id (Rule table deleted)
    op.create_table(
        'pipeline_log',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('pipeline_id', sa.String(36), nullable=True),
        sa.Column('device_id', sa.String(36), nullable=True),
        sa.Column('input_data', sa.Text(), nullable=True),
        sa.Column('output_data', sa.Text(), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='success'),
        sa.Column('error_msg', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['pipeline_id'], ['pipeline.id']),
        sa.ForeignKeyConstraint(['device_id'], ['device.id']),
    )


def downgrade() -> None:
    op.drop_table('pipeline_log')
    op.drop_index('idx_device_log_filter', table_name='device_log')
    op.drop_table('device_log')
    op.drop_table('pipeline')
    op.drop_table('data_point')
    op.drop_table('device')
    sa.Enum(name='protocoltype').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='devicestatus').drop(op.get_bind(), checkfirst=True)
