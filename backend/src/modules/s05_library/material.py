"""What the library gives the assistant to read: a book's records, and the solutions apart from them (D45, D137).

A record never holds the solution of a question the book leaves unsolved, so nothing read here gives one away.
``read_solutions`` is the one door to those, and its caller answers for whether the student opened them.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import BookEdition, BookPage, QuestionSolution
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


@dataclass(frozen=True)
class MaterialBook:
    id: str
    title: str
    kind: str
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


async def material_stamp(db: AsyncSession, book_id: str) -> tuple[int, int, datetime | None]:
    """Changes whenever a page of the book is added or replaced. Cheap, so a copy kept in memory can be checked by it."""
    pages, versions, created = (
        await db.execute(
            select(func.count(), func.coalesce(func.sum(BookPage.version), 0), func.max(BookPage.created_at)).where(
                BookPage.book_id == book_id
            )
        )
    ).one()

    return int(pages), int(versions), created


async def read_material(db: AsyncSession, book_id: str) -> MaterialBook | None:
    """Every prepared page of a book, or ``None`` when there is no such book."""
    book = await db.get(BookEdition, book_id)
    if book is None:
        return None

    found = await db.execute(
        select(BookPage.pdf_page, BookPage.printed_page_number, BookPage.version, BookPage.record)
        .where(BookPage.book_id == book_id)
        .order_by(BookPage.pdf_page)
    )
    pages = []
    for row in found:
        lesson = next((one for one in row.record["sections"] if one["kind"] == "lesson"), None)
        pages.append(
            MaterialPage(
                page=row.pdf_page,
                printed_page_number=row.printed_page_number,
                version=row.version,
                lesson_name=lesson["name"] if lesson else None,
                in_a_part=bool(row.record["sections"]),
                elements=tuple(sorted(row.record["elements"], key=lambda element: element["reading_order"])),
                relations=tuple(row.record["relations"]),
            )
        )

    return MaterialBook(id=book.id, title=book.title, kind=book.kind, grade=book.grade, pages=tuple(pages))


async def read_solutions(db: AsyncSession, activity_ids: Collection[str]) -> dict[str, StoredSolution]:
    """The loaded solutions of these questions. One without a solution is left out."""
    if not activity_ids:
        return {}

    found = await db.scalars(select(QuestionSolution).where(QuestionSolution.activity_id.in_(activity_ids)))

    return {
        row.activity_id: StoredSolution(row.activity_id, row.version, Solution.model_validate(row.content)) for row in found
    }
