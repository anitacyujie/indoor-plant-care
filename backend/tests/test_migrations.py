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


@pytest.mark.parametrize(("op", "pot", "version"), [
    ("r", 7, 0), ("r", 8, 0), ("missing", 7, 0), ("second", 7, -1),
], ids=["duplicate-target", "missing-pot", "missing-operation", "negative-version"])
def test_care_migration(engine, alembic_config, op, pot, version):
    from alembic.script import ScriptDirectory
    from sqlalchemy.exc import IntegrityError

    assert len(ScriptDirectory.from_config(alembic_config).get_heads()) == 1
    command.upgrade(alembic_config, "f757cc6cc581")
    with engine.begin() as db:
        db.execute(text("INSERT INTO pot_creations VALUES ('a','hash','2026-01-01')"))
        db.execute(text("INSERT INTO pots VALUES (7,'Fern','a','2026-01-01')"))
        original = db.execute(text("SELECT * FROM pots")).all()
    command.upgrade(alembic_config, "head")
    with engine.begin() as db:
        assert db.execute(text("SELECT id,name,request_id,created_at FROM pots")).all() == original
        assert db.scalar(text("SELECT version FROM pots")) == 0
        assert db.scalar(text("SELECT count(*) FROM care_events")) == 0
        operation = text("INSERT INTO care_operations (request_id,entered_at) VALUES ('r','2026-01-02')")
        event = text("INSERT INTO care_events (operation_id,pot_id,occurred_at,expected_version) "
                     "VALUES (:op,:pot,'2026-01-02',:version)")
        db.execute(operation)
        with pytest.raises(IntegrityError):
            db.execute(operation)
        db.execute(event, dict(op="r", pot=7, version=0))
        db.execute(text("INSERT INTO care_operations (request_id,entered_at) VALUES ('second','2026-01-02')"))
        with pytest.raises(IntegrityError):
            db.execute(event, dict(op=op, pot=pot, version=version))
    command.downgrade(alembic_config, "f757cc6cc581")
    with engine.connect() as db:
        assert db.execute(text("SELECT * FROM pots")).all() == original
        assert db.execute(text("SELECT * FROM pot_creations")).all() == [("a", "hash", "2026-01-01")]
