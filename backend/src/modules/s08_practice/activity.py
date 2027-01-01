"""The record of study acts: that a student did something on a page on a day, and nothing of what they wrote.

``record`` is the only way in. The saved place and the saved explanation keep the last position alone, so without this no
one can say later who studied when.
"""

import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from sqlalchemy import ARRAY, ColumnElement, Uuid, any_, delete, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.config.settings import settings
from ..s01_identity.consent.constants import JORDAN_TIME
from ..s01_identity.consent.service import withdrawn_among
from ..s05_library.service import list_lessons, list_pages
from .models import StudentActivity, StudentLesson

LESSON_RULE = 1
"""The version of what started and completed mean, kept on every row. Raise it with every change to ``_progress_in``.

A PROPOSAL until the owner decides, because the documents give no rule. Started: the first act on a page of the lesson.
Completed: every prepared page of it was opened, and one question of it was answered. An answer is one to a question of
the platform's bank, or work saved on the sheet of a question of the book, which nobody corrects. A lesson with no
prepared page is never completed.
"""


class Act(StrEnum):
    PAGE_OPENED = "page_opened"
    EXPLANATION_WATCHED = "explanation_watched"
    SHEET_SAVED = "sheet_saved"
    QUESTION_ANSWERED = "question_answered"


ANSWERS = (Act.QUESTION_ANSWERED, Act.SHEET_SAVED)


async def record(
    db: AsyncSession, student_id: uuid.UUID, act: Act, book_id: str, pdf_page: int, at: datetime, *, consented: bool
) -> None:
    """Note the act in the caller's transaction, once a day for each page. Without consent nothing is noted (D246)."""
    if not consented:
        return

    await db.execute(
        insert(StudentActivity)
        .values(
            student_id=student_id,
            book_id=book_id,
            pdf_page=pdf_page,
            act=act.value,
            day=at.astimezone(JORDAN_TIME).date(),
        )
        .on_conflict_do_nothing()
    )


async def record_on(
    db: AsyncSession, student_id: uuid.UUID, act: Act, activity_id: str, at: datetime, *, consented: bool
) -> None:
    """``record``, on the page the activity starts on."""
    book_id, sheet, _ = activity_id.split("/")
    await record(db, student_id, act, book_id, int(sheet[1:]), at, consented=consented)


# --- for the daily figures of S16 -------------------------------------------------------------------------------------


async def active_on(db: AsyncSession, day: date) -> dict[uuid.UUID, bool]:
    """Who did anything that day, and whether they answered a question."""
    found = await db.execute(
        select(StudentActivity.student_id, func.bool_or(StudentActivity.act.in_(ANSWERS)))
        .where(StudentActivity.day == day)
        .group_by(StudentActivity.student_id)
    )

    return dict(found.tuples().all())


@dataclass(frozen=True)
class LessonDays:
    student_id: uuid.UUID
    started_on: date
    completed_on: date | None


async def lessons_started_on(db: AsyncSession, day: date) -> list[LessonDays]:
    return await _lessons(db, StudentLesson.started_on == day)


async def lessons_completed_on(db: AsyncSession, day: date) -> list[LessonDays]:
    return await _lessons(db, StudentLesson.completed_on == day)


async def _lessons(db: AsyncSession, that: ColumnElement[bool]) -> list[LessonDays]:
    found = await db.execute(
        select(StudentLesson.student_id, StudentLesson.started_on, StudentLesson.completed_on).where(
            StudentLesson.rule_version == LESSON_RULE, that
        )
    )

    return [LessonDays(*row) for row in found.tuples()]


# --- once a day -------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Lesson:
    first_page: int
    last_page: int
    prepared: frozenset[int]


async def settle_lessons(db: AsyncSession, day: date) -> None:
    """Work out what was started and completed by the end of ``day``, for whoever studied on it. Running it again changes
    nothing. A lesson that was completed stays so, when pages are added to it or its acts are deleted.

    Nothing more is written about a student whose consent was withdrawn meanwhile (D246).
    """
    studied = (
        await db.execute(
            select(StudentActivity.book_id, StudentActivity.student_id).where(StudentActivity.day == day).distinct()
        )
    ).all()
    withdrawn = await withdrawn_among(db, {row.student_id for row in studied})
    readers: dict[str, list[uuid.UUID]] = defaultdict(list)
    for book_id, student_id in studied:
        if student_id not in withdrawn:
            readers[book_id].append(student_id)

    for book_id, students in readers.items():
        prepared = {one.page for one in (await list_pages(db, book_id)).pages}
        lessons = [
            _Lesson(one.first_page, one.last_page, frozenset(prepared.intersection(range(one.first_page, one.last_page + 1))))
            for one in (await list_lessons(db, book_id)).lessons
        ]
        await _settle_book(db, book_id, lessons, students, day)


async def _settle_book(
    db: AsyncSession, book_id: str, lessons: Collection[_Lesson], students: Collection[uuid.UUID], day: date
) -> None:
    found = await db.execute(
        select(StudentActivity.student_id, StudentActivity.pdf_page, StudentActivity.act, func.min(StudentActivity.day))
        .where(
            StudentActivity.book_id == book_id,
            StudentActivity.student_id == any_(literal(list(students), ARRAY(Uuid))),
            StudentActivity.day <= day,
        )
        .group_by(StudentActivity.student_id, StudentActivity.pdf_page, StudentActivity.act)
    )
    acts: dict[uuid.UUID, dict[tuple[int, str], date]] = defaultdict(dict)
    for student_id, pdf_page, act, first_day in found.tuples():
        acts[student_id][pdf_page, act] = first_day

    rows = [
        {
            "student_id": student_id,
            "book_id": book_id,
            "first_page": lesson.first_page,
            "rule_version": LESSON_RULE,
            "started_on": days[0],
            "completed_on": days[1],
        }
        for student_id, done in acts.items()
        for lesson in lessons
        if (days := _progress_in(lesson, done)) is not None
    ]
    if not rows:
        return

    # The table and not the class: through the class, rows with a null and rows without go in separate small statements.
    written = insert(StudentLesson.__table__)  # type: ignore[arg-type]
    await db.execute(
        written.on_conflict_do_update(
            index_elements=["student_id", "book_id", "first_page", "rule_version"],
            set_={
                "started_on": func.least(StudentLesson.started_on, written.excluded.started_on),
                "completed_on": func.coalesce(StudentLesson.completed_on, written.excluded.completed_on),
            },
        ),
        rows,
    )


def _progress_in(lesson: _Lesson, done: Mapping[tuple[int, str], date]) -> tuple[date, date | None] | None:
    """The day the lesson was started and the day it was completed, as ``LESSON_RULE`` says."""
    here = {key: day for key, day in done.items() if lesson.first_page <= key[0] <= lesson.last_page}
    if not here:
        return None

    opened = {page: day for (page, act), day in here.items() if act == Act.PAGE_OPENED}
    answered = [day for (_, act), day in here.items() if act in ANSWERS]
    whole = bool(lesson.prepared) and opened.keys() >= lesson.prepared
    completed = max(*opened.values(), min(answered)) if whole and answered else None

    return min(here.values()), completed


async def forget_old(db: AsyncSession, today: date) -> int:
    """Delete the acts that are older than the setting, when the owner has switched that on. Answers how many."""
    if not settings.ACTIVITY_PURGE_ENABLED:
        return 0

    oldest_kept = today - timedelta(days=settings.ACTIVITY_RETENTION_DAYS)
    gone = await db.execute(delete(StudentActivity).where(StudentActivity.day < oldest_kept))

    return int(gone.rowcount)  # type: ignore[attr-defined]
