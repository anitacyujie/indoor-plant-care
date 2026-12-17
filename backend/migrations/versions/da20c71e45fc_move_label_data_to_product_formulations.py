"""move label data to product formulations

Each product gets one initial formulation holding its NPK, and its label
directions move to that formulation with their IDs and order. The combined
type becomes a role and a physical form; a legacy additive's form is unknown.

Written by hand. SQLite cannot drop columns used in CHECKs, so tables are
rebuilt under a temporary name, filled, and renamed. The old tables are
dropped only after everything is copied, children first: with foreign keys
on, dropping a parent table deletes its children through ON DELETE CASCADE.
Renaming a table updates the foreign keys that refer to it. pysqlite opens
its transaction at the first INSERT and keeps the DDL after it inside, so a
failure once the copies start rolls everything back, except the empty table
created just before; drop it before trying again.

Downgrade refuses, before changing anything, data the old tables cannot hold.

Revision ID: da20c71e45fc
Revises: f757cc6cc581
Create Date: 2026-12-16 23:10:31.998131

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'da20c71e45fc'
down_revision: Union[str, Sequence[str], None] = 'f757cc6cc581'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_PRODUCTS = 'products_t04'
NEW_DIRECTIONS = 'product_label_directions_t04'

DIRECTION_CHECKS = [
    ("application <> 'foliar' OR frequency_kind <> 'every_watering'", 'foliar_not_every_watering'),
    ('amount > 0', 'amount_positive'),
    ('position >= 0', 'position_not_negative'),
    ("application IN ('soil', 'hydroponic', 'foliar')", 'valid_application'),
    ('water_volume > 0', 'water_volume_positive'),
    ('use IS NULL OR length(trim(use)) > 0', 'use_not_blank'),
    ("(frequency_kind = 'interval' AND frequency_days IS NOT NULL AND frequency_days > 0)"
     " OR (frequency_kind IN ('every_watering', 'as_needed') AND frequency_days IS NULL)",
     'valid_frequency'),
    ("amount_unit IN ('ml', 'g', 'tsp', 'tbsp', 'fl_oz', 'cup', 'pump', 'drop')", 'valid_amount_unit'),
    ("water_unit IN ('L', 'gal', 'qt', 'pt', 'cup', 'fl_oz')", 'valid_water_unit'),
]
# Every direction column except its parent key, copied unchanged.
DIRECTION_COLUMNS = [
    'id', 'position', 'application', 'amount', 'amount_unit', 'water_volume', 'water_unit',
    'frequency_kind', 'frequency_days', 'use', 'details',
]
INTO_DIRECTIONS = ', '.join(DIRECTION_COLUMNS)
FROM_DIRECTIONS = ', '.join(f'd.{column}' for column in DIRECTION_COLUMNS)

# The tables exactly as revision f757cc6cc581 left them, for downgrade.
OLD_PRODUCTS = """
CREATE TABLE products_old (
    id INTEGER NOT NULL,
    brand VARCHAR NOT NULL,
    name VARCHAR NOT NULL,
    type VARCHAR NOT NULL,
    npk_n INTEGER,
    npk_p INTEGER,
    npk_k INTEGER,
    npk_basis VARCHAR,
    notes VARCHAR NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT valid_npk_basis CHECK (npk_basis IN ('oxide', 'elemental')),
    CONSTRAINT fertilizer_has_npk CHECK (type = 'additive' OR npk_n IS NOT NULL),
    CONSTRAINT valid_type CHECK (type IN ('liquid_fertilizer', 'soluble_powder', 'additive')),
    CONSTRAINT npk_all_or_none CHECK ((npk_n IS NULL) = (npk_p IS NULL) AND (npk_n IS NULL) = (npk_k IS NULL) AND (npk_n IS NULL) = (npk_basis IS NULL)),
    CONSTRAINT brand_not_blank CHECK (length(trim(brand)) > 0),
    CONSTRAINT name_not_blank CHECK (length(trim(name)) > 0),
    CONSTRAINT npk_in_range CHECK (npk_n BETWEEN 0 AND 10000 AND npk_p BETWEEN 0 AND 10000 AND npk_k BETWEEN 0 AND 10000)
)
"""
OLD_DIRECTIONS = """
CREATE TABLE product_label_directions_old (
    id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    amount DOUBLE NOT NULL,
    amount_unit VARCHAR NOT NULL,
    water_volume DOUBLE NOT NULL,
    water_unit VARCHAR NOT NULL,
    frequency_kind VARCHAR NOT NULL,
    frequency_days INTEGER,
    use VARCHAR,
    application VARCHAR NOT NULL,
    details VARCHAR NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT foliar_not_every_watering CHECK (application <> 'foliar' OR frequency_kind <> 'every_watering'),
    CONSTRAINT uq_direction_position UNIQUE (product_id, position),
    CONSTRAINT amount_positive CHECK (amount > 0),
    CONSTRAINT position_not_negative CHECK (position >= 0),
    CONSTRAINT valid_application CHECK (application IN ('soil', 'hydroponic', 'foliar')),
    CONSTRAINT water_volume_positive CHECK (water_volume > 0),
    CONSTRAINT use_not_blank CHECK (use IS NULL OR length(trim(use)) > 0),
    CONSTRAINT valid_frequency CHECK ((frequency_kind = 'interval' AND frequency_days IS NOT NULL AND frequency_days > 0) OR (frequency_kind IN ('every_watering', 'as_needed') AND frequency_days IS NULL)),
    CONSTRAINT valid_amount_unit CHECK (amount_unit IN ('ml', 'g', 'tsp', 'tbsp', 'fl_oz', 'cup', 'pump', 'drop')),
    CONSTRAINT valid_water_unit CHECK (water_unit IN ('L', 'gal', 'qt', 'pt', 'cup', 'fl_oz')),
    FOREIGN KEY(product_id) REFERENCES products_old (id) ON DELETE CASCADE
)
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(NEW_PRODUCTS,
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('brand', sa.String(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('role', sa.String(), nullable=False),
    sa.Column('physical_form', sa.String(), nullable=True),
    sa.Column('notes', sa.String(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint('length(trim(brand)) > 0', name='brand_not_blank'),
    sa.CheckConstraint('length(trim(name)) > 0', name='name_not_blank'),
    sa.CheckConstraint("role IN ('fertilizer', 'supplement')", name='valid_role'),
    sa.CheckConstraint(
        "physical_form IS NULL OR physical_form IN ('liquid', 'soluble_powder', 'granules')",
        name='valid_physical_form'),
    sa.PrimaryKeyConstraint('id')
    )
    # A legacy additive's form is unknown (NULL), never guessed.
    op.execute(
        f"INSERT INTO {NEW_PRODUCTS} (id, brand, name, role, physical_form, notes, created_at)"
        " SELECT id, brand, name,"
        " CASE type WHEN 'additive' THEN 'supplement' ELSE 'fertilizer' END,"
        " CASE type WHEN 'liquid_fertilizer' THEN 'liquid'"
        " WHEN 'soluble_powder' THEN 'soluble_powder' END,"
        " notes, created_at FROM products"
    )

    op.create_table('product_formulations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('product_id', sa.Integer(), nullable=False),
    sa.Column('npk_n', sa.Integer(), nullable=True),
    sa.Column('npk_p', sa.Integer(), nullable=True),
    sa.Column('npk_k', sa.Integer(), nullable=True),
    sa.Column('npk_basis', sa.String(), nullable=True),
    sa.CheckConstraint("npk_basis IN ('oxide', 'elemental')", name='valid_npk_basis'),
    sa.CheckConstraint(
        '(npk_n IS NULL) = (npk_p IS NULL) AND (npk_n IS NULL) = (npk_k IS NULL)'
        ' AND (npk_n IS NULL) = (npk_basis IS NULL)', name='npk_all_or_none'),
    sa.CheckConstraint(
        'npk_n BETWEEN 0 AND 10000 AND npk_p BETWEEN 0 AND 10000 AND npk_k BETWEEN 0 AND 10000',
        name='npk_in_range'),
    sa.ForeignKeyConstraint(['product_id'], [f'{NEW_PRODUCTS}.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    # One formulation per product, with a new ID.
    op.execute(
        "INSERT INTO product_formulations (product_id, npk_n, npk_p, npk_k, npk_basis)"
        " SELECT id, npk_n, npk_p, npk_k, npk_basis FROM products ORDER BY id"
    )

    op.create_table(NEW_DIRECTIONS,
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('formulation_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('application', sa.String(), nullable=False),
    sa.Column('amount', sa.Double(), nullable=False),
    sa.Column('amount_unit', sa.String(), nullable=False),
    sa.Column('water_volume', sa.Double(), nullable=False),
    sa.Column('water_unit', sa.String(), nullable=False),
    sa.Column('frequency_kind', sa.String(), nullable=False),
    sa.Column('frequency_days', sa.Integer(), nullable=True),
    sa.Column('use', sa.String(), nullable=True),
    sa.Column('details', sa.String(), nullable=False),
    *[sa.CheckConstraint(sqltext, name=name) for sqltext, name in DIRECTION_CHECKS],
    sa.ForeignKeyConstraint(['formulation_id'], ['product_formulations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('formulation_id', 'position', name='uq_direction_position')
    )
    # Directions keep their IDs and positions, under their product's formulation.
    op.execute(
        f"INSERT INTO {NEW_DIRECTIONS} (formulation_id, {INTO_DIRECTIONS})"
        f" SELECT f.id, {FROM_DIRECTIONS} FROM product_label_directions d"
        " JOIN product_formulations f ON f.product_id = d.product_id"
    )

    op.drop_table('product_label_directions')
    op.drop_table('products')
    op.rename_table(NEW_PRODUCTS, 'products')
    op.rename_table(NEW_DIRECTIONS, 'product_label_directions')

    op.create_index(
        'uq_products_brand_name_form', 'products',
        [sa.text('lower(brand)'), sa.text('lower(name)'), sa.text("coalesce(physical_form, '')")],
        unique=True,
    )
    op.create_index(
        'ix_product_formulations_product_id', 'product_formulations', ['product_id'], unique=False)
    op.create_index(
        'ix_product_label_directions_formulation_id', 'product_label_directions',
        ['formulation_id'], unique=False)
    op.create_index(
        'uq_direction_use', 'product_label_directions',
        [sa.text('formulation_id'), sa.text('application'), sa.text('lower(use)')],
        unique=True,
    )


# Data the old tables cannot hold, each with the reason to refuse.
UNRESTORABLE = [
    ("SELECT product_id FROM product_formulations GROUP BY product_id HAVING count(*) > 1",
     "has more than one formulation"),
    # The copy joins each product to its formulation, so one without would be dropped.
    ("SELECT id FROM products WHERE id NOT IN (SELECT product_id FROM product_formulations)",
     "has no formulation"),
    ("SELECT p.id FROM products p JOIN product_formulations f ON f.product_id = p.id"
     " WHERE p.role = 'fertilizer' AND f.npk_n IS NULL",
     "is a fertilizer without NPK"),
    # IS NOT NULL: NULL IN (...) is NULL, and NOT NULL selects nothing.
    ("SELECT id FROM products WHERE NOT ("
     "(role = 'supplement' AND physical_form IS NULL)"
     " OR (role = 'fertilizer' AND physical_form IS NOT NULL"
     " AND physical_form IN ('liquid', 'soluble_powder')))",
     "has a role and form with no legacy type"),
    ("SELECT min(id) FROM products GROUP BY lower(brand), lower(name) HAVING count(*) > 1",
     "shares its brand and name with a product in more than one form"),
]


def refuse_unrestorable_data() -> None:
    connection = op.get_bind()
    for query, reason in UNRESTORABLE:
        ids = connection.exec_driver_sql(query).scalars().all()
        if ids:
            raise RuntimeError(
                f"Cannot downgrade: product {', '.join(map(str, ids))} {reason}."
                " Nothing was changed."
            )


def downgrade() -> None:
    """Downgrade schema."""
    refuse_unrestorable_data()
    op.execute(OLD_PRODUCTS)
    op.execute(
        "INSERT INTO products_old"
        " (id, brand, name, type, npk_n, npk_p, npk_k, npk_basis, notes, created_at)"
        " SELECT p.id, p.brand, p.name,"
        " CASE WHEN p.role = 'supplement' THEN 'additive'"
        " WHEN p.physical_form = 'liquid' THEN 'liquid_fertilizer'"
        " ELSE p.physical_form END,"
        " f.npk_n, f.npk_p, f.npk_k, f.npk_basis, p.notes, p.created_at"
        " FROM products p JOIN product_formulations f ON f.product_id = p.id"
    )
    op.execute(OLD_DIRECTIONS)
    op.execute(
        f"INSERT INTO product_label_directions_old (product_id, {INTO_DIRECTIONS})"
        f" SELECT f.product_id, {FROM_DIRECTIONS} FROM product_label_directions d"
        " JOIN product_formulations f ON f.id = d.formulation_id"
    )

    op.drop_table('product_label_directions')
    op.drop_table('product_formulations')
    op.drop_table('products')
    op.rename_table('products_old', 'products')
    op.rename_table('product_label_directions_old', 'product_label_directions')

    op.create_index(
        'uq_products_brand_name', 'products',
        [sa.text('lower(brand)'), sa.text('lower(name)')], unique=True)
    op.create_index(
        'ix_product_label_directions_product_id', 'product_label_directions',
        ['product_id'], unique=False)
    op.create_index(
        'uq_direction_use', 'product_label_directions',
        [sa.text('product_id'), sa.text('application'), sa.text('lower(use)')],
        unique=True,
    )
