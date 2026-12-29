"""Reading the library: books, lessons and pages."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .constants import REVIEWED, UNREVIEWED, UNSETTLED
from .exceptions import BookNotFoundError, PageNotPreparedError
from .models import BookEdition, BookPage, QuestionSolution
from .schemas import (
    BookList,
    BookRead,
    ElementRead,
    LessonList,
    LessonRead,
    PageLesson,
    PageRead,
    RelationRead,
)

COMMON_FIELDS: Mapping[str, None] = dict.fromkeys(
    ("printed_label", "number", "step_number", "reason", "result", "label", "unresolved")
)
"""Sent on every element, null on the types whose record has no such field."""


@dataclass(frozen=True)
class StoredImage:
    file: str
    sha256: str


async def list_books(db: AsyncSession) -> BookList:
    """The books with at least one prepared page."""
    found = await db.execute(
        select(
            BookEdition,
            func.min(BookPage.pdf_page).label("first"),
            func.max(BookPage.pdf_page).label("last"),
            func.bool_and(BookPage.review_status == REVIEWED).label("reviewed"),
        )
        .join(BookPage, BookPage.book_id == BookEdition.id)
        .group_by(BookEdition.id)
        .order_by(BookEdition.grade, BookEdition.title, BookEdition.semester, BookEdition.kind, BookEdition.id)
    )

    return BookList(
        books=[
            BookRead(
                id=row.BookEdition.id,
                title=row.BookEdition.title,
                kind=row.BookEdition.kind,
                grade=row.BookEdition.grade,
                semester=row.BookEdition.semester,
                page_count=row.BookEdition.page_count,
                pages_available=(row.first, row.last),
                review_status=REVIEWED if row.reviewed else UNREVIEWED,
            )
            for row in found
        ]
    )


async def list_lessons(db: AsyncSession, book_id: str) -> LessonList:
    """The lessons the book's records name, in the order of their pages.

    Raises:
        BookNotFoundError: No such book.
    """
    await _require_book(db, book_id)
    found = await db.execute(
        select(BookPage.pdf_page, BookPage.record["sections"].label("sections"))
        .where(BookPage.book_id == book_id)
        .order_by(BookPage.pdf_page)
    )

    return LessonList(lessons=_lessons_of([(row.pdf_page, row.sections) for row in found]))


def _lessons_of(pages: Sequence[tuple[int, list[dict[str, Any]]]]) -> list[LessonRead]:
    """Gather what each page says about its lessons.

    A lesson's boundaries are the ones its records state; where none states one, the pages that carry the lesson
    are all that is known.
    """
    units: dict[str, dict[str, Any]] = {}
    lessons: dict[tuple[str | None, str | None, str | None], list[tuple[int, dict[str, Any]]]] = {}
    for pdf_page, sections in pages:
        for section in sections:
            if section["kind"] == "unit":
                # A lesson names its unit by number or by name.
                for key in (section["number"], section["name"]):
                    if key is not None:
                        units.setdefault(key, section)
            else:
                key_of_lesson = (section["parent"], section["number"], section["name"])
                lessons.setdefault(key_of_lesson, []).append((pdf_page, section))

    prepared_pages = {pdf_page for pdf_page, _ in pages}
    listed = []
    for (parent, number, name), mentions in lessons.items():
        first = min(section["starts_on_page"] or pdf_page for pdf_page, section in mentions)
        last = max(section["ends_on_page"] or pdf_page for pdf_page, section in mentions)
        unit = units.get(parent) if parent is not None else None
        listed.append(
            LessonRead(
                unit_number=unit["number"] if unit else parent,
                unit_name=unit["name"] if unit else None,
                lesson_number=number,
                lesson_name=name,
                first_page=first,
                last_page=last,
                prepared=prepared_pages.issuperset(range(first, last + 1)),
            )
        )

    return sorted(listed, key=lambda lesson: (lesson.first_page, lesson.last_page))


async def read_page(db: AsyncSession, book_id: str, pdf_page: int, image_url: str) -> PageRead:
    """One page with its elements and relations.

    Raises:
        BookNotFoundError: No such book.
        PageNotPreparedError: The book has no record for this page.
    """
    page = await db.get(BookPage, (book_id, pdf_page))
    if page is None:
        raise await _missing_page(db, book_id, pdf_page)

    beside = set(
        await db.scalars(
            select(BookPage.pdf_page).where(BookPage.book_id == book_id, BookPage.pdf_page.in_((pdf_page - 1, pdf_page + 1)))
        )
    )
    solutions = await db.execute(
        select(QuestionSolution.activity_id, QuestionSolution.content).where(
            QuestionSolution.book_id == book_id, QuestionSolution.pdf_page == pdf_page
        )
    )
    solution_of = {row.activity_id: row.content for row in solutions}

    return PageRead(
        book_id=book_id,
        page=pdf_page,
        printed_page_number=page.printed_page_number,
        width=page.image_width,
        height=page.image_height,
        image_url=image_url,
        previous_page=pdf_page - 1 if pdf_page - 1 in beside else None,
        next_page=pdf_page + 1 if pdf_page + 1 in beside else None,
        lesson=_lesson_of_page(pdf_page, page.record["sections"]),
        review_status=page.review_status,
        elements=[
            _element(element, solution_of)
            for element in sorted(page.record["elements"], key=lambda element: element["reading_order"])
        ],
        relations=[RelationRead(**relation) for relation in page.record["relations"]],
    )


def _lesson_of_page(pdf_page: int, sections: list[dict[str, Any]]) -> PageLesson | None:
    lessons = _lessons_of([(pdf_page, sections)])
    if not lessons:
        return None

    return PageLesson(**lessons[0].model_dump(include=set(PageLesson.model_fields)))


def _element(element: dict[str, Any], solution_of: Mapping[str, dict[str, Any]]) -> ElementRead:
    shown = {**COMMON_FIELDS, **element}
    if element["type"] == "figure_part" and element["part_kind"] == "label":
        # A printed label is its own name. An axis or a curve has none, and its text can be a row of tick numbers.
        shown["label"] = element["text"] or None
    if element["unresolved"] is not None:
        shown["unresolved"] = UNSETTLED
    if element["type"] == "question":
        shown["solution"] = solution_of.get(element["id"])

    return ElementRead.model_validate(shown)


async def find_image(db: AsyncSession, book_id: str, pdf_page: int) -> StoredImage:
    """Where the original image of a page is stored.

    Raises:
        BookNotFoundError: No such book.
        PageNotPreparedError: The book has no record for this page.
    """
    found = await db.execute(
        select(BookPage.image_file, BookPage.image_hash).where(BookPage.book_id == book_id, BookPage.pdf_page == pdf_page)
    )
    row = found.one_or_none()
    if row is None:
        raise await _missing_page(db, book_id, pdf_page)

    return StoredImage(row.image_file, row.image_hash)


async def _require_book(db: AsyncSession, book_id: str) -> None:
    if await db.scalar(select(BookEdition.id).where(BookEdition.id == book_id)) is None:
        raise BookNotFoundError(f"no book {book_id!r}")


async def _missing_page(db: AsyncSession, book_id: str, pdf_page: int) -> PageNotPreparedError:
    await _require_book(db, book_id)

    return PageNotPreparedError(f"no record for page {pdf_page} of {book_id}")
