"""Recording care for a set of pots (QA plan: T07 test design, T07a)."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.care import service as care
from app.care.models import CareOperation
from app.pots.models import Pot, PotCreation

AT = datetime(2026, 6, 1, 12, tzinfo=UTC)


@pytest.fixture
def pots(session):
    """Pots 1, 2 and 3 at version 0."""
    session.add(PotCreation(request_id="setup", fingerprint="", pots=[Pot(name=n) for n in "ABC"]))
    session.commit()


def versions(session):
    session.expire_all()
    return [pot.version for pot in session.query(Pot).order_by(Pot.id)]


def last_watered(session):
    return list(session.scalars(select(care.last_watered()).select_from(Pot).order_by(Pot.id)))


def event_count(session):
    return len(session.execute(care.effective_events()).all())


def test_batch_replay_ignores_order(session, pots):
    key = uuid4()
    original = care.record(session, key, AT, {1: 0, 2: 0})
    assert [e.pot_id for e in original] == [1, 2]
    assert {(e.operation_id, e.occurred_at, e.entered_at) for e in original} == {
        (str(key), AT, original[0].entered_at)}
    assert last_watered(session) == [AT, AT, None]
    replay = care.record(session, key, AT, {2: 0, 1: 0})
    assert replay == original
    assert event_count(session) == 2
    assert versions(session) == [1, 1, 0]


@pytest.mark.parametrize(("targets", "at"), [
    ({1: 0}, AT), ({1: 0, 2: 0, 3: 0}, AT), ({1: 0, 3: 0}, AT), ({1: 0, 2: 1}, AT),
    ({1: 0, 2: 0}, datetime(2026, 6, 1, 13, tzinfo=UTC)),
], ids=["drop-pot", "add-pot", "swap-pot", "change-version", "change-time"])
def test_batch_replay_conflict(session, pots, targets, at):
    key = uuid4()
    care.record(session, key, AT, {1: 0, 2: 0})
    with pytest.raises(HTTPException) as conflict:
        care.record(session, key, at, targets)
    assert conflict.value.status_code == 409
    session.rollback()
    assert event_count(session) == 2
    assert versions(session) == [1, 1, 0]


def test_stale_batch_writes_nothing(session, pots):
    care.record(session, uuid4(), AT, {2: 0})
    key = uuid4()
    with pytest.raises(care.StalePot):
        care.record(session, key, AT, {1: 0, 2: 0})
    assert session.get(CareOperation, str(key)) is None
    assert event_count(session) == 1
    assert versions(session) == [0, 1, 0]
