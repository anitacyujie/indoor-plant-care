"""Pot endpoints.

POST /pots creates one or many pots in one transaction. A phone can lose the
response after the server committed, so each request carries an id: sending
the same id and names again returns the pots created the first time instead
of creating them twice. The same id with other names is a conflict.
"""

import hashlib
import json

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.care import service as care
from app.care.models import CareEvent
from app.core.api import SessionDep, get_or_404
from app.pots.models import Pot, PotCreation
from app.pots.schemas import PotRead, PotsCreate

router = APIRouter(prefix="/pots", tags=["pots"])


def fingerprint(names: list[str]) -> str:
    return hashlib.sha256(json.dumps(names, ensure_ascii=False).encode()).hexdigest()


def to_read(pot: Pot, watered=None) -> PotRead:
    return PotRead(id=pot.id, name=pot.name, version=pot.version, last_watered_at=watered)


def replay(session: SessionDep, earlier_creation: PotCreation, sent_fingerprint: str) -> list[PotRead]:
    """The pots an earlier request created, if it sent the same names."""
    if earlier_creation.fingerprint != sent_fingerprint:
        raise HTTPException(status.HTTP_409_CONFLICT, "Request ID already used for other names")
    rows = session.execute(select(Pot, care.last_watered())
                           .where(Pot.request_id == earlier_creation.request_id).order_by(Pot.id))
    return [to_read(pot, watered) for pot, watered in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_pots(data: PotsCreate, session: SessionDep) -> list[PotRead]:
    request_id, sent_fingerprint = str(data.request_id), fingerprint(data.names)
    earlier_creation = session.get(PotCreation, request_id)
    if earlier_creation is not None:
        return replay(session, earlier_creation, sent_fingerprint)

    pots = [Pot(name=name) for name in data.names]
    session.add(PotCreation(request_id=request_id, fingerprint=sent_fingerprint, pots=pots))
    try:
        session.commit()
    except IntegrityError as error:
        # The same request, resent, committed after our lookup: answer as a replay.
        if "pot_creations.request_id" not in str(error.orig):
            raise
        session.rollback()
        winner = session.get(PotCreation, request_id)
        if winner is None:
            raise
        return replay(session, winner, sent_fingerprint)
    return [to_read(pot) for pot in pots]


@router.get("")
def list_pots(session: SessionDep) -> list[PotRead]:
    # Creation order: a pasted list keeps the order the grower walks in.
    rows = session.execute(select(Pot, care.last_watered()).order_by(Pot.id))
    return [to_read(pot, watered) for pot, watered in rows]


@router.post("/{pot_id}/water", status_code=201)
def water(pot_id: int, data: care.Water, session: SessionDep) -> care.EventRead:
    try:
        return care.record(session, get_or_404(session, Pot, pot_id, "Pot"), data)
    except care.StalePot:
        raise HTTPException(409, {"current": summary(session, pot_id).model_dump(mode="json")})


def summary(session: SessionDep, pot_id: int) -> PotRead:
    pot, watered = session.execute(select(Pot, care.last_watered()).where(Pot.id == pot_id)).one()
    return to_read(pot, watered)


@router.post("/{pot_id}/undo/{operation_id}")
def undo(pot_id: int, operation_id: str, session: SessionDep) -> PotRead:
    care.undo(session, pot_id, operation_id)
    return summary(session, pot_id)


@router.get("/{pot_id}/history")
def history(pot_id: int, session: SessionDep) -> list[care.EventRead]:
    get_or_404(session, Pot, pot_id, "Pot")
    events = care.effective_events().where(CareEvent.pot_id == pot_id).order_by(
        CareEvent.occurred_at.desc(), CareEvent.id.desc())
    return [care.read_event(event, operation) for event, operation in session.execute(events)]
