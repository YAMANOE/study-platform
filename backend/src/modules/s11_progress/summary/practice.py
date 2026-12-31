"""«إجاباتك»: first answers to questions of the bank (S08) and answers of exams handed in, over days, subjects and lessons."""

import uuid
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import TypeVar

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...s05_library.service import list_books
from ...s08_practice.answers import first_answer_at, list_answers
from ...s08_practice.bank import can_give
from ...s09_exams.evidence import lessons_asked
from ..models import Evidence, ExamRecord
from ..planner.constants import JORDAN
from ..record import Lessons
from .days import Days
from .schemas import (
    AnswerCount,
    AnswerPeriod,
    AnswersOfDays,
    DayAnswers,
    LessonAnswerCount,
    PracticeDetail,
    PracticeOnHome,
    SubjectAnswers,
    WrongLesson,
)

K = TypeVar("K", bound=Hashable)
Place = tuple[str, int]
"""A book, and the first page of a lesson in it."""

WEEKS = 8
MOST_WRONG = 5


@dataclass(frozen=True)
class Answered:
    """On one day, of one lesson or of an exam's questions that name none."""

    day: date
    subject: str | None
    place: Place | None
    count: AnswerCount


def add_up(found: Iterable[Answered]) -> AnswerCount:
    total = AnswerCount()
    for one in found:
        for name in AnswerCount.model_fields:
            setattr(total, name, getattr(total, name) + getattr(one.count, name))

    return total


def _of(found: Iterable[Answered], days: Days) -> AnswersOfDays:
    count = add_up(one for one in found if days.first <= one.day <= days.last)

    return AnswersOfDays(first=days.first, last=days.last, **count.model_dump())


def _by(found: Iterable[Answered], key: Callable[[Answered], K]) -> dict[K, list[Answered]]:
    groups: dict[K, list[Answered]] = {}
    for one in found:
        groups.setdefault(key(one), []).append(one)

    return groups


def period_of(found: Sequence[Answered], days: Days, step: int, began_on: date) -> AnswerPeriod:
    whole = _of(found, days)
    previous = _of(found, days.before()) if began_on < days.first else None

    return AnswerPeriod(
        **whole.model_dump(),
        points=[_of(found, one) for one in days.stretches(step)],
        previous=previous,
        change=whole.right - previous.right if previous is not None else None,
    )


async def _in_practice(db: AsyncSession, student_id: uuid.UUID, days: Days, titles: Mapping[str, str]) -> list[Answered]:
    return [
        Answered(
            day=one.day,
            subject=titles.get(one.book_id),
            place=(one.book_id, one.lesson_first_page),
            count=AnswerCount(
                right=one.right,
                alone=one.right - one.with_help,
                with_help=one.with_help,
                wrong=one.wrong,
                solution_opened=one.solution_opened,
                solved_later=one.solved_later,
            ),
        )
        for one in await list_answers(db, student_id, *days.span, JORDAN.key)
    ]


async def _in_exams(db: AsyncSession, student_id: uuid.UUID, days: Days, titles: Mapping[str, str]) -> list[Answered]:
    """No help opens in an exam, so each right one was answered alone (D131). A question left blank is no answer."""
    since, until = days.span
    rows = await db.execute(
        select(Evidence.question_id, Evidence.outcome, ExamRecord)
        .join(ExamRecord, ExamRecord.attempt_id == Evidence.attempt_id)
        .where(
            ExamRecord.student_id == student_id,
            ExamRecord.submitted_at >= since,
            ExamRecord.submitted_at < until,
            Evidence.outcome != "blank",
        )
        .order_by(ExamRecord.submitted_at, ExamRecord.attempt_id, Evidence.position)
        .execution_options(populate_existing=True)
    )
    answers = rows.tuples().all()
    asked = await lessons_asked(db, {exam.attempt_id for _, _, exam in answers})

    found = []
    for question_id, outcome, exam in answers:
        named = asked.get(exam.attempt_id, {}).get(question_id)
        place = (named.book_id, named.first_page) if named is not None else exam_lesson(exam)
        right, wrong = int(outcome == "correct"), int(outcome == "wrong")
        count = AnswerCount(right=right, alone=right, wrong=wrong, right_in_exams=right, wrong_in_exams=wrong)
        subject = titles.get(place[0], exam.subject) if place is not None else exam.subject
        found.append(Answered(exam.submitted_at.astimezone(JORDAN).date(), subject, place, count))

    return found


def exam_lesson(exam: ExamRecord) -> Place | None:
    """The exam of a lesson asks about that lesson, whether each question says so or not."""
    if exam.lesson_book_id is None or exam.lesson_first_page is None:
        return None

    return exam.lesson_book_id, exam.lesson_first_page


async def _answers(db: AsyncSession, student_id: uuid.UUID, days: Days) -> list[Answered]:
    titles = {book.id: book.title for book in (await list_books(db)).books}

    return [*await _in_practice(db, student_id, days, titles), *await _in_exams(db, student_id, days, titles)]


async def _began_on(db: AsyncSession, student_id: uuid.UUID) -> date | None:
    in_exams = await db.scalar(
        select(func.min(ExamRecord.submitted_at)).where(
            ExamRecord.student_id == student_id,
            select(Evidence.attempt_id)
            .where(Evidence.attempt_id == ExamRecord.attempt_id, Evidence.outcome != "blank")
            .exists(),
        )
    )
    began = [one for one in (await first_answer_at(db, student_id), in_exams) if one is not None]

    return min(began).astimezone(JORDAN).date() if began else None


async def on_home(db: AsyncSession, student_id: uuid.UUID, today: date) -> PracticeOnHome | None:
    began_on = await _began_on(db, student_id)
    if began_on is None:
        return None
    week, weeks = Days.ending(today, 7), Days.ending(today, 7 * WEEKS)
    found = await _answers(db, student_id, Days(weeks.before().first, today))

    return PracticeOnHome(days=period_of(found, week, 1, began_on), weeks=period_of(found, weeks, 7, began_on))


async def read_detail(
    db: AsyncSession, student_id: uuid.UUID, days: Days, subject: str | None, page: int, items_per_page: int
) -> PracticeDetail:
    began_on = await _began_on(db, student_id)
    everything = await _answers(db, student_id, days) if began_on is not None else []
    subjects = _by(everything, lambda one: one.subject)
    found = everything if subject is None else subjects.get(subject, [])
    lessons = Lessons(db)

    async def of_lesson(some: list[Answered]) -> LessonAnswerCount:
        book_id, first_page = some[0].place or (None, None)
        return LessonAnswerCount(
            subject=some[0].subject,
            book_id=book_id,
            first_page=first_page,
            lesson=await lessons.starting_on(book_id, first_page),
            **add_up(some).model_dump(),
        )

    in_lessons = [await of_lesson(some) for place, some in _by(found, lambda one: one.place).items() if place is not None]
    most_wrong = sorted(
        (one for one in in_lessons if one.wrong), key=lambda one: (-one.wrong, one.book_id or "", one.first_page or 0)
    )
    # What an exam names no lesson for comes last in its day.
    rows = sorted(
        _by(found, lambda one: (one.day, one.subject, one.place)).items(),
        key=lambda row: (-row[0][0].toordinal(), row[0][2] is None, row[0][2] or ("", 0), row[0][1] or ""),
    )
    start = (page - 1) * items_per_page

    return PracticeDetail(
        first=days.first,
        last=days.last,
        began_on=began_on,
        count=add_up(found),
        days=[_of(found, Days(day, day)) for day in days] if began_on is not None else [],
        subjects=[SubjectAnswers(subject=title, **add_up(some).model_dump()) for title, some in subjects.items()],
        most_wrong=[
            WrongLesson(
                **one.model_dump(),
                can_practise=one.lesson is not None
                and await can_give(db, student_id, one.lesson.book_id, one.lesson.first_page),
            )
            for one in most_wrong[:MOST_WRONG]
        ],
        rows=[
            DayAnswers(day=day, **(await of_lesson(some)).model_dump())
            for (day, _, _), some in rows[start : start + items_per_page]
        ],
        total=len(rows),
        page=page,
        items_per_page=items_per_page,
        has_more=start + items_per_page < len(rows),
    )
