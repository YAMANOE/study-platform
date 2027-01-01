"""The student's code inside the picture of a page, and how many pages a day has (D282)."""

import uuid
from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient
from PIL import Image, ImageChops
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.auth.setup import auth
from src.infrastructure.config.settings import settings
from src.modules.s01_identity.consent.constants import JORDAN_TIME
from src.modules.s05_library.exceptions import PagesOfTheDayError
from src.modules.s05_library.limits import count_page
from tests.integration.entitlements.helpers import subscribed
from tests.integration.identity.helpers import Browser
from tests.integration.library.conftest import Shelf
from tests.integration.library.test_api import PAGES
from tests.integration.library.test_versions import CHROME, HEIGHT, IMAGE, ORIGINAL, SAFARI_13, WIDTH, opened, student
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


async def test_the_small_picture_of_a_list_has_none_and_costs_nothing(
    student: AsyncClient, shelf: Shelf, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 1)

    assert opened(await picture(student, f"{PAGES}/11/image")).size == (6, 8)
    assert opened(await picture(student, f"{PAGES}/12/image")).size == (6, 8)
    assert (await student.get(IMAGE)).status_code == 200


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


async def test_reading_goes_on_when_the_limiter_is_down(student: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    class Gone:
        async def get_count(self, key: str) -> int:
            raise ConnectionError

    monkeypatch.setattr(auth.runtime, "rate_limiter", Gone())

    assert (await student.get(f"{PAGES}/10")).status_code == 200
