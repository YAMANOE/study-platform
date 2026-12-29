"""How many pages a student may open in a minute."""

from typing import Any

from crudauth.ratelimit import RateLimit
from fastapi import Request

from ...infrastructure.config.settings import settings
from ...infrastructure.ratelimit.routing import throttled_path

PAGE = "/library/books/{book_id}/pages/{page}"
READING = (PAGE, f"{PAGE}/image")


async def reading_rate_limit(request: Request, principal: Any) -> RateLimit | None:
    """A signed-in student turning pages gets more than the default; everything else is left to it."""
    if principal is None or not throttled_path(request).endswith(READING):
        return None

    return RateLimit(settings.READING_RATE_LIMIT_LIMIT, settings.READING_RATE_LIMIT_PERIOD)
