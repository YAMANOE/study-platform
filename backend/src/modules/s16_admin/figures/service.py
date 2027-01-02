"""Counting the figures of a day. Every module counts its own rows; nothing here reads another module's tables."""

import uuid
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ....infrastructure.logging import get_logger
from ...s01_identity.consent.constants import JORDAN_TIME
from ...s01_identity.student.service import count_new_students, grades_of_real
from ...s08_practice import activity
from .definitions import DEFINITIONS, Figure
from .models import DailyFigure

logger = get_logger()

GRADES = (11, 12)
EVERYONE = "all"
WEEK = timedelta(days=7)
RETRIED = WEEK
"""How long a day that failed is tried again, after later days were counted."""

Counted = Mapping[uuid.UUID, int]
"""How many each student adds to a number."""


async def count_due(sessions: async_sessionmaker[AsyncSession], now: datetime) -> int:
    """Count every day that is over and was not finished, and today as far as it went. Answers how many days.

    Each day is a transaction of its own, and one that fails keeps none of the others back: it is logged, its figures
    stay not complete, and it is tried again for ``RETRIED``. A day missed while the worker was down is counted at the
    next run.
    """
    today = now.astimezone(JORDAN_TIME).date()
    async with sessions() as db:
        due = await _days_due(db, today)
    counted = 0
    for day in due:
        try:
            async with sessions() as db, db.begin():
                await count_day(db, day, now, over=day < today)
        except Exception:
            # No id of a student goes with it: the engine hides what was sent to the database.
            logger.exception(f"The figures of {day} were not counted")
        else:
            counted += 1

    if counted > 1:
        # Only after the days are counted: what is deleted can be counted no more.
        async with sessions() as db, db.begin():
            await activity.forget_old(db, today)

    return counted


async def _days_due(db: AsyncSession, today: date) -> list[date]:
    """Oldest first. The first day ever is yesterday: nothing was recorded before this was built."""
    found = await db.execute(
        select(DailyFigure.day, DailyFigure.complete).where(
            DailyFigure.figure == Figure.ACCOUNTS_NEW,
            DailyFigure.scope == EVERYONE,
            DailyFigure.definition_version == DEFINITIONS[Figure.ACCOUNTS_NEW].version,
        )
    )
    known = dict(found.tuples().all())
    complete = {day for day, over in known.items() if over}
    first = min(known, default=today - timedelta(days=1))
    last = max(complete, default=first)
    every = (first + timedelta(days=number) for number in range((today - first).days + 1))

    return [day for day in every if day not in complete and (day >= last or day >= today - RETRIED)]


async def count_day(db: AsyncSession, day: date, now: datetime, *, over: bool) -> None:
    """Count one day in the caller's transaction. Counting it again replaces what was there."""
    since = datetime.combine(day, time.min, JORDAN_TIME)
    new = await count_new_students(db, since, since + timedelta(days=1))
    rows = [
        _row(Figure.ACCOUNTS_NEW, scope, day, count, None, count, now, over)
        for scope, count in (
            (EVERYONE, sum(new.values())),
            *((f"grade={grade}", new.get(grade, 0)) for grade in GRADES),
        )
    ]

    active = await activity.active_on(db, day)
    grades = await grades_of_real(db, active)
    everyone = dict.fromkeys(active, 1)
    answering = {student_id: 1 for student_id, answered in active.items() if answered}
    rows += _rows(Figure.STUDENTS_ACTIVE, day, everyone, None, grades, now, over)
    rows += _rows(Figure.STUDENTS_ANSWERING, day, answering, everyone, grades, now, over)
    if over:
        await activity.settle_lessons(db, day)
        rows += await _lesson_rows(db, day, now)

    # The table and not the class, as in ``activity``: one statement for rows with and without a base.
    written = insert(DailyFigure.__table__)  # type: ignore[arg-type]
    names = ("top", "base", "students", "complete", "counted_at")
    await db.execute(
        written.on_conflict_do_update(
            index_elements=["figure", "scope", "definition_version", "day"],
            set_={name: written.excluded[name] for name in names},
        ),
        rows,
    )


async def _lesson_rows(db: AsyncSession, day: date, now: datetime) -> list[dict[str, object]]:
    started = await activity.lessons_started_on(db, day)
    completed = await activity.lessons_completed_on(db, day)
    # The lessons of a week ago have had their seven days now.
    ripe = day - WEEK
    week_old = await activity.lessons_started_on(db, ripe)
    grades = await grades_of_real(db, {one.student_id for one in (*started, *completed, *week_old)})
    in_time = [one for one in week_old if one.completed_on is not None and one.completed_on <= ripe + WEEK]

    def each(lessons: Iterable[activity.LessonDays]) -> Counted:
        return Counter(one.student_id for one in lessons)

    return [
        *_rows(Figure.LESSONS_STARTED, day, each(started), None, grades, now, True),
        *_rows(Figure.LESSONS_COMPLETED, day, each(completed), None, grades, now, True),
        *_rows(Figure.LESSONS_COMPLETED_IN_7_DAYS, ripe, each(in_time), each(week_old), grades, now, True),
    ]


def _rows(
    figure: Figure, day: date, top: Counted, base: Counted | None, grades: Mapping[uuid.UUID, int], now: datetime, over: bool
) -> list[dict[str, object]]:
    """A figure for everyone and for each grade, of real students alone: only they have a grade in ``grades``."""
    of: dict[str, Collection[uuid.UUID]] = defaultdict(list, {EVERYONE: grades.keys()})
    for grade in GRADES:
        of[f"grade={grade}"] = {student_id for student_id, theirs in grades.items() if theirs == grade}

    return [
        _row(
            figure,
            scope,
            day,
            sum(top.get(one, 0) for one in students),
            None if base is None else sum(base.get(one, 0) for one in students),
            sum(one in (top if base is None else base) for one in students),
            now,
            over,
        )
        for scope, students in of.items()
    ]


def _row(
    figure: Figure, scope: str, day: date, top: int, base: int | None, students: int, now: datetime, over: bool
) -> dict[str, object]:
    return {
        "figure": figure.value,
        "scope": scope,
        "definition_version": DEFINITIONS[figure].version,
        "day": day,
        "top": top,
        "base": base,
        "students": students,
        "complete": over,
        "counted_at": now,
    }
