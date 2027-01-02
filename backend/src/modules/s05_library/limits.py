"""How many pages a student may open in a minute, and in a day."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from crudauth.ratelimit import RateLimit
from fastapi import Request

from ...infrastructure.auth.setup import auth
from ...infrastructure.config.settings import settings
from ...infrastructure.logging import get_logger
from ...infrastructure.ratelimit.routing import throttled_path
from ..s01_identity.consent.constants import JORDAN_TIME
from .exceptions import PagesNotCountedError, PagesOfTheDayError

logger = get_logger()

PAGE = "/library/books/{book_id}/pages/{page}"
READING = (PAGE, f"{PAGE}/image")


async def reading_rate_limit(request: Request, principal: Any) -> RateLimit | None:
    """A signed-in student turning pages gets more than the default; everything else is left to it."""
    if principal is None or not throttled_path(request).endswith(READING):
        return None

    return RateLimit(settings.READING_RATE_LIMIT_LIMIT, settings.READING_RATE_LIMIT_PERIOD)


@dataclass(frozen=True)
class _Day:
    """Where a student's pages of one day are counted."""

    opened: str
    """How many different ones."""
    seconds_left: int

    def page(self, book_id: str, page: int) -> str:
        return f"{self.opened}:{book_id}:{page}"


def _day_of(student_id: uuid.UUID, now: datetime | None) -> _Day:
    now = (now or datetime.now(JORDAN_TIME)).astimezone(JORDAN_TIME)
    midnight = datetime.combine(now.date() + timedelta(days=1), time.min, JORDAN_TIME)

    return _Day(f"pages:{student_id}:{now.date()}", round((midnight - now).total_seconds()) + 1)


def _not_counted(error: Exception) -> PagesNotCountedError:
    logger.warning(f"The pages of the day could not be counted: {type(error).__name__}")

    return PagesNotCountedError()


async def pages_within_the_day(
    student_id: uuid.UUID, pages: Sequence[tuple[str, int]], now: datetime | None = None
) -> list[tuple[str, int]]:
    """Which of these ``(book_id, page)`` the student may still be shown, in the order given: those opened today, and as
    many others as there is room for, the first ones first.

    It counts nothing and holds no place. Whoever shows a page calls ``count_page`` first, which can still refuse it.

    Raises:
        PagesNotCountedError: The limiter did not answer.
    """
    day = _day_of(student_id, now)
    counters = auth.runtime.rate_limiter
    assert counters is not None
    shown: list[tuple[str, int]] = []
    try:
        room = settings.LIBRARY_PAGES_A_DAY - (await counters.get_count(day.opened) or 0)
        for one in dict.fromkeys(pages):
            if await counters.get_count(day.page(*one)):
                shown.append(one)
            elif room > 0:
                room -= 1
                shown.append(one)
    except Exception as error:
        raise _not_counted(error) from error

    return shown


async def count_page(student_id: uuid.UUID, book_id: str, page: int, now: datetime | None = None) -> None:
    """Count a page against the student's day, once however often it is opened (D282).

    A page that cannot be counted stays closed: opened uncounted, an outage would be a day without a limit, and whoever
    can make the limiter slow could bring one about.

    Raises:
        PagesOfTheDayError: They opened as many different pages as a day has.
        PagesNotCountedError: The limiter did not answer.
    """
    day = _day_of(student_id, now)
    this = day.page(book_id, page)
    counters = auth.runtime.rate_limiter
    assert counters is not None
    try:
        if await counters.get_count(this):
            return
        # A place is taken first, and given back when the day is full or another request took one for the same page: so
        # many pages asked for at the same moment cannot pass where there is room for one.
        over = await counters.increment(day.opened, 1, day.seconds_left) > settings.LIBRARY_PAGES_A_DAY
        if over or await counters.increment(this, 1, day.seconds_left) > 1:
            await counters.increment(day.opened, -1, day.seconds_left)
    except Exception as error:
        raise _not_counted(error) from error
    if over:
        raise PagesOfTheDayError(day.seconds_left)
