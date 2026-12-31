"""How many questions of the bank a student got right and wrong, by day and lesson. For S11. Reads only.

The first answer decides, on the day it was given (D241): each time a question was given counts once. A question of a book
is not here: nothing corrects what is written on its sheet, so nobody knows whether it is right.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import DateTime, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import BankAttempt, HelpOpening


@dataclass(frozen=True)
class LessonAnswers:
    """Of one lesson on one day."""

    day: date
    book_id: str
    lesson_first_page: int
    right: int
    with_help: int
    """Of the right ones: a hint was open, or the solution had been shown the time before."""
    wrong: int
    solution_opened: int
    """Of the wrong ones: the student had the solution shown afterwards."""
    solved_later: int
    """Of the wrong ones: another try was right."""


async def list_answers(
    db: AsyncSession, student_id: uuid.UUID, since: datetime, until: datetime, zone: str
) -> list[LessonAnswers]:
    """By the days of ``zone``, from ``since`` up to, not including, ``until``. In the order of days, books and lessons."""
    shown_before = (
        select(HelpOpening.id)
        .where(
            HelpOpening.student_id == BankAttempt.student_id,
            HelpOpening.activity_id == BankAttempt.activity_id,
            HelpOpening.help == "solution",
            HelpOpening.opened_at < BankAttempt.first_answered_at,
        )
        .exists()
    )
    lesson = (
        func.date(func.timezone(zone, BankAttempt.first_answered_at, type_=DateTime)),
        BankAttempt.book_id,
        BankAttempt.lesson_first_page,
    )
    right, wrong = BankAttempt.first_correct.is_(True), BankAttempt.first_correct.is_(False)
    found = await db.execute(
        select(
            *lesson,
            func.count().filter(right),
            func.count().filter(right, (BankAttempt.first_with_hints > 0) | shown_before),
            func.count().filter(wrong),
            func.count().filter(wrong, BankAttempt.solution_opened_at.is_not(None)),
            func.count().filter(wrong, BankAttempt.solved_at.is_not(None)),
        )
        .where(
            BankAttempt.student_id == student_id,
            BankAttempt.first_answered_at >= since,
            BankAttempt.first_answered_at < until,
        )
        .group_by(*lesson)
        .order_by(*lesson)
    )

    return [LessonAnswers(*row) for row in found.tuples()]


async def first_answer_at(db: AsyncSession, student_id: uuid.UUID) -> datetime | None:
    """When the student first answered a question of the bank. ``None``: never."""
    found: datetime | None = await db.scalar(
        select(func.min(BankAttempt.first_answered_at)).where(BankAttempt.student_id == student_id)
    )

    return found


async def practised_lessons(db: AsyncSession, student_id: uuid.UUID, book_id: str) -> set[int]:
    """The first pages of the lessons of a book whose questions of the bank the student answered."""
    return set(
        await db.scalars(
            select(BankAttempt.lesson_first_page).where(
                BankAttempt.student_id == student_id, BankAttempt.book_id == book_id, BankAttempt.first_option.is_not(None)
            )
        )
    )
