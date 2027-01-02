"""What the library gives the assistant to read: a book's records, and the solutions apart from them (D45, D137).

A record never holds the solution of a question the book leaves unsolved, so nothing read here gives one away.
``read_solutions`` is the one door to those, and its caller answers for whether the student opened them.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import BookEdition, BookPage, QuestionSolution, TeacherGuide, TeacherGuidePage
from .schemas import Solution


@dataclass(frozen=True)
class MaterialPage:
    page: int
    """Order of the sheet in the PDF."""
    printed_page_number: str | None
    version: int
    lesson_name: str | None
    in_a_part: bool
    """Whether it belongs to a unit or a lesson. A cover, a preface and the publisher's page do not."""
    elements: tuple[Mapping[str, Any], ...]
    """The record's own, in reading order."""
    relations: tuple[Mapping[str, Any], ...]
    size: tuple[int, int] | None
    """Width and height of its picture. None for a teacher's guide, of which no picture is kept."""


@dataclass(frozen=True)
class MaterialBook:
    id: str
    title: str
    kind: Literal["student_book", "workbook", "teacher_guide"]
    grade: int
    pages: tuple[MaterialPage, ...]


@dataclass(frozen=True)
class StoredSolution:
    activity_id: str
    version: int
    content: Solution


async def books_of_subject(db: AsyncSession, title: str, grade: int) -> list[str]:
    """The ids of a subject's books in one grade, the student book first."""
    found = await db.scalars(
        select(BookEdition.id).where(BookEdition.title == title, BookEdition.grade == grade).order_by(BookEdition.kind)
    )

    return list(found)


async def guides_of_subject(db: AsyncSession, title: str, grade: int) -> list[str]:
    """The ids of the teacher's guides of a subject in one grade."""
    found = await db.scalars(
        select(TeacherGuide.id).where(TeacherGuide.title == title, TeacherGuide.grade == grade).order_by(TeacherGuide.id)
    )

    return list(found)


Stamp = tuple[int, int, datetime | None]


async def material_stamp(db: AsyncSession, book_id: str) -> Stamp:
    """Changes whenever a page of the book is added or replaced. Cheap, so a copy kept in memory can be checked by it."""
    return await _stamp(db, BookPage.version, BookPage.created_at, BookPage.book_id == book_id)


async def guide_stamp(db: AsyncSession, guide_id: str) -> Stamp:
    return await _stamp(db, TeacherGuidePage.version, TeacherGuidePage.created_at, TeacherGuidePage.guide_id == guide_id)


async def _stamp(db: AsyncSession, version: Any, created_at: Any, of_the_book: ColumnElement[bool]) -> Stamp:
    pages, versions, created = (
        await db.execute(select(func.count(), func.coalesce(func.sum(version), 0), func.max(created_at)).where(of_the_book))
    ).one()

    return int(pages), int(versions), created


async def read_material(db: AsyncSession, book_id: str) -> MaterialBook | None:
    """Every prepared page of a book, or ``None`` when there is no such book."""
    book = await db.get(BookEdition, book_id)
    if book is None:
        return None

    found = await db.execute(
        select(
            BookPage.pdf_page,
            BookPage.printed_page_number,
            BookPage.version,
            BookPage.record,
            BookPage.image_width,
            BookPage.image_height,
        )
        .where(BookPage.book_id == book_id)
        .order_by(BookPage.pdf_page)
    )
    pages = tuple(_page(row, (row.image_width, row.image_height)) for row in found)

    return MaterialBook(id=book.id, title=book.title, kind=book.kind, grade=book.grade, pages=pages)  # type: ignore[arg-type]


async def read_guide(db: AsyncSession, guide_id: str) -> MaterialBook | None:
    """Every page of a teacher's guide, or ``None`` when there is no such guide."""
    guide = await db.get(TeacherGuide, guide_id)
    if guide is None:
        return None

    found = await db.execute(
        select(
            TeacherGuidePage.pdf_page, TeacherGuidePage.printed_page_number, TeacherGuidePage.version, TeacherGuidePage.record
        )
        .where(TeacherGuidePage.guide_id == guide_id)
        .order_by(TeacherGuidePage.pdf_page)
    )

    return MaterialBook(guide.id, guide.title, "teacher_guide", guide.grade, tuple(_page(row, None) for row in found))


def _page(row: Any, size: tuple[int, int] | None) -> MaterialPage:
    lesson = next((one for one in row.record["sections"] if one["kind"] == "lesson"), None)

    return MaterialPage(
        page=row.pdf_page,
        printed_page_number=row.printed_page_number,
        version=row.version,
        lesson_name=lesson["name"] if lesson else None,
        in_a_part=bool(row.record["sections"]),
        elements=tuple(sorted(row.record["elements"], key=lambda element: element["reading_order"])),
        relations=tuple(row.record["relations"]),
        size=size,
    )


async def read_solutions(db: AsyncSession, activity_ids: Collection[str]) -> dict[str, StoredSolution]:
    """The loaded solutions of these questions. One without a solution is left out."""
    if not activity_ids:
        return {}

    found = await db.scalars(select(QuestionSolution).where(QuestionSolution.activity_id.in_(activity_ids)))

    return {
        row.activity_id: StoredSolution(row.activity_id, row.version, Solution.model_validate(row.content)) for row in found
    }
