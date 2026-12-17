import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session

import app.all_models  # noqa: F401  registers every table on Base.metadata
from app.core import database
from app.core.database import Base, create_db_engine, get_session
from app.main import app
from tools.local_access import HEADER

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
# Later migrations change other tables (T06 adds pots.version), so these
# tests stop at the formulation revision instead of head.
AFTER_FORMULATIONS = "da20c71e45fc"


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

    command.upgrade(alembic_config, AFTER_FORMULATIONS)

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


# W11: a synthetic catalogue shaped after real patterns (invented brands and
# names, no personal doses). IDs have gaps and directions are inserted out of
# label order, so nothing can pass by matching IDs or insertion order.
LEGACY_CATALOGUE = [
    "INSERT INTO products VALUES"
    " (2, 'Verdant Labs', 'Foliage Balance', 'liquid_fertilizer', 250, 75, 325, 'oxide', 'Shake well.', '2026-10-01 08:00:00'),"
    " (3, 'Verdant Labs', 'Silica Boost', 'additive', 0, 0, 200, 'oxide', '', '2026-10-02 08:00:00'),"
    " (5, 'Kelp Co', 'Sea Tonic', 'additive', NULL, NULL, NULL, NULL, 'Smells of the sea.', '2026-10-03 08:00:00'),"
    " (7, 'Granite Gardens', 'All Purpose', 'soluble_powder', 2000, 2000, 2000, 'elemental', '', '2026-10-04 08:00:00'),"
    " (8, '绿野', '通用营养液', 'liquid_fertilizer', 500, 300, 400, 'oxide', '稀释后使用。', '2026-10-05 08:00:00')",
    "INSERT INTO product_label_directions"
    " (id, product_id, position, application, amount, amount_unit, water_volume, water_unit,"
    " frequency_kind, frequency_days, use, details) VALUES"
    " (10, 2, 0, 'soil', 2, 'ml', 1, 'L', 'every_watering', NULL, NULL, ''),"
    " (11, 2, 2, 'hydroponic', 3, 'ml', 1, 'L', 'interval', 7, 'Bloom', 'Reduce in winter.'),"
    " (12, 2, 3, 'foliar', 0.5, 'ml', 1, 'L', 'as_needed', NULL, NULL, 'Spray in the morning.'),"
    " (14, 2, 1, 'hydroponic', 1.5, 'ml', 1, 'L', 'every_watering', NULL, 'Grow', ''),"
    " (20, 3, 0, 'soil', 1, 'ml', 1, 'L', 'every_watering', NULL, NULL, ''),"
    " (21, 5, 0, 'soil', 5, 'ml', 1, 'gal', 'interval', 14, 'Maintenance', ''),"
    " (22, 8, 0, 'soil', 2, 'ml', 1, 'L', 'interval', 10, NULL, '')",
    "INSERT INTO pot_creations VALUES ('request-1', 'fingerprint-1', '2026-11-01 08:00:00')",
    "INSERT INTO pots VALUES (1, 'Fern', 'request-1', '2026-11-01 08:00:00'),"
    " (2, 'Fern', 'request-1', '2026-11-01 08:00:00')",
    "INSERT INTO growing_media VALUES (4, 'Aroid mix', 'soil', 'Chunky.', '2026-10-10 08:00:00')",
    "INSERT INTO growing_medium_components VALUES (1, 4, 'bark', NULL, 2), (2, 4, 'other', 'zeolite', 1)",
    "INSERT INTO owner_sessions VALUES ('digest-1', 'owner', 1900000000, NULL)",
]
UNRELATED_TABLES = ["pot_creations", "pots", "growing_media", "growing_medium_components", "owner_sessions"]


def direction(application, amount, water_unit, frequency, use, details=""):
    return {
        "application": application, "amount": amount, "amount_unit": "ml",
        "water_volume": 1, "water_unit": water_unit, "frequency": frequency,
        "use": use, "details": details,
    }


EVERY_WATERING = {"kind": "every_watering"}

# What GET /products returns after the upgrade, sorted by brand and name,
# without formulation IDs (they are new). Written from the fixture above.
EXPECTED_CATALOGUE = [
    {"id": 7, "brand": "Granite Gardens", "name": "All Purpose", "role": "fertilizer",
     "physical_form": "soluble_powder", "notes": "", "created_at": "2026-10-04T08:00:00Z",
     "formulations": [{"npk": {"n": 20, "p": 20, "k": 20, "basis": "elemental"}, "label_directions": []}]},
    {"id": 5, "brand": "Kelp Co", "name": "Sea Tonic", "role": "supplement",
     "physical_form": None, "notes": "Smells of the sea.", "created_at": "2026-10-03T08:00:00Z",
     "formulations": [{"npk": None, "label_directions": [
         direction("soil", 5, "gal", {"kind": "interval", "days": 14}, "Maintenance")]}]},
    {"id": 2, "brand": "Verdant Labs", "name": "Foliage Balance", "role": "fertilizer",
     "physical_form": "liquid", "notes": "Shake well.", "created_at": "2026-10-01T08:00:00Z",
     "formulations": [{"npk": {"n": 2.5, "p": 0.75, "k": 3.25, "basis": "oxide"}, "label_directions": [
         direction("soil", 2, "L", EVERY_WATERING, None),
         direction("hydroponic", 1.5, "L", EVERY_WATERING, "Grow"),
         direction("hydroponic", 3, "L", {"kind": "interval", "days": 7}, "Bloom", "Reduce in winter."),
         direction("foliar", 0.5, "L", {"kind": "as_needed"}, None, "Spray in the morning."),
     ]}]},
    {"id": 3, "brand": "Verdant Labs", "name": "Silica Boost", "role": "supplement",
     "physical_form": None, "notes": "", "created_at": "2026-10-02T08:00:00Z",
     "formulations": [{"npk": {"n": 0, "p": 0, "k": 2, "basis": "oxide"}, "label_directions": [
         direction("soil", 1, "L", EVERY_WATERING, None)]}]},
    {"id": 8, "brand": "绿野", "name": "通用营养液", "role": "fertilizer",
     "physical_form": "liquid", "notes": "稀释后使用。", "created_at": "2026-10-05T08:00:00Z",
     "formulations": [{"npk": {"n": 5, "p": 3, "k": 4, "basis": "oxide"}, "label_directions": [
         direction("soil", 2, "L", {"kind": "interval", "days": 10}, None)]}]},
]


def build_legacy_catalogue(engine, alembic_config):
    command.upgrade(alembic_config, BEFORE_FORMULATIONS)
    with engine.begin() as connection:
        for statement in LEGACY_CATALOGUE:
            connection.execute(text(statement))


def snapshot(engine, tables) -> dict[str, list[dict]]:
    """Every row of each table, as dicts in primary key order."""
    with engine.connect() as connection:
        return {
            table: [dict(row._mapping) for row in connection.execute(text(f"SELECT * FROM {table} ORDER BY 1"))]
            for table in tables
        }


def read_catalogue(client, provider, engine) -> list[dict]:
    """GET /products and each GET /products/{id}, served from engine's database."""
    def get_test_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    client.headers[HEADER] = provider.assertion()
    assert client.post("/session").status_code == 204  # the owner session is stored there too
    listed = client.get("/products").json()
    assert [client.get(f"/products/{p['id']}").json() for p in listed] == listed
    return listed


def without_formulation_ids(catalogue: list[dict]) -> list[dict]:
    return [
        p | {"formulations": [{k: v for k, v in f.items() if k != "id"} for f in p["formulations"]]}
        for p in catalogue
    ]


def check_upgraded_catalogue(engine, before):
    """The SQL side of W11: same products and directions, one formulation each."""
    after = snapshot(engine, ["products", "product_formulations", "product_label_directions", *UNRELATED_TABLES])
    for table in UNRELATED_TABLES:
        assert after[table] == before[table], table
    kept = ["id", "brand", "name", "notes", "created_at"]
    assert [{k: p[k] for k in kept} for p in after["products"]] == [
        {k: p[k] for k in kept} for p in before["products"]
    ]

    formulations = after["product_formulations"]
    assert sorted(f["product_id"] for f in formulations) == [2, 3, 5, 7, 8]
    assert len({f["id"] for f in formulations}) == 5
    product_of = {f["id"]: f["product_id"] for f in formulations}

    def without_parent(row):
        return {k: v for k, v in row.items() if k not in ("product_id", "formulation_id")}

    directions = after["product_label_directions"]
    assert [without_parent(d) for d in directions] == [without_parent(d) for d in before["product_label_directions"]]
    assert [product_of[d["formulation_id"]] for d in directions] == [
        d["product_id"] for d in before["product_label_directions"]
    ]


def test_upgrade_and_restore(engine, alembic_config, private_client, provider, tmp_path):
    build_legacy_catalogue(engine, alembic_config)
    before = snapshot(engine, ["products", "product_label_directions", *UNRELATED_TABLES])

    command.upgrade(alembic_config, AFTER_FORMULATIONS)

    check_upgraded_catalogue(engine, before)
    upgraded = read_catalogue(private_client, provider, engine)
    assert without_formulation_ids(upgraded) == EXPECTED_CATALOGUE

    # A fresh restore: copy the upgraded file into a new, empty one with the
    # SQLite backup API, then compare again.
    restored_path = tmp_path / "restored.db"
    source = sqlite3.connect(engine.url.database)
    target = sqlite3.connect(restored_path)
    try:
        source.backup(target)
    finally:
        source.close()
        target.close()
    restored = create_db_engine(f"sqlite:///{restored_path}")
    try:
        before_login = snapshot(engine, ["owner_sessions"])["owner_sessions"]
        check_upgraded_catalogue(restored, before | {"owner_sessions": before_login})
        assert read_catalogue(private_client, provider, restored) == upgraded
    finally:
        restored.dispose()


ALL_LEGACY_TABLES = ["products", "product_label_directions", *UNRELATED_TABLES]


def test_downgrade_restores_original_rows(engine, alembic_config, tmp_path, monkeypatch):
    build_legacy_catalogue(engine, alembic_config)
    before = snapshot(engine, ALL_LEGACY_TABLES)

    command.upgrade(alembic_config, AFTER_FORMULATIONS)
    command.downgrade(alembic_config, BEFORE_FORMULATIONS)

    assert snapshot(engine, ALL_LEGACY_TABLES) == before
    assert "product_formulations" not in inspect(engine).get_table_names()

    # The schema too: the same CHECKs and indexes as a database that never
    # left that revision.
    url = f"sqlite:///{tmp_path / 'untouched.db'}"
    monkeypatch.setattr(database, "DATABASE_URL", url)
    untouched = create_db_engine(url)
    try:
        command.upgrade(alembic_config, BEFORE_FORMULATIONS)
        assert checks_and_indexes(engine) == checks_and_indexes(untouched)
    finally:
        untouched.dispose()


HEAD_TABLES = ["products", "product_formulations", "product_label_directions", *UNRELATED_TABLES]


@pytest.mark.parametrize(
    "statements, cause",
    [
        (["INSERT INTO product_formulations (product_id) VALUES (2)"], "more than one formulation"),
        (["INSERT INTO products (id, brand, name, role, physical_form, notes, created_at)"
          " VALUES (9, 'Granite Gardens', 'Slow Feed', 'fertilizer', 'granules', '', '2026-12-01 08:00:00')",
          "INSERT INTO product_formulations (product_id, npk_n, npk_p, npk_k, npk_basis)"
          " VALUES (9, 1400, 1400, 1400, 'oxide')"], "no legacy type"),
        (["UPDATE products SET physical_form = 'liquid' WHERE id = 3"], "no legacy type"),
        (["UPDATE products SET physical_form = NULL WHERE id = 7"], "no legacy type"),
        (["INSERT INTO products (id, brand, name, role, physical_form, notes, created_at)"
          " VALUES (9, 'verdant labs', 'FOLIAGE BALANCE', 'fertilizer', 'soluble_powder', '', '2026-12-01 08:00:00')",
          "INSERT INTO product_formulations (product_id, npk_n, npk_p, npk_k, npk_basis)"
          " VALUES (9, 2000, 2000, 2000, 'oxide')"], "more than one form"),
        (["DELETE FROM product_formulations WHERE product_id = 7"], "no formulation"),
        (["UPDATE product_formulations SET npk_n = NULL, npk_p = NULL, npk_k = NULL, npk_basis = NULL"
          " WHERE product_id = 7"], "fertilizer without NPK"),
    ],
    ids=["second-formulation", "granules", "liquid-supplement", "fertilizer-without-form", "two-forms",
         "no-formulation", "fertilizer-without-npk"],
)
def test_downgrade_refuses_unrestorable_data(engine, alembic_config, statements, cause):
    build_legacy_catalogue(engine, alembic_config)
    command.upgrade(alembic_config, AFTER_FORMULATIONS)
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
    before = snapshot(engine, HEAD_TABLES)
    schema = checks_and_indexes(engine)

    with pytest.raises(Exception, match=cause):
        command.downgrade(alembic_config, BEFORE_FORMULATIONS)

    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar() == AFTER_FORMULATIONS
    assert snapshot(engine, HEAD_TABLES) == before
    assert checks_and_indexes(engine) == schema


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
