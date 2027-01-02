"""Which requests are about a trial lesson (D238). S04 decides what that opens, and has no lessons of its own."""

from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import BookEdition
from .service import require_page


async def _all_in_trial(db: AsyncSession, places: Collection[tuple[str, int]]) -> bool:
    found = await db.execute(
        select(BookEdition.id, BookEdition.trial_first_page, BookEdition.trial_last_page).where(
            BookEdition.id.in_({book_id for book_id, _ in places}), BookEdition.trial_first_page.is_not(None)
        )
    )
    trials = {row.id: range(row.trial_first_page, row.trial_last_page + 1) for row in found}

    return all(pdf_page in trials.get(book_id, ()) for book_id, pdf_page in places)


async def is_trial_page(db: AsyncSession, book_id: str, pdf_page: int) -> bool:
    """Whether the page is one of its subject's trial lesson.

    A page nobody can open is said to be missing, and not locked: no plan would open it.

    Raises:
        BookNotFoundError: No such book.
        PageNotPreparedError: The book has no record for this page.
    """
    await require_page(db, book_id, pdf_page)

    return await _all_in_trial(db, [(book_id, pdf_page)])


async def is_trial_lesson(db: AsyncSession, book_id: str, first_page: int) -> bool:
    """Whether the lesson that starts on this page is its subject's trial lesson."""
    return await _all_in_trial(db, [(book_id, first_page)])


async def are_trial_activities(db: AsyncSession, activity_ids: Collection[str]) -> bool:
    """Whether every one of these examples and questions is on a page of a trial lesson."""
    parts = [activity_id.split("/") for activity_id in activity_ids]

    return await _all_in_trial(db, {(book_id, int(sheet[1:])) for book_id, sheet, _ in parts})
