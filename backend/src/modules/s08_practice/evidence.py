"""An opened hint or solution, or an attempt at a question of the bank, by its id (D200). Reads only.

The event names the opening and nobody else, so this answers whose it is. Opening help proves no weakness (D100).
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..s07_quality import question_gate
from ..s07_quality.question_rules import Use
from .models import BankAttempt, HelpOpening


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


@dataclass(frozen=True)
class PracticeEvidence:
    """What an attempt at a question of the bank shows, for the receiver of ``PracticeScored``."""

    attempt_id: uuid.UUID
    version: int
    student_id: uuid.UUID
    activity_id: str
    question_id: str
    first_correct: bool
    first_independent: bool
    """No hint was open at the first answer."""
    solved_at: datetime | None
    solved_independent: bool | None
    counts_toward_mastery: bool
    """False for a question whose answer can be guessed or that is no longer in use. Its result is then no evidence."""


async def read_practice(db: AsyncSession, attempt_id: uuid.UUID) -> PracticeEvidence | None:
    """``None`` when there is no such attempt, or it has no answer."""
    row = await db.get(BankAttempt, attempt_id, populate_existing=True)
    if row is None or row.first_correct is None:
        return None
    counts = await question_gate.read_usable(db, Use.MASTERY, row.question_id, row.question_version) is not None

    return PracticeEvidence(
        attempt_id=row.id,
        version=row.version,
        student_id=row.student_id,
        activity_id=row.activity_id,
        question_id=row.question_id,
        first_correct=row.first_correct,
        first_independent=row.first_with_hints == 0,
        solved_at=row.solved_at,
        solved_independent=None if row.solved_with_hints is None else row.solved_with_hints == 0,
        counts_toward_mastery=counts,
    )


async def solutions_opened(db: AsyncSession, student_id: uuid.UUID, activity_ids: Collection[str]) -> set[str]:
    """Which of these questions' solutions the student had shown. For the assistant, which gives no other (D96, D137)."""
    found = await db.scalars(
        select(HelpOpening.activity_id).where(
            HelpOpening.student_id == student_id, HelpOpening.help == "solution", HelpOpening.activity_id.in_(activity_ids)
        )
    )

    return set(found)


async def practised_lesson(db: AsyncSession, attempt_id: uuid.UUID) -> tuple[uuid.UUID, str, int, datetime] | None:
    """Who answered a question of the bank, the lesson it is of, and when. For the plan. ``None`` when nothing was answered."""
    found = await db.execute(
        select(BankAttempt.student_id, BankAttempt.book_id, BankAttempt.lesson_first_page, BankAttempt.touched_at).where(
            BankAttempt.id == attempt_id, BankAttempt.first_correct.is_not(None)
        )
    )
    row = found.one_or_none()

    return (row.student_id, row.book_id, row.lesson_first_page, row.touched_at) if row is not None else None
