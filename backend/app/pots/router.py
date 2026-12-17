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

from app.core.api import SessionDep
from app.pots.models import Pot, PotCreation
from app.pots.schemas import PotRead, PotsCreate

router = APIRouter(prefix="/pots", tags=["pots"])


def fingerprint(names: list[str]) -> str:
    return hashlib.sha256(json.dumps(names, ensure_ascii=False).encode()).hexdigest()


def to_read(pot: Pot) -> PotRead:
    # Care dates stay unknown until care can be recorded (T06).
    return PotRead(id=pot.id, name=pot.name)


def replay(earlier_creation: PotCreation, sent_fingerprint: str) -> list[PotRead]:
    """The pots an earlier request created, if it sent the same names."""
    if earlier_creation.fingerprint != sent_fingerprint:
        raise HTTPException(status.HTTP_409_CONFLICT, "Request ID already used for other names")
    return [to_read(pot) for pot in earlier_creation.pots]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_pots(data: PotsCreate, session: SessionDep) -> list[PotRead]:
    request_id, sent_fingerprint = str(data.request_id), fingerprint(data.names)
    earlier_creation = session.get(PotCreation, request_id)
    if earlier_creation is not None:
        return replay(earlier_creation, sent_fingerprint)

    pots = [Pot(name=name) for name in data.names]
    session.add(PotCreation(request_id=request_id, fingerprint=sent_fingerprint, pots=pots))
    try:
        session.commit()
    except IntegrityError as error:
        # The same request, resent, committed after our lookup: answer as a replay.
        if "pot_creations.request_id" not in str(error.orig):
            raise
        session.rollback()
        return replay(session.get(PotCreation, request_id), sent_fingerprint)
    return [to_read(pot) for pot in pots]


@router.get("")
def list_pots(session: SessionDep) -> list[PotRead]:
    # Creation order: a pasted list keeps the order the grower walks in.
    return [to_read(pot) for pot in session.scalars(select(Pot).order_by(Pot.id))]
