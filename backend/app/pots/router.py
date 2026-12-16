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

from app.core.api import SessionDep, commit_or_conflict
from app.pots.models import Pot, PotCreation
from app.pots.schemas import PotRead, PotsCreate

router = APIRouter(prefix="/pots", tags=["pots"])


def fingerprint(names: list[str]) -> str:
    return hashlib.sha256(json.dumps(names, ensure_ascii=False).encode()).hexdigest()


def to_read(pot: Pot) -> PotRead:
    # Care dates stay unknown until care can be recorded (T06).
    return PotRead(id=pot.id, name=pot.name)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_pots(data: PotsCreate, session: SessionDep) -> list[PotRead]:
    request_id, sent = str(data.request_id), fingerprint(data.names)
    earlier = session.get(PotCreation, request_id)
    if earlier is not None:
        if earlier.fingerprint != sent:
            raise HTTPException(status.HTTP_409_CONFLICT, "Request ID already used for other names")
        return [to_read(pot) for pot in earlier.pots]

    pots = [Pot(name=name) for name in data.names]
    session.add(PotCreation(request_id=request_id, fingerprint=sent, pots=pots))
    # Two identical requests racing past the lookup: the second hits the key.
    commit_or_conflict(session, "pot_creations.request_id", "Request ID already used")
    return [to_read(pot) for pot in pots]


@router.get("")
def list_pots(session: SessionDep) -> list[PotRead]:
    # Creation order: a pasted list keeps the order the grower walks in.
    return [to_read(pot) for pot in session.scalars(select(Pot).order_by(Pot.id))]
