"""allow more label units

Revision ID: 5a575dff7c93
Revises: b9bd4db86a1e
Create Date: 2026-11-17 10:50:18.216808

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5a575dff7c93'
down_revision: Union[str, Sequence[str], None] = 'b9bd4db86a1e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_AMOUNT_UNITS = "amount_unit IN ('ml', 'g', 'tsp', 'tbsp', 'fl_oz', 'cup', 'pump', 'drop')"
NEW_WATER_UNITS = "water_unit IN ('L', 'gal', 'qt', 'pt', 'cup', 'fl_oz')"
OLD_AMOUNT_UNITS = "amount_unit IN ('ml', 'g', 'tsp', 'tbsp')"
OLD_WATER_UNITS = "water_unit IN ('L', 'gal')"


def replace_unit_checks(amount_sqltext: str, water_sqltext: str) -> None:
    # Written by hand: autogenerate does not detect CHECK changes. The batch
    # recreates the table, which would drop the expression index, so the index
    # is dropped first and created again after.
    op.drop_index('uq_direction_use', table_name='product_label_directions')
    with op.batch_alter_table('product_label_directions', schema=None) as batch_op:
        batch_op.drop_constraint('valid_amount_unit', type_='check')
        batch_op.drop_constraint('valid_water_unit', type_='check')
        batch_op.create_check_constraint('valid_amount_unit', amount_sqltext)
        batch_op.create_check_constraint('valid_water_unit', water_sqltext)
    op.create_index(
        'uq_direction_use',
        'product_label_directions',
        [sa.text('product_id'), sa.text('application'), sa.text('lower(use)')],
        unique=True,
    )


def upgrade() -> None:
    """Upgrade schema."""
    replace_unit_checks(NEW_AMOUNT_UNITS, NEW_WATER_UNITS)


def downgrade() -> None:
    """Downgrade schema."""
    # Fails if a direction uses a new unit: the old CHECKs have no place for it.
    replace_unit_checks(OLD_AMOUNT_UNITS, OLD_WATER_UNITS)
