"""«البحث بالمادة والكتاب والصفحة والسؤال»: the place in the books, without a model and in every plan (D47, D48)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ..s05_library.exceptions import BookNotFoundError
from . import intent, wording
from .context import look
from .memory import subjects_of
from .rules import Asker, which_book, which_subject
from .schemas import FindResult, Found
from .search import index_of

SHOWN = 5


async def find_places(db: AsyncSession, student_id: uuid.UUID, grade: int, text: str, book_id: str | None) -> FindResult:
    """The pages that hold what the student wrote, the best first, or the question that is still to be answered.

    Raises:
        BookNotFoundError: The book is not in the library.
    """
    if book_id is not None and await index_of(db, book_id) is None:
        raise BookNotFoundError(f"no book {book_id}")
    named = intent.subject_named(text, await subjects_of(db, grade))
    seen = await look(db, student_id, text, None, (named, grade) if named else None, first_book=book_id)
    if not seen.indexes:
        asked = await which_subject(db, Asker(student_id, grade))
        return FindResult(places=[], question=wording.WHICH_SUBJECT, options=asked.parts.actions)
    if book_id is None and (choice := await which_book(db, student_id, seen)) is not None:
        return FindResult(places=[], question=choice.text, options=choice.parts.actions)

    pages: dict[tuple[str, int], Found] = {}
    for hit in seen.hits:
        one = hit.passage
        book = seen.indexes[one.book_id]
        pages.setdefault(
            (one.book_id, one.page),
            Found(
                book_id=book.id,
                book_title=book.title,
                book_kind=book.kind,
                page=one.page,
                printed_page_number=one.printed_page_number,
                element_id=one.element_id,
                lesson_name=one.lesson_name,
                kind=one.kind,
            ),
        )

    return FindResult(places=list(pages.values())[:SHOWN])
