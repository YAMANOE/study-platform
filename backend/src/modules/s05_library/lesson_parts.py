"""What the page at a lesson's end is made of: its pages, the rules it prints and its boxes to check oneself (D120, D255)."""

import re
from collections.abc import Callable, Iterator
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import versions
from .models import BookPage
from .schemas import LawExample, LessonCheck, LessonLaw, LessonParts, LessonPicture
from .service import list_activities, require_lesson

VOWEL_SIGNS = re.compile("[\u064b-\u0652\u0670]")
CHECK_LABELS = {"أتحقق", "أتحقق من فهمي", "أتحقق من تعلمي"}
"""What the loaded books print over the box, without vowel signs: they do not all write them alike. The science books print the
first. The whole label counts, so that a box which only begins so is no such box."""


def is_check(label: str | None) -> bool:
    return label is not None and VOWEL_SIGNS.sub("", label).strip(" :") in CHECK_LABELS


async def read_lesson_parts(db: AsyncSession, book_id: str, first_page: int, image_url_of: Callable[[int], str]) -> LessonParts:
    """The prepared pages of the lesson that starts on ``first_page``, and the boxes on them.

    Nothing is written about them here: every name is the book's own.

    Raises:
        BookNotFoundError: No such book.
        LessonNotFoundError: No lesson known here starts on that page.
    """
    lesson = await require_lesson(db, book_id, first_page)
    found = await db.scalars(
        select(BookPage)
        .where(BookPage.book_id == book_id, BookPage.pdf_page.between(first_page, lesson.last_page))
        .order_by(BookPage.pdf_page)
    )
    pages = found.all()
    elements = [
        (page.pdf_page, element)
        for page in pages
        for element in sorted(page.record["elements"], key=lambda element: element["reading_order"])
    ]
    questions = [one.activity_id for one in await list_activities(db, book_id, first_page) if one.kind == "question"]
    parent_of = {element["id"]: element["parent_id"] for _, element in elements}

    return LessonParts(
        book_id=book_id,
        first_page=first_page,
        last_page=lesson.last_page,
        pages=[
            LessonPicture(
                page=page.pdf_page,
                printed_page_number=page.printed_page_number,
                width=page.image_width,
                height=page.image_height,
                image_url=image_url_of(page.pdf_page),
                image_widths=versions.widths_of(page.image_width),
            )
            for page in pages
        ],
        laws=_laws_of(elements),
        checks=[
            LessonCheck(
                id=element["id"],
                page=pdf_page,
                label=element["printed_label"],
                box=element["bbox"],
                questions=inside,
            )
            for pdf_page, element in elements
            if element["type"] == "practice"
            and is_check(element.get("printed_label"))
            and (inside := [one for one in questions if element["id"] in _around(one, parent_of)])
        ],
    )


def _around(element_id: str, parent_of: dict[str, str | None]) -> Iterator[str]:
    at = parent_of.get(element_id)
    while at is not None:
        yield at
        at = parent_of.get(at)


def _laws_of(elements: list[tuple[int, dict[str, Any]]]) -> list[LessonLaw]:
    laws: list[LessonLaw] = []
    example: LawExample | None = None
    # From the end, so that the example after each is already known.
    for pdf_page, element in reversed(elements):
        if element["type"] == "example" and element.get("printed_label"):
            example = LawExample(activity_id=element["id"], page=pdf_page, label=element["printed_label"])
        elif element["type"] == "definition_law":
            laws.append(
                LessonLaw(
                    id=element["id"],
                    page=pdf_page,
                    label=element["printed_label"],
                    name=element.get("name"),
                    box=element["bbox"],
                    example=example,
                )
            )

    return laws[::-1]
