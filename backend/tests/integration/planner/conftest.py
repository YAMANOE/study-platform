"""Two made-up subjects of grade 11 and a student with Plus. Nothing here comes from a real book."""

import json
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s04_entitlements.catalogue import Plan
from tests.integration.entitlements.helpers import subscribed
from tests.integration.exams.conftest import publish, sessions, time  # noqa: F401
from tests.integration.exams.helpers import Seat, Time, seat
from tests.integration.library.conftest import BOOK, META, Shelf, png, record, shelf  # noqa: F401

SUMS, SUMS_WORK, TALES = "SUMS_SE1", "SUMS_WB1", "TALES_SE1"
LESSONS: dict[str, list[tuple[str, int, int]]] = {
    # Lesson, first and last sheet.
    SUMS: [("1", 4, 12), ("2", 13, 16), ("3", 17, 25)],
    SUMS_WORK: [("1", 3, 3), ("2", 4, 4)],
    TALES: [("1", 5, 8), ("2", 9, 12)],
}
TITLES = {SUMS: "جمع", SUMS_WORK: "جمع", TALES: "حكايات"}


async def fill(shelf: Shelf, db: AsyncSession, grade: int = 11) -> None:  # noqa: F811
    for old in (*shelf.records.iterdir(), *shelf.pages.iterdir()):
        old.unlink()
    shelf.book_meta.write_text(
        json.dumps(
            [
                {
                    **META,
                    "id": book,
                    "title": title,
                    "grade": grade,
                    "kind": "workbook" if book == SUMS_WORK else "student_book",
                }
                for book, title in TITLES.items()
            ]
        )
    )
    for book, lessons in LESSONS.items():
        for number, first, last in lessons:
            for sheet in range(first, last + 1):
                page = json.loads(json.dumps(record(sheet)).replace(BOOK, book))
                page["sections"][1] |= {
                    "number": number,
                    "name": f"درس {number}",
                    "starts_on_page": first,
                    "ends_on_page": last,
                }
                (shelf.records / f"{book}-p{sheet:03d}.json").write_text(json.dumps(page))
                (shelf.pages / f"{book}-p{sheet:03d}.png").write_bytes(png())
    await shelf.load(db)


class Planner:
    """A student at one device, and what they ask of the plan."""

    def __init__(self, one: Seat) -> None:
        self.seat, self.client, self.time = one, one.client, one.time

    async def send(self, method: str, path: str, body: Any = None, operation: UUID | None = None) -> Response:
        headers = {"X-CSRF-Token": self.seat.csrf, "Idempotency-Key": str(operation or uuid4())}
        return await self.client.request(method, f"/api/v1/plan{path}", json=body, headers=headers)

    async def week(self, first: str = "2026-12-27", last: str = "2027-01-02") -> dict[str, Any]:
        answer = await self.client.get("/api/v1/plan", params={"first": first, "last": last})
        assert answer.status_code == 200, answer.text
        return answer.json()

    async def add(self, day: str | None = None, start: int | None = None, minutes: int = 45, **place: Any) -> Response:
        where = {"book_id": SUMS, **(place or {"first_page": 4})}
        return await self.send("POST", "/tasks", {"place": where, "day": day, "start_minute": start, "minutes": minutes})

    async def added(self, *asked: Any, **more: Any) -> dict[str, Any]:
        answer = await self.add(*asked, **more)
        assert answer.status_code == 201, answer.text
        return answer.json()

    async def change(self, task: dict[str, Any], operation: UUID | None = None, **changes: Any) -> Response:
        return await self.send("PATCH", f"/tasks/{task['id']}", {"version": task["version"], **changes}, operation)

    async def move(self, task: dict[str, Any], day: str | None, start: int | None) -> Response:
        return await self.change(task, when={"day": day, "start_minute": start})

    async def on(self, task: dict[str, Any], what: str, **more: Any) -> Response:
        return await self.send("POST", f"/tasks/{task['id']}/{what}", {"version": task["version"], **more})

    async def preview(self, **changes: Any) -> dict[str, Any]:
        answer = await self.send("POST", "/preview", hours(**changes))
        assert answer.status_code == 200, answer.text
        return answer.json()

    async def apply(self, version: int = 0, operation: UUID | None = None, seen: str | None = None, **changes: Any) -> Response:
        seen = seen or (await self.preview(**changes))["fingerprint"]
        body = {"version": version, "settings": hours(**changes), "fingerprint": seen}
        return await self.send("POST", "/apply", body, operation)


def hours(**changes: Any) -> dict[str, Any]:
    """Free every day from 16:00 to 19:00, for at most two hours."""
    free = [{"weekday": day, "start_minute": 960, "end_minute": 1140} for day in range(7)]
    return {"daily_limit_minutes": 120, "session_minutes": 45, "free": free, **changes}


Student = Callable[..., Awaitable[Planner]]


@pytest.fixture
async def plus(
    time: Time,  # noqa: F811
    shelf: Shelf,  # noqa: F811
    a_session_per_request: AsyncClient,
    db_session: AsyncSession,
    fresh_login_lockout,
) -> AsyncIterator[Planner]:
    """It is Tuesday 29 December 2026, 12:00 in Jordan."""
    await fill(shelf, db_session)
    await subscribed(a_session_per_request, db_session, plan=Plan.PLUS)
    async with seat(time) as one:
        yield Planner(one)
