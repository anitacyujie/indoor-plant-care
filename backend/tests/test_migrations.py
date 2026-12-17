from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

import app.all_models  # noqa: F401  registers every table on Base.metadata
from app.core import database
from app.core.database import Base, create_db_engine

MIGRATIONS_DIR = Path(__file__).parent.parent / "migrations"


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """An engine on an empty database file that migrations/env.py will target."""
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setattr(database, "DATABASE_URL", url)
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def alembic_config():
    # Built in code rather than from alembic.ini, so env.py skips the ini's
    # logging setup, which would replace pytest's log capture.
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    return config


def test_migrations_match_models(engine, alembic_config):
    command.upgrade(alembic_config, "head")
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == []


def checks_and_indexes(engine: Engine) -> tuple[dict, dict]:
    """CHECK constraints and index definitions, with whitespace normalized.

    compare_metadata skips both on SQLite, so they are compared directly.
    """
    inspector = inspect(engine)
    checks = {
        (table, check["name"]): " ".join(check["sqltext"].split())
        for table in inspector.get_table_names()
        for check in inspector.get_check_constraints(table)
    }
    with engine.connect() as connection:
        rows = connection.execute(
            # sql is NULL for indexes SQLite creates itself (e.g. for PRIMARY KEY)
            text("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL")
        )
        indexes = {name: " ".join(sql.split()) for name, sql in rows}
    return checks, indexes


def test_migrations_match_models_checks_and_indexes(engine, alembic_config):
    command.upgrade(alembic_config, "head")
    model_engine = create_db_engine("sqlite://")
    Base.metadata.create_all(model_engine)
    try:
        assert checks_and_indexes(engine) == checks_and_indexes(model_engine)
    finally:
        model_engine.dispose()


def test_existing_directions_are_filled_in(engine, alembic_config):
    command.upgrade(alembic_config, "8ecd6ca28407")  # just before application
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO products (id, brand, name, type, npk_n, npk_p, npk_k, npk_basis, notes, created_at)"
            " VALUES (1, 'Dyna-Gro', 'Foliage-Pro', 'liquid_fertilizer', 900, 300, 600, 'oxide', '',"
            " '2026-10-21 00:00:00')"
        ))
        connection.execute(text(
            "INSERT INTO product_label_directions"
            " (product_id, position, amount, amount_unit, water_volume, water_unit, frequency_kind)"
            " VALUES (1, 0, 0.25, 'tsp', 1, 'gal', 'every_watering')"
        ))

    command.upgrade(alembic_config, "head")

    with engine.connect() as connection:
        rows = connection.execute(text("SELECT application, details FROM product_label_directions"))
        assert [tuple(row) for row in rows] == [("soil", "")]


def test_downgrade_removes_all_tables(engine, alembic_config):
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]


# --- T04: products keep their label data under one initial formulation

BEFORE_FORMULATIONS = "f757cc6cc581"


def insert_legacy_product(connection, id, type, npk=None, brand="Acme", name=None):
    n, p, k, basis = npk or (None, None, None, None)
    connection.execute(
        text(
            "INSERT INTO products (id, brand, name, type, npk_n, npk_p, npk_k, npk_basis, notes, created_at)"
            " VALUES (:id, :brand, :name, :type, :n, :p, :k, :basis, '', '2026-10-21 00:00:00')"
        ),
        {"id": id, "brand": brand, "name": name or f"Product {id}", "type": type,
         "n": n, "p": p, "k": k, "basis": basis},
    )


def test_upgrade_maps_type_to_role_and_form(engine, alembic_config):
    command.upgrade(alembic_config, BEFORE_FORMULATIONS)
    with engine.begin() as connection:
        insert_legacy_product(connection, 1, "liquid_fertilizer", (900, 300, 600, "oxide"))
        insert_legacy_product(connection, 2, "soluble_powder", (2000, 2000, 2000, "elemental"))
        insert_legacy_product(connection, 3, "additive", (0, 0, 100, "oxide"))
        insert_legacy_product(connection, 4, "additive")

    command.upgrade(alembic_config, "head")

    with engine.connect() as connection:
        rows = connection.execute(text(
            "SELECT p.id, p.role, p.physical_form, f.npk_n, f.npk_p, f.npk_k, f.npk_basis"
            " FROM products p JOIN product_formulations f ON f.product_id = p.id ORDER BY p.id"
        ))
        assert [tuple(row) for row in rows] == [
            (1, "fertilizer", "liquid", 900, 300, 600, "oxide"),
            (2, "fertilizer", "soluble_powder", 2000, 2000, 2000, "elemental"),
            (3, "supplement", None, 0, 0, 100, "oxide"),
            (4, "supplement", None, None, None, None, None),
        ]
