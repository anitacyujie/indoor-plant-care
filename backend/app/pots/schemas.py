"""Pot schemas: create many pots by name, read one pot with its care dates."""

import os
from datetime import datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import Field, StringConstraints

from app.core.config import DEFAULT_TIMEZONE
from app.core.schemas import StrictModel

MAX_NAME_LENGTH = 30
MAX_POTS_PER_REQUEST = 200
# The code points strip_whitespace removes (Unicode White_Space). The database
# CHECK and the mobile page's SPACE pattern trim the same set; keep all three equal.
WHITESPACE_CODE_POINTS = (
    0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0x85, 0xA0, 0x1680, *range(0x2000, 0x200B),
    0x2028, 0x2029, 0x202F, 0x205F, 0x3000,
)

# Short enough for one line on a phone. Python and SQLite both count characters
# (code points), so 30 Chinese characters fit like 30 letters.
PotName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_NAME_LENGTH)]


class PotsCreate(StrictModel):
    """Names of the pots to create in one request."""

    request_id: UUID
    names: Annotated[list[PotName], Field(min_length=1, max_length=MAX_POTS_PER_REQUEST)]


class PotRead(StrictModel):
    id: int
    name: str
    last_watered_at: datetime | None = None
    last_fed_at: datetime | None = None
    last_supplemented_at: datetime | None = None
    version: int
    timezone: str = Field(default_factory=lambda: ZoneInfo(
        os.environ.get("WORKSPACE_TIMEZONE", DEFAULT_TIMEZONE)
    ).key)
