"""The student's code inside the picture of a page, and how many pages a day has (D282)."""

import uuid
from asyncio import gather, sleep
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Any

import pytest
from crudauth.ratelimit import MemoryRateLimiterBackend
from httpx import AsyncClient
from PIL import Image, ImageChops
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.auth.setup import auth
from src.infrastructure.config.settings import settings
from src.modules.s01_identity.consent.constants import JORDAN_TIME
from src.modules.s05_library.exceptions import PagesOfTheDayError
from src.modules.s05_library.limits import count_page, pages_within_the_day
from tests.integration.entitlements.helpers import subscribed
from tests.integration.identity.helpers import Browser
from tests.integration.library.conftest import Shelf
from tests.integration.library.test_api import PAGES
from tests.integration.library.test_versions import CHROME, HEIGHT, IMAGE, ORIGINAL, SAFARI_13, WIDTH, make_all, opened, student
from tests.integration.skeleton.test_students import sign_in

__all__ = ["student"]
pytestmark = pytest.mark.usefixtures("fresh_login_lockout")

FIRST, SECOND = uuid.uuid4(), uuid.uuid4()
NOON = datetime(2027, 1, 2, 12, tzinfo=JORDAN_TIME)


def touched(one: bytes, other: bytes) -> Image.Image:
    """Where two pictures differ by more than what compressing them changes."""
    difference = ImageChops.difference(opened(one).convert("L"), opened(other).convert("L"))

    return difference.point(lambda light: 255 if light > 30 else 0)


async def picture(reader: AsyncClient, address: str = IMAGE, accept: str = CHROME) -> bytes:
    answer = await reader.get(address, headers={"Accept": accept})
    assert answer.status_code == 200, answer.text

    return answer.content


@pytest.mark.parametrize("accept", [CHROME, SAFARI_13])
async def test_the_code_is_in_the_picture_and_at_its_edges_alone(student: AsyncClient, accept: str):
    left = touched(await picture(student, accept=accept), ORIGINAL)
    edge = round(WIDTH * 0.02)

    assert left.crop((edge, edge, WIDTH - edge, HEIGHT - edge)).getbbox() is None
    for strip in ((0, 0, edge, HEIGHT), (WIDTH - edge, 0, WIDTH, HEIGHT), (0, HEIGHT - edge, WIDTH, HEIGHT)):
        assert left.crop(strip).getbbox() is not None


async def test_two_students_get_two_pictures_and_neither_gets_the_others(
    client: AsyncClient, shelf: Shelf, db_session: AsyncSession
):
    shelf.put(10, image=ORIGINAL)
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)
    first = await client.get(IMAGE)
    await subscribed(client, db_session, "sara_11")
    sister = Browser(client)
    await sister.sign_in("sara_11")
    second = await sister.send("GET", IMAGE, headers={"If-None-Match": first.headers["etag"]})

    assert second.status_code == 200 and second.headers["etag"] != first.headers["etag"]
    assert touched(first.content, second.content).getbbox() is not None


@pytest.mark.parametrize("width", [1, 240, 828, WIDTH])
async def test_every_width_carries_the_code_and_counts(
    student: AsyncClient, shelf: Shelf, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, width: int
):
    """The smallest too: a page of 240 pixels can be read when it is enlarged."""
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 1)
    await make_all(db_session, shelf.storage)

    got = opened(await picture(student, f"{IMAGE}?width={width}")).convert("L")
    # The page prints nothing in its last lines, so what is dark there is the code.
    foot = got.crop((0, got.height - max(round(got.width * 0.015), 7), *got.size))

    assert foot.getextrema()[0] < 215
    assert (await student.get(f"{PAGES}/11/image?width={width}")).status_code == 429


async def test_pages_asked_for_together_do_not_pass_the_day(monkeypatch: pytest.MonkeyPatch):
    class Slow(MemoryRateLimiterBackend):
        async def get_count(self, key: str) -> int | None:
            await sleep(0)
            return await super().get_count(key)

        async def increment(self, *args: Any, **more: Any) -> int:
            await sleep(0)
            return await super().increment(*args, **more)

    monkeypatch.setattr(auth.runtime, "rate_limiter", Slow())
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 5)
    student = uuid.uuid4()
    # Each page twice, as its words and its picture.
    asked = [page for page in range(40) for _ in range(2)]
    answers = await gather(*(count_page(student, "BOOK", page, NOON) for page in asked), return_exceptions=True)
    got = {page for page, answer in zip(asked, answers, strict=True) if answer is None}

    assert 1 <= len(got) <= 5
    # What was given back is there for the next, and the day ends at five.
    for page in range(100, 110):
        with suppress(PagesOfTheDayError):
            await count_page(student, "BOOK", page, NOON)
            got.add(page)
    assert len(got) == 5


async def test_a_day_has_so_many_pages_and_the_same_one_again_is_free(student: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 2)
    for address in (f"{PAGES}/10", IMAGE, f"{PAGES}/11", f"{PAGES}/10", IMAGE):
        assert (await student.get(address)).status_code == 200, address

    refused = await student.get(f"{PAGES}/12")

    assert (refused.status_code, refused.json()["code"]) == (429, "pages_of_the_day_reached")
    assert 0 < int(refused.headers["Retry-After"]) <= 24 * 60 * 60 + 1
    # What was refused once stays refused, and what was open stays open.
    assert (await student.get(f"{PAGES}/12")).status_code == 429
    assert (await student.get(IMAGE)).status_code == 200


async def test_the_next_day_starts_again_and_another_student_has_their_own(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 1)
    await count_page(FIRST, "BOOK", 1, NOON)
    with pytest.raises(PagesOfTheDayError) as refused:
        await count_page(FIRST, "BOOK", 2, NOON)

    assert refused.value.extra["retry_after"] == 12 * 60 * 60 + 1
    await count_page(FIRST, "BOOK", 2, NOON + timedelta(days=1))
    await count_page(SECOND, "BOOK", 2, NOON)


async def test_what_may_still_be_shown_is_read_without_counting(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 3)
    for page in (1, 2):
        await count_page(FIRST, "BOOK", page, NOON)
    asked = [("BOOK", 7), ("BOOK", 7), ("OTHER", 1), ("BOOK", 2)]

    for _ in range(2):
        assert await pages_within_the_day(FIRST, asked, NOON) == [("BOOK", 7), ("BOOK", 2)]
    assert await pages_within_the_day(SECOND, asked, NOON) == [("BOOK", 7), ("OTHER", 1), ("BOOK", 2)]
    await count_page(FIRST, "BOOK", 7, NOON)


async def test_a_page_that_cannot_be_counted_stays_closed_for_now(student: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    class Gone:
        async def get_count(self, key: str) -> int:
            raise ConnectionError

    monkeypatch.setattr(auth.runtime, "rate_limiter", Gone())

    for asked in (f"{PAGES}/10", IMAGE):
        answer = await student.get(asked)
        assert (answer.status_code, answer.json()["code"], answer.headers["retry-after"]) == (503, "page_not_counted", "5")
