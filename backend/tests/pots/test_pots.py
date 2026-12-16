"""API tests for creating and listing pots (QA plan: T03 test design)."""

from uuid import uuid4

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
        assert pot == {"id": pot["id"], "name": "Fern"} | UNKNOWN_DATES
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
