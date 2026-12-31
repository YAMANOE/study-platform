"""An opened hint or solution by its id, for the receiver of ``HelpOpened`` (D200). Reads only.

The event names the opening and nobody else, so this answers whose it is. Opening help proves no weakness (D100).
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import HelpOpening


@dataclass(frozen=True)
class HelpEvidence:
    opening_id: uuid.UUID
    student_id: uuid.UUID
    activity_id: str
    help: str
    """``hint_1``, ``hint_2`` or ``solution``."""
    opened_at: datetime


async def read_evidence(db: AsyncSession, opening_id: uuid.UUID) -> HelpEvidence | None:
    """``None`` when there is no such opening."""
    found = await db.execute(
        select(HelpOpening.id, HelpOpening.student_id, HelpOpening.activity_id, HelpOpening.help, HelpOpening.opened_at).where(
            HelpOpening.id == opening_id
        )
    )
    row = found.one_or_none()

    return HelpEvidence(*row) if row is not None else None


async def solutions_opened(db: AsyncSession, student_id: uuid.UUID, activity_ids: Collection[str]) -> set[str]:
    """Which of these questions' solutions the student had shown. For the assistant, which gives no other (D96, D137)."""
    found = await db.scalars(
        select(HelpOpening.activity_id).where(
            HelpOpening.student_id == student_id, HelpOpening.help == "solution", HelpOpening.activity_id.in_(activity_ids)
        )
    )

    return set(found)
