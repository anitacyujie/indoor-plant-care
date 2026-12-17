"""Pot tables."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.columns import UtcDateTime, utc_now
from app.core.database import Base
from app.pots.schemas import MAX_NAME_LENGTH, WHITESPACE_CODE_POINTS

# SQLite text holding every character the API trims, written by code point.
WHITESPACE = f"char({', '.join(str(point) for point in WHITESPACE_CODE_POINTS)})"


class PotCreation(Base):
    """One request that created pots, kept so a retried request is recognized.

    The fingerprint identifies the names sent, so reusing a request id with
    other names is a conflict rather than a replay.
    """

    __tablename__ = "pot_creations"

    request_id: Mapped[str] = mapped_column(primary_key=True)
    fingerprint: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    # Also tells SQLAlchemy to insert this row before its pots.
    pots: Mapped[list["Pot"]] = relationship(order_by=lambda: Pot.id)


class Pot(Base):
    """One independently cared-for pot. Names may repeat; the id tells pots apart."""

    __tablename__ = "pots"
    __table_args__ = (
        # trim(name) alone removes only spaces; trim with WHITESPACE matches the API.
        CheckConstraint(
            f"length(name) BETWEEN 1 AND {MAX_NAME_LENGTH} AND name = trim(name, {WHITESPACE})",
            # The name is in the migration; rename it there too if MAX_NAME_LENGTH changes.
            name="pot_name_trimmed_1_to_30",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    request_id: Mapped[str] = mapped_column(ForeignKey("pot_creations.request_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    version: Mapped[int] = mapped_column(server_default="0")
