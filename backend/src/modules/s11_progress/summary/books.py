"""«موادي» and «أين وصلت في كتبك»: each book of the student, and one of them lesson by lesson."""

import uuid
from collections.abc import Collection, Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from ...s05_library.exceptions import BookNotFoundError
from ...s05_library.schemas import BookRead, LessonActivity
from ...s05_library.service import LessonActivities, list_book_activities, list_books, list_pages
from ...s08_practice.answers import practised_lessons
from ...s08_practice.lessons import (
    lessons_worked_through,
    list_places,
    read_book_work,
    written_activities,
)
from ...s08_practice.schemas import PlaceRead
from ..record import Lessons
from ..schemas import LessonPlace
from .schemas import (
    ActivityName,
    BookDetail,
    BookOnHome,
    BookPosition,
    BookSummary,
    BookSummaryList,
    LessonProgress,
    Stopped,
)

Covers = Mapping[str, str]
"""The address of each cover there is, by book."""


def _on_home(book: BookRead, place: PlaceRead | None) -> BookOnHome:
    return BookOnHome(
        book_id=book.id,
        subject=book.title,
        kind=book.kind,
        grade=book.grade,
        semester=book.semester,
        page_count=book.page_count,
        place=_position(book, place) if place is not None else None,
    )


def _position(book: BookRead, place: PlaceRead) -> BookPosition:
    return BookPosition(
        page=place.page,
        printed_page_number=place.printed_page_number,
        share=round(place.page / book.page_count, 3),
        saved_at=place.saved_at,
    )


def _questions(activities: Collection[LessonActivity]) -> set[str]:
    return {one.activity_id for one in activities if one.kind == "question"}


async def _summary(
    db: AsyncSession, book: BookRead, place: PlaceRead | None, covers: Covers, written: Collection[str]
) -> BookSummary:
    questions = {name for one in await list_book_activities(db, book.id) for name in _questions(one.activities)}

    return BookSummary(
        **_on_home(book, place).model_dump(),
        cover_url=covers.get(book.id),
        questions=len(questions),
        written=len(questions.intersection(written)),
    )


async def _places(db: AsyncSession, student_id: uuid.UUID) -> dict[str, PlaceRead]:
    """The last book read first."""
    return {place.book_id: place for place in (await list_places(db, student_id)).places}


async def read_books(db: AsyncSession, student_id: uuid.UUID, grade: int, covers: Covers) -> BookSummaryList:
    places = await _places(db, student_id)
    written = await written_activities(db, student_id)

    return BookSummaryList(
        books=[
            await _summary(db, book, places.get(book.id), covers, written)
            for book in (await list_books(db)).books
            if book.grade == grade
        ]
    )


async def on_home(db: AsyncSession, student_id: uuid.UUID, grade: int) -> tuple[list[BookOnHome], Stopped | None]:
    books = {book.id: book for book in (await list_books(db)).books}
    places = await _places(db, student_id)
    opened = [book_id for book_id in places if book_id in books]
    others = [book_id for book_id, book in books.items() if book.grade == grade and book_id not in places]
    stopped = await _stopped(db, books[opened[0]], places[opened[0]]) if opened else None

    return [_on_home(books[book_id], places.get(book_id)) for book_id in (*opened, *others)], stopped


async def _stopped(db: AsyncSession, book: BookRead, place: PlaceRead) -> Stopped:
    activity = None
    if place.activity_id is not None:
        listed = (one for lesson in await list_book_activities(db, book.id) for one in lesson.activities)
        found = next((one for one in listed if one.activity_id == place.activity_id), None)
        if found is not None:
            activity = ActivityName(**found.model_dump(include=set(ActivityName.model_fields)))

    return Stopped(
        **_on_home(book, None).model_dump(exclude={"place"}),
        place=_position(book, place),
        lesson=await Lessons(db).around(book.id, place.page),
        activity=activity,
        view=place.view,
    )


async def read_book(db: AsyncSession, student_id: uuid.UUID, book_id: str, covers: Covers) -> BookDetail:
    """
    Raises:
        BookNotFoundError: No such book.
    """
    book = next((one for one in (await list_books(db)).books if one.id == book_id), None)
    if book is None:
        raise BookNotFoundError(f"no book {book_id}")
    listed = await list_book_activities(db, book_id)
    work = await read_book_work(db, student_id, book_id)
    place = (await _places(db, student_id)).get(book_id)
    spans = [(one.lesson.first_page, one.lesson.last_page) for one in listed]
    through = await lessons_worked_through(db, student_id, book_id, spans)
    practised = await practised_lessons(db, student_id, book_id)
    printed = {one.page: one.printed_page_number for one in (await list_pages(db, book_id)).pages}

    def read(one: LessonActivities) -> LessonProgress:
        first_page, activities = one.lesson.first_page, {activity.activity_id for activity in one.activities}
        touched = activities & (work.written | work.hints | work.solutions | work.explained)
        questions = _questions(one.activities)

        return LessonProgress(
            book_id=book_id,
            **one.lesson.model_dump(include=set(LessonPlace.model_fields) - {"book_id"}),
            last_page=one.lesson.last_page,
            printed_page_number=printed.get(first_page),
            state="done" if first_page in through else "in_progress" if touched or first_page in practised else "not_started",
            questions=len(questions),
            written=len(questions & work.written),
            hints=len(questions & work.hints),
            solutions=len(questions & work.solutions),
        )

    summary = await _summary(db, book, place, covers, work.written)

    return BookDetail(**summary.model_dump(), lessons=[read(one) for one in listed])
