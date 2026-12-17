"""The workspace database owns the request key and preserves undone operations."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import UtcDateTime, utc_now
from app.core.database import Base


class CareOperation(Base):
    __tablename__ = "care_operations"

    request_id: Mapped[str] = mapped_column(primary_key=True)
    entered_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    undone_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class CareEvent(Base):
    __tablename__ = "care_events"
    __table_args__ = (
        UniqueConstraint("operation_id", "pot_id"),
        CheckConstraint("expected_version >= 0", name="nonnegative_expected_version"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("care_operations.request_id"))
    pot_id: Mapped[int] = mapped_column(ForeignKey("pots.id"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime)
    expected_version: Mapped[int]
