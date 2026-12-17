"""record pot care

Revision ID: d921e7f62545
Revises: f757cc6cc581
Create Date: 2026-12-17 00:09:20.869628

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd921e7f62545'
down_revision: Union[str, Sequence[str], None] = 'f757cc6cc581'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('care_operations',
        sa.Column('request_id', sa.String(), nullable=False),
        sa.Column('entered_at', sa.DateTime(), nullable=False),
        sa.Column('undone_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('request_id')
    )
    op.create_table('care_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('operation_id', sa.String(), nullable=False),
        sa.Column('pot_id', sa.Integer(), nullable=False),
        sa.Column('occurred_at', sa.DateTime(), nullable=False),
        sa.Column('expected_version', sa.Integer(), nullable=False),
        sa.CheckConstraint('expected_version >= 0', name='nonnegative_expected_version'),
        sa.ForeignKeyConstraint(['operation_id'], ['care_operations.request_id'], ),
        sa.ForeignKeyConstraint(['pot_id'], ['pots.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('operation_id', 'pot_id')
    )
    with op.batch_alter_table('care_events', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_care_events_pot_id'), ['pot_id'], unique=False)

    with op.batch_alter_table('pots', schema=None) as batch_op:
        batch_op.add_column(sa.Column('version', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_table('care_events')
    op.drop_table('care_operations')
    with op.batch_alter_table('pots') as batch_op:
        batch_op.drop_column('version')
