"""Reading the library: books, lessons and pages."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from .constants import REVIEWED, UNREVIEWED, UNSETTLED
from .exceptions import BookNotFoundError, LessonNotFoundError, NoSolutionError, PageNotPreparedError
from .models import BookEdition, BookPage, QuestionSolution
from .schemas import (
    BookList,
    BookRead,
    ElementRead,
    LessonActivity,
    LessonList,
    LessonRead,
    PageLesson,
    PageName,
    PageRead,
    PreparedPage,
    PreparedPageList,
    RelationRead,
    TrialLesson,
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
            func.count().label("prepared"),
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
                pages_prepared=row.prepared,
                review_status=REVIEWED if row.reviewed else UNREVIEWED,
                trial_lesson=_trial_of(row.BookEdition),
            )
            for row in found
        ]
    )


def _trial_of(book: BookEdition) -> TrialLesson | None:
    if book.trial_first_page is None or book.trial_last_page is None:
        return None

    return TrialLesson(first_page=book.trial_first_page, last_page=book.trial_last_page)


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


async def list_pages(db: AsyncSession, book_id: str) -> PreparedPageList:
    """The pages of a book that have a record, in order.

    Raises:
        BookNotFoundError: No such book.
    """
    await _require_book(db, book_id)
    found = await db.execute(
        select(BookPage.pdf_page, BookPage.printed_page_number).where(BookPage.book_id == book_id).order_by(BookPage.pdf_page)
    )

    return PreparedPageList(
        pages=[PreparedPage(page=row.pdf_page, printed_page_number=row.printed_page_number) for row in found]
    )


async def name_pages(db: AsyncSession, places: Collection[tuple[str, int]]) -> dict[tuple[str, int], PageName]:
    """The printed number and the lesson of each of these pages that has a record."""
    found = await db.execute(
        select(
            BookPage.book_id, BookPage.pdf_page, BookPage.printed_page_number, BookPage.record["sections"].label("sections")
        ).where(tuple_(BookPage.book_id, BookPage.pdf_page).in_(places))
    )
    names = {}
    for row in found:
        lesson = _lesson_of_page(row.pdf_page, row.sections)
        names[row.book_id, row.pdf_page] = PageName(
            page=row.pdf_page,
            printed_page_number=row.printed_page_number,
            lesson_name=lesson.lesson_name if lesson else None,
        )

    return names


async def require_page(db: AsyncSession, book_id: str, pdf_page: int) -> None:
    """
    Raises:
        BookNotFoundError: No such book.
        PageNotPreparedError: The book has no record for this page.
    """
    if (book_id, pdf_page) not in await name_pages(db, [(book_id, pdf_page)]):
        raise await _missing_page(db, book_id, pdf_page)


async def solution_versions(db: AsyncSession, question_ids: Collection[str]) -> dict[str, int]:
    """The version of the solution under each of these questions.

    Raises:
        NoSolutionError: One of them has none.
    """
    found = await db.execute(
        select(QuestionSolution.activity_id, QuestionSolution.version).where(QuestionSolution.activity_id.in_(question_ids))
    )
    versions = {row.activity_id: row.version for row in found}
    for question_id in question_ids:
        if question_id not in versions:
            raise NoSolutionError(f"no solution for {question_id}")

    return versions


async def list_activities(db: AsyncSession, book_id: str, first_page: int) -> list[LessonActivity]:
    """The examples and the unsolved questions on the prepared pages of the lesson that starts on ``first_page``.

    One that runs over two pages is listed once, where it starts. A numbered question of an example belongs to the
    example, as on the page itself (D253).

    Raises:
        BookNotFoundError: No such book.
        LessonNotFoundError: No lesson known here starts on that page.
    """
    lessons = (await list_lessons(db, book_id)).lessons
    lesson = next((lesson for lesson in lessons if lesson.first_page == first_page), None)
    if lesson is None:
        raise LessonNotFoundError(f"no lesson of {book_id} starts on {first_page}")

    # The page before too: something can start there and end on the lesson's first page.
    found = await db.execute(
        select(
            BookPage.pdf_page, BookPage.record["elements"].label("elements"), BookPage.record["relations"].label("relations")
        )
        .where(BookPage.book_id == book_id, BookPage.pdf_page.between(first_page - 1, lesson.last_page))
        .order_by(BookPage.pdf_page)
    )
    pages = found.all()
    loaded = {element["id"] for page in pages for element in page.elements}
    tails = {
        relation["target"]
        for page in pages
        for relation in page.relations
        if relation["type"] == "continues_on_next_page" and relation["source"] in loaded
    }

    return [
        activity
        for page in pages
        if page.pdf_page >= first_page
        for activity in _activities_of_page(page.pdf_page, page.elements)
        if activity.activity_id not in tails
    ]


def _activities_of_page(pdf_page: int, elements: list[dict[str, Any]]) -> list[LessonActivity]:
    by_id = {element["id"]: element for element in elements}

    def chain(element: dict[str, Any] | None) -> list[dict[str, Any]]:
        """The element and the ones around it, innermost first."""
        around: list[dict[str, Any]] = []
        while element is not None and element not in around:
            around.append(element)
            element = by_id.get(element["parent_id"])
        return around

    found = []
    heading = None
    for element in sorted(elements, key=lambda element: element["reading_order"]):
        kind = element["type"]
        if kind == "heading":
            # The lesson's own title names no question in particular.
            heading = None if element["level"] == 1 else element["text"] or None
        if kind not in ("example", "question"):
            continue
        around = chain(element)
        if kind == "question" and any(one["type"] == "example" for one in around):
            continue
        label = next((one["printed_label"] for one in around if one.get("printed_label")), None)
        found.append(
            LessonActivity(
                activity_id=element["id"],
                page=pdf_page,
                kind=kind,
                label=label or (heading if kind == "question" else None),
                number=element["number"] if kind == "question" else None,
            )
        )

    return found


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
