"""No page of a book, hint, explanation or solution while an exam runs, and all of them after it (D20, D131, D278)."""

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library.routes import router as library
from src.modules.s08_practice.models import HelpOpening
from src.modules.s09_exams.access import no_exam_running
from tests.integration.entitlements.helpers import said, subscribed
from tests.integration.exams.conftest import Publish
from tests.integration.exams.helpers import Seat, Time, seat
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.integration.practice.test_api import position, sheet
from tests.integration.practice.test_lesson_flow import EXAMPLE, HINTS, OPEN, QUESTION, SOLUTIONS, fill

LIBRARY = f"/api/v1/library/books/{BOOK}"
PAGE = f"{LIBRARY}/pages/10"
CLOSED = (409, "exam_in_progress")


@pytest.fixture
async def reader(phone: Seat, shelf: Shelf, db_session: AsyncSession) -> AsyncIterator[Seat]:  # noqa: F811
    """The student of ``phone``, with a book that has hints and solutions."""
    await fill(shelf, db_session)
    yield phone


async def write(one: Seat, method: str, url: str, body: object, operation: object = None) -> Response:
    headers = {"X-CSRF-Token": one.csrf, "Idempotency-Key": str(operation or uuid4())}
    return await one.client.request(method, url, json=body, headers=headers)


HELP: dict[str, Callable[[Seat], Awaitable[Response]]] = {
    "hints": lambda one: one.client.get(HINTS, params={"activity": QUESTION}),
    "open a hint": lambda one: write(one, "POST", OPEN, {"activity_id": QUESTION, "level": 1}),
    "solutions": lambda one: write(one, "POST", SOLUTIONS, {"activity_ids": [QUESTION]}),
    "explanation": lambda one: one.client.get("/api/v1/library/explanation", params={"activity": EXAMPLE}),
    "page": lambda one: one.client.get(PAGE),
    "page image": lambda one: one.client.get(f"{PAGE}/image"),
    "lesson parts": lambda one: one.client.get(f"{LIBRARY}/lessons/10"),
    "contents": lambda one: one.client.get(f"{LIBRARY}/contents"),
}


@pytest.mark.parametrize("name", list(HELP))
async def test_help_is_refused_during_the_exam_and_opens_after_it(reader: Seat, db_session: AsyncSession, name: str):
    ask = HELP[name]
    await reader.start()

    refused = await ask(reader)

    assert said(refused) == CLOSED
    assert refused.json()["attempt_id"] == reader.attempt
    assert refused.json()["message"] == "عندك امتحان جارٍ. صفحات الكتاب والتلميحات والشرح والحلول تفتح بعد تسليمه."
    assert await db_session.scalar(select(func.count()).select_from(HelpOpening)) == 0
    await reader.submit()
    assert (await ask(reader)).status_code == 200


async def test_no_page_of_the_book_is_sent_even_to_a_browser_that_has_it(reader: Seat):
    """A copy of the picture that the browser kept is asked about each time, and is not confirmed during the exam."""
    picture = await reader.client.get(f"{PAGE}/image")
    kept = {"If-None-Match": picture.headers["ETag"]}
    assert (await reader.client.get(f"{PAGE}/image", headers=kept)).status_code == 304
    await reader.start()

    page = await reader.client.get(PAGE)

    assert said(page) == CLOSED
    assert not {"elements", "image_url"} & page.json().keys()
    assert said(await reader.client.get(f"{PAGE}/image", headers=kept)) == CLOSED


async def test_every_route_of_a_book_is_either_closed_or_known_to_print_nothing_of_it(reader: Seat):
    """A new library route must be put on one side or the other. The open ones give names, numbers and covers (D278)."""
    names = {"/books", "/subjects", "/covers", "/books/{book_id}/cover", "/books/{book_id}/lessons", "/books/{book_id}/pages"}
    closed = {
        route.path
        for route in library.routes
        if isinstance(route, APIRoute) and no_exam_running.dependency in {one.call for one in route.dependant.dependencies}
    }

    assert {route.path for route in library.routes if isinstance(route, APIRoute)} - closed == names


async def test_a_hint_opened_before_is_closed_too_and_so_is_its_replay(reader: Seat):
    operation = uuid4()
    asked = {"activity_id": QUESTION, "level": 1}
    first = await write(reader, "POST", OPEN, asked, operation)
    assert first.status_code == 200
    await reader.start()

    assert said(await write(reader, "POST", OPEN, asked, operation)) == CLOSED
    seen = await reader.client.get(HINTS, params={"activity": QUESTION})
    assert said(seen) == CLOSED
    assert "تلميح أول" not in seen.text


async def test_help_is_closed_on_the_other_device_as_well(reader: Seat, time: Time):
    async with seat(time, device="Tablet") as tablet:
        await reader.start()
        for name, ask in HELP.items():
            assert said(await ask(tablet)) == CLOSED, name


async def test_work_is_saved_during_the_exam_and_no_earlier_sheet_is_read(reader: Seat):
    """D278: an earlier solution of the student's own is a reference too. A save that conflicts must not bring it either."""
    save = ("PUT", "/api/v1/practice/sheet")
    assert (await write(reader, *save, sheet(0, "EARLIER") | {"activity_id": EXAMPLE})).status_code == 200
    conflict = await write(reader, *save, sheet(0, "other") | {"activity_id": EXAMPLE})
    assert "EARLIER" in conflict.text
    copy = f"/api/v1/practice/sheet/rejected-copies/{conflict.json()['rejected_copy_id']}"
    mine = {"activity": EXAMPLE}
    await reader.start()

    saved = await write(reader, *save, sheet(1, "LATER") | {"activity_id": EXAMPLE})
    placed = await write(reader, "PUT", "/api/v1/practice/explanation-position", position(1) | {"activity_id": EXAMPLE})
    late = await write(reader, *save, sheet(1, "third") | {"activity_id": EXAMPLE})

    assert (saved.status_code, placed.status_code, said(late)) == (200, 200, CLOSED)
    assert "LATER" not in late.text
    assert said(await reader.client.get("/api/v1/practice/sheet", params=mine)) == CLOSED
    assert said(await reader.client.get(copy)) == CLOSED
    await reader.submit()
    assert "LATER" in (await reader.client.get("/api/v1/practice/sheet", params=mine)).text
    assert (await reader.client.get(copy)).status_code == 200


async def test_the_solutions_of_an_earlier_exam_wait_too(reader: Seat, publish: Publish):
    await publish(id="TEST-2")
    await reader.start()
    first = reader.attempt
    await reader.submit()
    assert (await reader.result()).status_code == 200
    await reader.start("TEST-2")
    second = reader.attempt

    refused = await reader.get(f"/attempts/{first}/result")

    assert (said(refused), refused.json()["attempt_id"]) == (CLOSED, second)
    assert "SECRET" not in refused.text
    assert said(await reader.result()) == (409, "not_submitted")
    await reader.submit()
    assert (await reader.get(f"/attempts/{first}/result")).status_code == 200


async def test_an_exam_whose_time_ran_out_closes_nothing(reader: Seat, time: Time):
    """Nobody came back to it and no job ran: the question itself hands it in."""
    await reader.start()
    time.pass_(minutes=66)

    assert (await HELP["hints"](reader)).status_code == 200
    receipt = (await reader.open()).json()["receipt"]
    assert receipt["submitted_by"] == "time"
    assert receipt["submitted_at"] == (time.now - timedelta(minutes=1)).isoformat().replace("+00:00", "Z")


async def test_another_students_exam_closes_nothing(
    reader: Seat, time: Time, a_session_per_request: AsyncClient, db_session: AsyncSession
):
    await subscribed(a_session_per_request, db_session, "brother_11")
    async with seat(time, "brother_11") as brother:
        await reader.start()
        assert (await HELP["open a hint"](brother)).status_code == 200
