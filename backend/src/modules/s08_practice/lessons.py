"""Where a student stopped in each book (D54), and what they did in a lesson (D120)."""

import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import ColumnElement, Select, func, or_, select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from ..common.operations import OperationResult, run_once
from ..s05_library.explanation import read_explanation, start_of_activity
from ..s05_library.service import list_activities, name_pages, require_page
from .activity import Act, record
from .ledger import LEDGER
from .models import ArchivedSheet, BookPlace, ExplanationPosition, HelpOpening, Sheet
from .schemas import ActivityWork, LessonWork, PlaceList, PlaceRead, PlaceWrite


async def list_places(db: AsyncSession, student_id: uuid.UUID) -> PlaceList:
    """The student's place in every book they opened, the last one read first."""
    return PlaceList(places=await _places(db, student_id))


async def _places(db: AsyncSession, student_id: uuid.UUID, book_id: str | None = None) -> list[PlaceRead]:
    wanted = select(BookPlace).where(BookPlace.student_id == student_id)
    if book_id is not None:
        wanted = wanted.where(BookPlace.book_id == book_id)
    rows = (
        await db.scalars(
            wanted.order_by(BookPlace.saved_at.desc(), BookPlace.book_id).execution_options(populate_existing=True)
        )
    ).all()
    names = await name_pages(db, [(row.book_id, row.pdf_page) for row in rows])

    return [
        PlaceRead(
            book_id=row.book_id,
            page=row.pdf_page,
            printed_page_number=name.printed_page_number,
            lesson_name=name.lesson_name,
            activity_id=row.activity_id,
            view=row.view,
            saved_at=row.saved_at,
        )
        for row in rows
        if (name := names.get((row.book_id, row.pdf_page))) is not None
    ]


async def save_place(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: PlaceWrite, *, consented: bool
) -> OperationResult:
    """The last place that arrives is the student's place in that book. The other book's place is not touched.

    Raises:
        BookNotFoundError: No such book.
        PageNotPreparedError: The book has no record for this page.
        ActivityNotFoundError: The page has no such example or question.
    """

    async def work() -> PlaceRead:
        await require_page(db, asked.book_id, asked.page)
        if asked.activity_id is not None:
            await start_of_activity(db, asked.activity_id)

        now = datetime.now(UTC)
        written = insert(BookPlace).values(
            student_id=student_id,
            book_id=asked.book_id,
            pdf_page=asked.page,
            activity_id=asked.activity_id,
            view=asked.view,
            saved_at=now,
        )
        await db.execute(
            written.on_conflict_do_update(
                index_elements=["student_id", "book_id"],
                set_={name: written.excluded[name] for name in ("pdf_page", "activity_id", "view", "saved_at")},
            )
        )
        await record(db, student_id, Act.PAGE_OPENED, asked.book_id, asked.page, now, consented=consented)

        return (await _places(db, student_id, asked.book_id))[0]

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="practice.place.save",
        body=asked,
        status_code=200,
        work=work,
    )


async def read_lesson_work(db: AsyncSession, student_id: uuid.UUID, book_id: str, first_page: int) -> LessonWork:
    """What the student opened and wrote on every activity of a lesson.

    It estimates no mastery: that comes from correcting the work (D120), which nothing does yet.

    Raises:
        BookNotFoundError: No such book.
        LessonNotFoundError: No lesson known here starts on that page.
    """
    activities = await list_activities(db, book_id, first_page)
    ids = [activity.activity_id for activity in activities]

    helped: dict[str, set[str]] = defaultdict(set)
    for row in await db.execute(
        select(HelpOpening.activity_id, HelpOpening.help).where(
            HelpOpening.student_id == student_id, HelpOpening.activity_id.in_(ids)
        )
    ):
        helped[row.activity_id].add(row.help)

    written = set(await db.scalars(_written_by(student_id).where(Sheet.activity_id.in_(ids))))
    watched = await _explanations(db, student_id, ids)

    return LessonWork(
        book_id=book_id,
        first_page=first_page,
        activities=[
            ActivityWork(
                **activity.model_dump(),
                explanation=watched.get(activity.activity_id),
                hints_opened=len(helped[activity.activity_id] & {"hint_1", "hint_2"}),
                solution_opened="solution" in helped[activity.activity_id],
                sheet_written=activity.activity_id in written,
            )
            for activity in activities
        ],
    )


def _written_by(student_id: uuid.UUID) -> Select[tuple[str]]:
    """The activities with work of the student's on their sheet, or on one put away."""
    return select(Sheet.activity_id).where(
        Sheet.student_id == student_id,
        or_(
            func.jsonb_array_length(Sheet.content["strokes"]) > 0,
            func.jsonb_array_length(Sheet.content["typed"]) > 0,
            # Only work is ever put away, never a clean sheet.
            select(ArchivedSheet.id).where(ArchivedSheet.sheet_id == Sheet.id).exists(),
        ),
    )


async def written_activities(db: AsyncSession, student_id: uuid.UUID) -> set[str]:
    """Every activity of any book the student wrote on."""
    return set(await db.scalars(_written_by(student_id)))


@dataclass(frozen=True)
class BookWork:
    """What a student did on the activities of one book, by activity id."""

    written: frozenset[str]
    hints: frozenset[str]
    solutions: frozenset[str]
    explained: frozenset[str]
    """An explanation was opened, to the end or not."""


async def read_book_work(db: AsyncSession, student_id: uuid.UUID, book_id: str) -> BookWork:
    """A question of the platform's bank is kept under an id of the book's pages too: the caller knows the book's own."""

    def in_book(column: InstrumentedAttribute[str]) -> ColumnElement[bool]:
        return column.startswith(f"{book_id}/", autoescape=True)

    written = await db.scalars(_written_by(student_id).where(in_book(Sheet.activity_id)))
    opened = await db.execute(
        select(HelpOpening.activity_id, HelpOpening.help).where(
            HelpOpening.student_id == student_id, in_book(HelpOpening.activity_id)
        )
    )
    openings = opened.tuples().all()
    explained = await db.scalars(
        select(ExplanationPosition.activity_id).where(
            ExplanationPosition.student_id == student_id, in_book(ExplanationPosition.activity_id)
        )
    )

    return BookWork(
        written=frozenset(written),
        hints=frozenset(activity_id for activity_id, what in openings if what != "solution"),
        solutions=frozenset(activity_id for activity_id, what in openings if what == "solution"),
        explained=frozenset(explained),
    )


async def _explanations(
    db: AsyncSession, student_id: uuid.UUID, activity_ids: list[str]
) -> dict[str, Literal["opened", "finished"]]:
    found = await db.scalars(
        select(ExplanationPosition).where(
            ExplanationPosition.student_id == student_id, ExplanationPosition.activity_id.in_(activity_ids)
        )
    )
    reached: dict[str, Literal["opened", "finished"]] = {}
    for position in found:
        now = await read_explanation(db, position.activity_id)
        finished = (
            now.version == position.explanation_version
            and now.duration_ms is not None
            and position.furthest_ms >= now.duration_ms
        )
        if finished or position.activity_id not in reached:
            reached[position.activity_id] = "finished" if finished else "opened"

    return reached


async def lessons_worked_through(
    db: AsyncSession, student_id: uuid.UUID, book_id: str, lessons: Collection[tuple[int, int]]
) -> set[int]:
    """The first pages of the lessons, of these, on whose every activity the student wrote or saw the whole explanation.

    Opened hints and solutions are no work. For the plan, which does not give such a lesson again.
    """
    touched = await db.scalars(
        union(
            *(
                select(table.activity_id).where(
                    table.student_id == student_id, table.activity_id.startswith(f"{book_id}/", autoescape=True)
                )
                for table in (Sheet, ExplanationPosition)
            )
        )
    )
    pages = {int(activity_id.split("/")[1][1:]) for activity_id in touched}
    through = set()
    for first, last in lessons:
        if not any(first <= page <= last for page in pages):
            continue
        work = (await read_lesson_work(db, student_id, book_id, first)).activities
        if work and all(one.sheet_written or one.explanation == "finished" for one in work):
            through.add(first)

    return through
