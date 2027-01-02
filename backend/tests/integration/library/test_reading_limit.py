"""A student who turns pages fast is not refused, and one who floods is: 120 turns in a minute."""

import itertools

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.config.settings import settings
from src.infrastructure.ratelimit.settings import RateLimitSettings
from src.modules.s05_library.settings import LibrarySettings
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import Shelf
from tests.integration.library.test_api import LIBRARY, PAGES
from tests.integration.skeleton.test_students import sign_in

WINDOWS = itertools.count(172_800, 7)

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
async def reader(client: AsyncClient, shelf: Shelf, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> AsyncClient:
    """The limits of a deployment that sets none, in a window so long that everything sent counts as one minute."""
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)
    window = next(WINDOWS)
    monkeypatch.setattr(settings, "RATE_LIMITER_ENABLED", True)
    for source, name in (
        (RateLimitSettings, "DEFAULT_RATE_LIMIT_LIMIT"),
        (LibrarySettings, "READING_RATE_LIMIT_LIMIT"),
    ):
        monkeypatch.setattr(settings, name, int(source.model_fields[name].default))
    monkeypatch.setattr(settings, "DEFAULT_RATE_LIMIT_PERIOD", window)
    monkeypatch.setattr(settings, "READING_RATE_LIMIT_PERIOD", window)

    return client


async def turn(reader: AsyncClient, number: int) -> list[Response]:
    page = 10 + number % 3
    return [await reader.get(f"{PAGES}/{page}"), await reader.get(f"{PAGES}/{page}/image", params={"width": 828})]


async def test_120_page_turns_in_a_minute_are_answered_and_a_flood_is_not(reader: AsyncClient):
    for number in range(120):
        assert [answer.status_code for answer in await turn(reader, number)] == [200, 200], number

    last = [await turn(reader, number) for number in range(120, 260)]
    refused = [index for index, answers in enumerate(last, 121) if answers[0].status_code == 429]

    assert refused == list(range(241, 261))
    for answer in last[-1]:
        assert answer.status_code == 429
        assert int(answer.headers["Retry-After"]) > 0


async def test_only_reading_has_the_larger_limit(reader: AsyncClient):
    page = await reader.get(f"{PAGES}/10")
    lists = [await reader.get(path) for path in (PAGES, f"{LIBRARY}/books", f"{LIBRARY}/books/TEST_SE1/lessons")]

    assert page.headers["X-RateLimit-Limit"] == "240"
    assert {answer.headers["X-RateLimit-Limit"] for answer in lists} == {"100"}


async def test_nobody_signed_in_keeps_the_default(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "RATE_LIMITER_ENABLED", True)

    answer = await client.get(f"{PAGES}/10")

    assert (answer.status_code, answer.headers["X-RateLimit-Limit"]) == (401, str(settings.DEFAULT_RATE_LIMIT_LIMIT))
