"""API tests for creating and listing pots (QA plan: T03 test design)."""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base, create_db_engine, get_session
from app.main import app
from app.pots.models import Pot, PotCreation
from app.pots.router import fingerprint
from tools.local_access import HEADER

UNKNOWN_DATES = {"last_watered_at": None, "last_fed_at": None, "last_supplemented_at": None}


def create(client, names, request_id=None):
    return client.post("/pots", json={"request_id": str(request_id or uuid4()), "names": names})


def test_name_only_pots(client):
    first = create(client, ["Fern", "Fern"])
    second = create(client, ["Fern"])

    assert first.status_code == second.status_code == 201
    pots = first.json() + second.json()
    assert len({pot["id"] for pot in pots}) == 3
    for pot in pots:
        assert pot == {"id": pot["id"], "name": "Fern", "version": 0, "timezone": "America/Los_Angeles"} | UNKNOWN_DATES
    assert client.get("/pots").json() == pots


@pytest.mark.parametrize(
    ("sent", "stored"),
    [("F", "F"), ("F" * 30, "F" * 30), ("蕨" * 30, "蕨" * 30), ("  Fern  ", "Fern")],
    ids=["1-char", "30-chars", "30-chinese-chars", "padded"],
)
def test_pot_name_bounds_accepted(client, sent, stored):
    response = create(client, [sent])
    assert response.status_code == 201
    assert response.json()[0]["name"] == stored


@pytest.mark.parametrize("name", ["", "   ", "F" * 31, "蕨" * 31], ids=["empty", "spaces", "31-chars", "31-chinese-chars"])
def test_pot_name_bounds_rejected(client, name):
    assert create(client, [name]).status_code == 422
    assert client.get("/pots").json() == []


@pytest.mark.parametrize(
    "name",
    ["F" * 31, " Fern", "Fern ", "", "\tFern", "Fern\n", "\xa0Fern", "Fern\u3000"],
    ids=["31-chars", "leading-space", "trailing-space", "empty", "leading-tab", "trailing-newline",
         "leading-no-break-space", "trailing-ideographic-space"],
)
def test_pot_name_bounds_in_database(session, name):
    session.add(PotCreation(request_id="r", fingerprint="f"))
    session.add(Pot(name=name, request_id="r"))
    with pytest.raises(IntegrityError, match="pot_name_trimmed_1_to_30"):
        session.commit()


def test_pot_name_inner_space_in_database(session):
    session.add(PotCreation(request_id="r", fingerprint="f"))
    session.add(Pot(name="Fe rn", request_id="r"))
    session.commit()
    assert session.scalars(select(Pot.name)).all() == ["Fe rn"]


@pytest.mark.parametrize("count", [1, 200])
def test_batch_size_bounds_accepted(client, count):
    response = create(client, [f"Pot {n}" for n in range(count)])
    assert response.status_code == 201
    assert len(client.get("/pots").json()) == count


@pytest.mark.parametrize("count", [0, 201])
def test_batch_size_bounds_rejected(client, count):
    assert create(client, [f"Pot {n}" for n in range(count)]).status_code == 422
    assert client.get("/pots").json() == []


@pytest.mark.parametrize("bad", ["F" * 31, "  "], ids=["too-long", "blank"])
def test_invalid_name_rejects_request(client, bad):
    existing = create(client, ["Monstera"]).json()

    response = create(client, ["Fern", "Pothos", bad, "Hoya"])

    assert response.status_code == 422
    assert [error["loc"] for error in response.json()["detail"]] == [["body", "names", 2]]
    assert client.get("/pots").json() == existing


def test_unknown_field_rejects_request(client):
    response = client.post("/pots", json={"request_id": str(uuid4()), "names": ["Fern"], "group": "Ferns"})
    assert response.status_code == 422
    assert client.get("/pots").json() == []


def test_create_replay(client):
    request_id = uuid4()
    original = create(client, ["A", "A", "B"], request_id)
    assert original.status_code == 201

    replay = create(client, ["A", "A", "B"], request_id)
    assert (replay.status_code, replay.json()) == (201, original.json())
    assert client.get("/pots").json() == original.json()

    for changed in (["A", "B"], ["B", "A", "A"]):
        assert create(client, changed, request_id).status_code == 409
    assert client.get("/pots").json() == original.json()

    again = create(client, ["A", "A", "B"])
    assert again.status_code == 201
    assert len(client.get("/pots").json()) == 6


@pytest.mark.parametrize("request_id", [None, "", "not-a-uuid"], ids=["missing", "empty", "malformed"])
def test_create_needs_request_id(client, request_id):
    body = {"names": ["Fern"]} | ({} if request_id is None else {"request_id": request_id})
    assert client.post("/pots", json=body).status_code == 422
    assert client.get("/pots").json() == []


@pytest.fixture
def restartable(private_client, provider, tmp_path):
    """A signed-in client on a database file, and a function that reopens that file."""
    url = f"sqlite:///{tmp_path / 'pots.db'}"
    engines = []

    def open_storage():
        if engines:
            engines[-1].dispose()
        engines.append(create_db_engine(url))
        Base.metadata.create_all(engines[-1])

        def get_file_session():
            with Session(engines[-1]) as session:
                yield session

        app.dependency_overrides[get_session] = get_file_session

    open_storage()
    private_client.headers[HEADER] = provider.assertion()
    assert private_client.post("/session").status_code == 204
    yield private_client, open_storage, url
    engines[-1].dispose()


def test_list_order(restartable):
    client, reopen, _ = restartable
    assert client.get("/pots").json() == []

    create(client, ["C", "A", "B"])
    create(client, ["A"])
    expected = ["C", "A", "B", "A"]
    assert [pot["name"] for pot in client.get("/pots").json()] == expected
    first_read = client.get("/pots").json()
    assert client.get("/pots").json() == first_read

    reopen()
    assert client.get("/pots").json() == first_read

    create(client, ["Z"])
    assert [pot["name"] for pot in client.get("/pots").json()] == expected + ["Z"]


@pytest.mark.parametrize("competing_names", [["A", "B"], ["Other"]], ids=["identical", "other-names"])
def test_concurrent_replay(restartable, monkeypatch, competing_names):
    """A competing request with the same ID commits after this one looked it up."""
    client, _, url = restartable
    request_id = str(uuid4())
    competitor = create_db_engine(url)
    looked_up = Session.get

    def get_then_lose_race(session, model, key, *args, **kwargs):
        found = looked_up(session, model, key, *args, **kwargs)
        if model is PotCreation and key == request_id and found is None and not competitor_ids:
            with Session(competitor) as other:
                creation = PotCreation(request_id=request_id, fingerprint=fingerprint(competing_names),
                                       pots=[Pot(name=name) for name in competing_names])
                other.add(creation)
                other.commit()
                competitor_ids.extend(pot.id for pot in creation.pots)
        return found

    competitor_ids = []
    monkeypatch.setattr(Session, "get", get_then_lose_race)
    response = create(client, ["A", "B"], request_id)
    competitor.dispose()

    if competing_names == ["A", "B"]:
        assert response.status_code == 201
        assert [pot["id"] for pot in response.json()] == competitor_ids
    else:
        assert response.status_code == 409
    assert [pot["id"] for pot in client.get("/pots").json()] == competitor_ids


def water(version=0, at="2026-06-01T12:00:00Z"):
    return dict(request_id=str(uuid4()), version=version, occurred_at=at)


def test_water_target(restartable):
    client, reopen, _ = restartable
    first, second = create(client, ["Fern", "Fern"]).json()
    entries = []
    for body in [water(), water(1, "2026-06-01T13:00:00Z")]:
        response = client.post("/pots/2/water", json=body)
        assert response.status_code == 201
        entry = response.json()
        assert entry["operation_id"] == body["request_id"]
        assert entry["pot_id"] == second["id"]
        assert "product" not in entry and "dose" not in entry
        entries.append(entry)
    reopen()
    assert entries[0]["id"] != entries[1]["id"]
    assert client.get("/pots/1/history").json() == []
    assert client.get("/pots/2/history").json() == entries[::-1]
    assert client.get("/pots").json() == [first, second | dict(version=2, last_watered_at="2026-06-01T13:00:00Z")]


@pytest.mark.parametrize(("target", "changes"), [
    (2, {}), (1, dict(version=2)), (1, dict(occurred_at="2026-06-02T12:00:00Z")),
], ids=["target", "version", "time"])
def test_water_replay(restartable, target, changes):
    from concurrent.futures import ThreadPoolExecutor

    client, _, _ = restartable
    create(client, ["Fern", "Fern"])
    body = water()
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: client.post("/pots/1/water", json=body), range(2)))
    assert [r.status_code for r in replies] == [201, 201]
    assert replies[0].json() == replies[1].json()
    assert client.get("/pots/1/history").json() == [replies[0].json()]
    assert client.post("/pots/1/water", json=water(1)).status_code == 201
    assert client.post("/pots/1/water", json=body).json() == replies[0].json()
    assert client.post(f"/pots/{target}/water", json=body | changes).status_code == 409
    assert [p["version"] for p in client.get("/pots").json()] == [2, 0]


@pytest.mark.parametrize("changes", [
    {"request_id": None}, {"request_id": "bad"}, {"occurred_at": "2026-06-01T12:00:00"},
    {"version": -1}, {"version": "0"}, {"dose": 1},
], ids=["missing-key", "bad-key", "naive-time", "negative-version", "string-version", "dose"])
def test_water_invalid(client, changes):
    create(client, ["Fern"])
    body = water() | changes
    if body["request_id"] is None:
        del body["request_id"]
    assert client.post("/pots/1/water", json=body).status_code == 422
    assert client.get("/pots/1/history").json() == []


@pytest.mark.parametrize("target", [1, 3], ids=["member", "non-member"])
def test_water_refuses_batch_operation(restartable, target):
    from datetime import UTC, datetime

    from app.care import service as care

    client, _, url = restartable
    create(client, ["A", "B", "C"])
    body = water()
    engine = create_db_engine(url)
    with Session(engine) as db:
        # Until the batch endpoint exists, a several-pot operation comes from the shared code.
        care.record(db, UUID(body["request_id"]), datetime(2026, 6, 1, 12, tzinfo=UTC), {1: 0, 2: 0})
    engine.dispose()
    before = client.get("/pots").json()
    assert client.post(f"/pots/{target}/water", json=body).status_code == 409
    assert client.get("/pots").json() == before
    assert [len(client.get(f"/pots/{pot}/history").json()) for pot in (1, 2, 3)] == [1, 1, 0]


def test_stale_water(restartable):
    from sqlalchemy import text

    client, _, url = restartable
    create(client, ["Fern"])
    assert client.post("/pots/1/water", json=water()).status_code == 201
    stale = client.post("/pots/1/water", json=water())
    assert stale.status_code == 409
    assert stale.json()["detail"]["current"] == client.get("/pots").json()[0]
    engine = create_db_engine(url)
    with engine.begin() as db:
        db.execute(text("CREATE TRIGGER fail AFTER INSERT ON care_events "
                        "BEGIN SELECT RAISE(ABORT, 'forced'); END"))
    body = water(1)
    with pytest.raises(IntegrityError, match="forced"):
        client.post("/pots/1/water", json=body)
    with engine.begin() as db:
        for table in ["care_operations", "care_events"]:
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 1
        db.execute(text("DROP TRIGGER fail"))
    engine.dispose()
    assert client.get("/pots").json()[0]["version"] == 1
    assert client.post("/pots/1/water", json=body).status_code == 201


def test_water_history_undo(restartable):
    from sqlalchemy import text

    client, reopen, url = restartable
    create(client, ["A", "B"])
    unrelated = client.post("/pots/2/water", json=water()).json()
    events = [client.post("/pots/1/water", json=water(i, f"2026-06-0{i+1}T12:00:00Z")).json()
              for i in range(3)]
    assert client.post(f"/pots/2/undo/{events[0]['operation_id']}").status_code == 404
    remaining = events[::-1]
    for index in [0, 2, 1]:
        path = f"/pots/1/undo/{events[index]['operation_id']}"
        remaining.remove(events[index])
        current = client.post(path).json()
        assert current["last_watered_at"] == (remaining[0]["occurred_at"] if remaining else None)
        assert client.post(path).json() == current
        reopen()
        assert client.get("/pots").json()[0] == current
        assert client.get("/pots/1/history").json() == remaining
        assert client.get("/pots/2/history").json() == [unrelated]
    engine = create_db_engine(url)
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM care_operations WHERE undone_at IS NOT NULL")) == 3
        assert db.scalar(text("SELECT count(*) FROM care_events")) == 4
    engine.dispose()


@pytest.mark.parametrize("case", ["anonymous", "expired", "signed-out", "unrelated", "wrong-origin"])
def test_water_access(client, provider, case):
    create(client, ["Private fern"])
    original = water()
    entry = client.post("/pots/1/water", json=original).json()
    owner = dict(client.headers)
    if case == "signed-out":
        # Revoke a second session, keeping the original for verification.
        original_cookie = client.cookies["__Host-workspace"]
        client.cookies.clear()
        assert client.post("/session").status_code == 204
        revoked = client.cookies["__Host-workspace"]
        assert client.post("/logout").status_code == 204
        client.cookies.set("__Host-workspace", revoked)
    elif case == "anonymous":
        del client.headers[HEADER]
    elif case == "expired":
        client.headers[HEADER] = provider.assertion(exp=1)
    elif case == "unrelated":
        client.headers[HEADER] = provider.assertion(sub="someone-else")
    else:
        client.headers["Origin"] = "https://other.example.test"
    if case != "wrong-origin":
        assert client.get("/pots/1/history").status_code in (401, 403)
    for path, body in [("water", original), ("water", water(1)), ("undo/" + original["request_id"], None)]:
        denied = client.post("/pots/1/" + path, json=body)
        assert denied.status_code in (401, 403)
        assert original["request_id"] not in denied.text and "Private fern" not in denied.text
    client.headers.update(owner)
    if case == "signed-out":
        client.cookies.clear()
        client.cookies.set("__Host-workspace", original_cookie)
    assert client.get("/pots/1/history").json() == [entry]
