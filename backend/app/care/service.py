"""Standalone watering. Each effective event currently counts as plain water."""

from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from pydantic import AwareDatetime, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.care.models import CareEvent, CareOperation
from app.core.columns import utc_now
from app.core.schemas import StrictModel
from app.pots.models import Pot


class Water(StrictModel):
    request_id: UUID
    occurred_at: AwareDatetime
    version: int = Field(ge=0, strict=True)


class EventRead(StrictModel):
    id: int
    operation_id: str
    pot_id: int
    occurred_at: datetime
    entered_at: datetime


def read_event(event: CareEvent, operation: CareOperation) -> EventRead:
    return EventRead(id=event.id, operation_id=event.operation_id, pot_id=event.pot_id,
                     occurred_at=event.occurred_at, entered_at=operation.entered_at)


def effective_events():
    return select(CareEvent, CareOperation).join(CareOperation).where(CareOperation.undone_at.is_(None))


def last_watered():
    return (effective_events().with_only_columns(func.max(CareEvent.occurred_at))
            .where(CareEvent.pot_id == Pot.id).scalar_subquery())


class StalePot(Exception):
    pass


def record(session: Session, pot: Pot, data: Water) -> EventRead:
    key = str(data.request_id)
    # Claim the key before checking versions, even for concurrent retries.
    claim = insert(CareOperation).values(request_id=key).on_conflict_do_nothing()
    operation = session.scalar(claim.returning(CareOperation))
    if operation is None:
        earlier, original = session.execute(
            select(CareEvent, CareOperation).join(CareOperation).where(CareEvent.operation_id == key)
        ).one()
        if (earlier.pot_id, earlier.expected_version, earlier.occurred_at) != (pot.id, data.version, data.occurred_at):
            raise HTTPException(409, "Request ID already used for different care")
        return read_event(earlier, original)
    changed = session.scalar(update(Pot).where(Pot.id == pot.id, Pot.version == data.version)
                             .values(version=Pot.version + 1).returning(Pot.id))
    if changed is None:
        session.rollback()
        raise StalePot
    event = CareEvent(operation_id=operation.request_id, pot_id=pot.id,
                      occurred_at=data.occurred_at, expected_version=data.version)
    session.add(event)
    session.commit()
    return read_event(event, operation)


def undo(session: Session, pot_id: int, operation_id: str) -> None:
    targets = session.scalars(select(CareEvent.pot_id).where(CareEvent.operation_id == operation_id)).all()
    if targets != [pot_id]:
        raise HTTPException(404, "Standalone watering not found")
    changed = session.scalar(update(CareOperation).where(
        CareOperation.request_id == operation_id, CareOperation.undone_at.is_(None)
    ).values(undone_at=utc_now()).returning(CareOperation.request_id))
    if changed is not None:
        session.execute(update(Pot).where(Pot.id == pot_id).values(version=Pot.version + 1))
    session.commit()
