"""How many pages a student may open in a minute, and in a day."""

import uuid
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


async def count_page(student_id: uuid.UUID, book_id: str, page: int, now: datetime | None = None) -> None:
    """Count a page against the student's day, once however often it is opened (D282).

    A page that cannot be counted stays closed: opened uncounted, an outage would be a day without a limit, and whoever
    can make the limiter slow could bring one about.

    Raises:
        PagesOfTheDayError: They opened as many different pages as a day has.
        PagesNotCountedError: The limiter did not answer.
    """
    now = (now or datetime.now(JORDAN_TIME)).astimezone(JORDAN_TIME)
    left = round((datetime.combine(now.date() + timedelta(days=1), time.min, JORDAN_TIME) - now).total_seconds()) + 1
    opened = f"pages:{student_id}:{now.date()}"
    this = f"{opened}:{book_id}:{page}"
    counters = auth.runtime.rate_limiter
    assert counters is not None
    try:
        if await counters.get_count(this):
            return
        # A place is taken first, and given back when the day is full or another request took one for the same page: so
        # many pages asked for at the same moment cannot pass where there is room for one.
        over = await counters.increment(opened, 1, left) > settings.LIBRARY_PAGES_A_DAY
        if over or await counters.increment(this, 1, left) > 1:
            await counters.increment(opened, -1, left)
    except Exception as error:
        logger.warning(f"The pages of the day could not be counted: {type(error).__name__}")
        raise PagesNotCountedError from error
    if over:
        raise PagesOfTheDayError(left)
