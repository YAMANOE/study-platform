"""Reading the library: books, lessons and pages."""

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from anyio import to_thread
from sqlalchemy import ColumnElement, cast, func, literal_column, select, true, tuple_
from sqlalchemy.dialects.postgresql import JSONPATH, aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.config.settings import settings
from ..s01_identity.study_field.plan import STUDY_PLAN
from ..s06_content_prep.page_record import is_derivation
from . import layouts, versions
from .constants import REVIEWED, UNREVIEWED, UNSETTLED
from .exceptions import BookNotFoundError, LessonNotFoundError, NoSolutionError, PageNotPreparedError
from .models import BookEdition, BookPage, QuestionSolution
from .schemas import (
    BookContents,
    BookList,
    BookRead,
    ContentsLine,
    ContentsPage,
    ElementRead,
    LessonActivity,
    LessonList,
    LessonRead,
    OtherPart,
    PageLayout,
    PageLesson,
    PageName,
    PageRead,
    PreparedPage,
    PreparedPageList,
    RelationRead,
    SubjectList,
    SubjectRead,
    TrialLesson,
)

COMMON_FIELDS: Mapping[str, None] = dict.fromkeys(
    ("printed_label", "number", "step_number", "reason", "result", "label", "unresolved")
)
"""Sent on every element, null on the types whose record has no such field."""

HEADINGS = '$.elements[*] ? (@.type == "heading" && @.level == 1 || @.type == "paragraph" && @.role == "running_header")'
"""The headings of a page's first level, and what is printed at its top edge."""

CONTENTS = '$.elements[*] ? (@.type == "heading" && @.text like_regex "المحتويات")'
"""The heading of a book's own contents page, «قائمة المحتويات»."""

LATIN_TAIL = re.compile(r"\s+[A-Za-z][A-Za-z ,'’()-]*$")
"""The English name some books print under an Arabic heading, in the same heading."""


@dataclass(frozen=True)
class StoredImage:
    file: str
    sha256: str
    width: int


async def list_books(db: AsyncSession, grade: int | None = None) -> BookList:
    """The books with at least one prepared page, of one grade or of both."""
    found = await db.execute(
        select(
            BookEdition,
            func.min(BookPage.pdf_page).label("first"),
            func.max(BookPage.pdf_page).label("last"),
            func.count().label("prepared"),
            func.bool_and(BookPage.review_status == REVIEWED).label("reviewed"),
        )
        .join(BookPage, BookPage.book_id == BookEdition.id)
        .where(true() if grade is None else BookEdition.grade == grade)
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


async def list_subjects(db: AsyncSession, grade: int, field_key: str | None) -> SubjectList:
    """The subjects of a student's field, with their books.

    Without a field, or while its list is not confirmed, they are the grade's subjects that have a book. A book whose
    title no field names is listed too, so that a title spelled another way never hides a book from everyone.
    """
    books: dict[str, list[BookRead]] = {}
    for book in (await list_books(db, grade)).books:
        books.setdefault(book.title, []).append(book)

    field = STUDY_PLAN.field(field_key)
    if field is None or not field.settled:
        return SubjectList(
            complete=False, subjects=[SubjectRead(title=title, exam=None, books=own) for title, own in books.items()]
        )

    named = [SubjectRead(title=one.name, exam=one.exam, books=books.get(one.name, [])) for one in field.subjects]
    unnamed = [
        SubjectRead(title=title, exam=None, books=own) for title, own in books.items() if title not in STUDY_PLAN.subject_names
    ]

    return SubjectList(complete=True, subjects=[*named, *unnamed])


def _trial_of(book: BookEdition) -> TrialLesson | None:
    if book.trial_first_page is None or book.trial_last_page is None:
        return None

    return TrialLesson(first_page=book.trial_first_page, last_page=book.trial_last_page)


async def list_lessons(db: AsyncSession, book_id: str) -> LessonList:
    """The lessons the book's records name, in the order of their pages, and the parts that are in no lesson.

    Raises:
        BookNotFoundError: No such book.
    """
    await _require_book(db, book_id)
    # Only the headings: a whole book's elements are megabytes.
    headings = func.jsonb_path_query_array(BookPage.record, cast(HEADINGS, JSONPATH))
    found = (
        await db.execute(
            select(BookPage.pdf_page, BookPage.record["sections"].label("sections"), headings.label("headings"))
            .where(BookPage.book_id == book_id)
            .order_by(BookPage.pdf_page)
        )
    ).all()

    return LessonList(
        lessons=_lessons_of([(row.pdf_page, row.sections) for row in found]),
        other_parts=_other_parts_of([(row.pdf_page, row.sections, row.headings) for row in found]),
    )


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


def _other_parts_of(pages: Sequence[tuple[int, list[dict[str, Any]], list[dict[str, Any]]]]) -> list[OtherPart]:
    """The runs of pages that name no lesson, each under the heading printed over it.

    A page without a heading of its own goes on with the part before it. A line at the top edge that was read with
    doubt counts only when the same words are sure on another page of the book.
    """
    sure = {one["text"] for _, _, headings in pages for one in headings if one["type"] == "paragraph" and not one["unresolved"]}
    parts: list[OtherPart] = []
    over: str | None = None
    for pdf_page, sections, headings in pages:
        if any(section["kind"] == "lesson" for section in sections):
            continue
        unit = next((section for section in sections if section["kind"] == "unit"), None)
        number, name = (unit["number"], unit["name"]) if unit else (None, None)
        ordered = sorted(headings, key=lambda element: element["reading_order"])
        heading = next((element["text"] for element in ordered if element["type"] == "heading" and element["text"]), None)
        running = next((one["text"] for one in ordered if one["type"] == "paragraph" and one["text"] in sure), None)

        last = parts[-1] if parts else None
        if last and last.last_page == pdf_page - 1 and (last.unit_number, last.unit_name) == (number, name):
            if heading is None or heading == over:
                last.last_page = pdf_page
                if heading is not None and _is_name_of_unit(heading, name):
                    last.title = last.title or running
                continue
        over = heading
        title = running if heading is None or _is_name_of_unit(heading, name) else LATIN_TAIL.sub("", heading)
        parts.append(OtherPart(unit_number=number, unit_name=name, title=title, first_page=pdf_page, last_page=pdf_page))

    return parts


def _is_name_of_unit(heading: str, unit_name: str | None) -> bool:
    """Whether it says «الوحدة 1 …» with the unit's name, or that name alone."""
    return unit_name is not None and (heading.startswith(unit_name) or (heading.startswith("الوحدة") and unit_name in heading))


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


async def read_contents(db: AsyncSession, book_id: str, image_url_of: Callable[[int], str]) -> BookContents:
    """The book's printed contents pages, line by line.

    The first is known by its heading. The ones after it belong to it while every line of theirs ends in a page number.

    Raises:
        BookNotFoundError: No such book.
    """
    known = {lesson.first_page for lesson in (await list_lessons(db, book_id)).lessons}
    prepared = (await list_pages(db, book_id)).pages
    sheet_of = {one.printed_page_number: one.page for one in reversed(prepared) if one.printed_page_number is not None}
    if all(number == str(sheet) for number, sheet in sheet_of.items()):
        # The book counts its sheets, so one that prints no number, such as the preface, is found too.
        sheet_of = {str(one.page): one.page for one in prepared}
    first = await db.scalar(
        select(func.min(BookPage.pdf_page)).where(
            BookPage.book_id == book_id, func.jsonb_path_exists(BookPage.record, cast(CONTENTS, JSONPATH))
        )
    )

    found: list[ContentsPage] = []
    while first is not None and (page := await db.get(BookPage, (book_id, first + len(found)))) is not None:
        layout = await _layout_of(page)
        lines = layout["contents"] if layout else []
        if not lines:
            break
        found.append(
            ContentsPage(
                page=page.pdf_page,
                printed_page_number=page.printed_page_number,
                width=page.image_width,
                height=page.image_height,
                image_url=image_url_of(page.pdf_page),
                image_widths=versions.widths_of(page.image_width),
                lines=_contents_lines(lines, sheet_of, known),
            )
        )

    return BookContents(pages=found)


def _contents_lines(lines: list[dict[str, Any]], sheet_of: Mapping[str, int], lessons: Collection[int]) -> list[ContentsLine]:
    listed: list[ContentsLine] = []
    unit = 0
    for index, line in enumerate(lines):
        if line["kind"] == "unit" and any(one.kind == "unit" for one in listed):
            unit += 1
        # A unit's name alone over its lines opens where the first of them does.
        number = line["printed_page_number"] or next(
            (one["printed_page_number"] for one in lines[index:] if one["printed_page_number"]), None
        )
        sheet = sheet_of.get(number) if number is not None else None
        listed.append(
            ContentsLine(
                **line, page=sheet, first_page=sheet if line["kind"] == "lesson" and sheet in lessons else None, unit=unit
            )
        )

    return listed


async def _layout_of(page: BookPage) -> dict[str, Any] | None:
    return await to_thread.run_sync(
        layouts.read_or_make, settings.LIBRARY_STORAGE_DIR, page.image_file, page.image_hash, page.record, page.record_hash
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


async def require_lesson(db: AsyncSession, book_id: str, first_page: int) -> LessonRead:
    """The lesson that starts on ``first_page``.

    Raises:
        BookNotFoundError: No such book.
        LessonNotFoundError: No lesson known here starts on that page.
    """
    lessons = (await list_lessons(db, book_id)).lessons
    lesson = next((lesson for lesson in lessons if lesson.first_page == first_page), None)
    if lesson is None:
        raise LessonNotFoundError(f"no lesson of {book_id} starts on {first_page}")

    return lesson


async def list_activities(db: AsyncSession, book_id: str, first_page: int) -> list[LessonActivity]:
    """The examples and the unsolved questions on the prepared pages of the lesson that starts on ``first_page``.

    One that runs over two pages is listed once, where it starts. An example with numbered parts is listed by them: each
    has its own two buttons on the page (D257).

    Raises:
        BookNotFoundError: No such book.
        LessonNotFoundError: No lesson known here starts on that page.
    """
    lesson = await require_lesson(db, book_id, first_page)

    # The page before too: something can start there and end on the lesson's first page.
    found = await db.execute(
        select(
            BookPage.pdf_page, BookPage.record["elements"].label("elements"), BookPage.record["relations"].label("relations")
        )
        .where(BookPage.book_id == book_id, BookPage.pdf_page.between(first_page - 1, lesson.last_page))
        .order_by(BookPage.pdf_page)
    )
    return _activities_of_lesson(found.all(), first_page)


@dataclass(frozen=True)
class LessonActivities:
    lesson: LessonRead
    activities: Sequence[LessonActivity]


_BOOKS_READ: dict[str, tuple[str, tuple[LessonActivities, ...]]] = {}
"""What ``list_book_activities`` last answered of each book, with the digest of the records it was read from."""


async def list_book_activities(db: AsyncSession, book_id: str) -> tuple[LessonActivities, ...]:
    """Every lesson of a book with what ``list_activities`` lists of it. For counting: not to be changed by the caller.

    A book's elements are megabytes and change only with a load, so the answer is kept until a record of the book is another.

    Raises:
        BookNotFoundError: No such book.
    """
    in_order: ColumnElement[str] = aggregate_order_by(literal_column("''"), BookPage.pdf_page)
    digest = await db.scalar(
        select(func.md5(func.string_agg(BookPage.record_hash, in_order))).where(BookPage.book_id == book_id)
    )
    kept = _BOOKS_READ.get(book_id)
    if digest is not None and kept is not None and kept[0] == digest:
        return kept[1]

    lessons = (await list_lessons(db, book_id)).lessons
    found = await db.execute(
        select(
            BookPage.pdf_page, BookPage.record["elements"].label("elements"), BookPage.record["relations"].label("relations")
        )
        .where(BookPage.book_id == book_id)
        .order_by(BookPage.pdf_page)
    )
    pages = found.all()
    listed = tuple(
        LessonActivities(
            lesson,
            _activities_of_lesson(
                [page for page in pages if lesson.first_page - 1 <= page.pdf_page <= lesson.last_page], lesson.first_page
            ),
        )
        for lesson in lessons
    )
    if digest is not None:
        _BOOKS_READ[book_id] = (digest, listed)

    return listed


def _activities_of_lesson(pages: Sequence[Any], first_page: int) -> list[LessonActivity]:
    """``pages`` are the lesson's and the one before it, in order."""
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
    # Only the words over their branches: each branch is a question itself, read with them.
    stems = {element["parent_id"] for element in elements if element["type"] == "question"}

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
        if element["id"] in stems or is_derivation(element):
            continue
        around = chain(element)
        if any(one["type"] == "example" for one in around):
            kind = "example"
        label = next((one["printed_label"] for one in around if one.get("printed_label")), None)
        found.append(
            LessonActivity(
                activity_id=element["id"],
                page=pdf_page,
                kind=kind,
                label=label or (heading if kind == "question" else None),
                number=element.get("number"),
                box=element["bbox"],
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
    layout = await _layout_of(page)

    return PageRead(
        book_id=book_id,
        page=pdf_page,
        printed_page_number=page.printed_page_number,
        width=page.image_width,
        height=page.image_height,
        image_url=image_url,
        image_widths=versions.widths_of(page.image_width),
        previous_page=pdf_page - 1 if pdf_page - 1 in beside else None,
        next_page=pdf_page + 1 if pdf_page + 1 in beside else None,
        lesson=_lesson_of_page(pdf_page, page.record["sections"]),
        review_status=page.review_status,
        elements=[
            _element(element, solution_of)
            for element in sorted(page.record["elements"], key=lambda element: element["reading_order"])
        ],
        relations=[RelationRead(**relation) for relation in page.record["relations"]],
        layout=PageLayout.model_validate(layout) if layout else None,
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
        select(BookPage.image_file, BookPage.image_hash, BookPage.image_width).where(
            BookPage.book_id == book_id, BookPage.pdf_page == pdf_page
        )
    )
    row = found.one_or_none()
    if row is None:
        raise await _missing_page(db, book_id, pdf_page)

    return StoredImage(row.image_file, row.image_hash, row.image_width)


async def _require_book(db: AsyncSession, book_id: str) -> None:
    if await db.scalar(select(BookEdition.id).where(BookEdition.id == book_id)) is None:
        raise BookNotFoundError(f"no book {book_id!r}")


async def _missing_page(db: AsyncSession, book_id: str, pdf_page: int) -> PageNotPreparedError:
    await _require_book(db, book_id)

    return PageNotPreparedError(f"no record for page {pdf_page} of {book_id}")
