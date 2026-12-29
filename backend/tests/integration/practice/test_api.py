"""Explanation positions and MathLab sheets over HTTP, against docs/api-practice.md sections 2 and 3."""

import asyncio
import json
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s08_practice.constants import (
    SHEET_MAX_BYTES,
    SHEET_MAX_LINE_LENGTH,
    SHEET_MAX_LINES,
    SHEET_MAX_POINTS,
    SHEET_MAX_STROKES,
)
from src.modules.s08_practice.ledger import LEDGER
from src.modules.s08_practice.models import RejectedSheetCopy, Sheet
from src.wiring.events import LEDGERS
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.integration.library.test_explanation import FIRST, SECOND
from tests.integration.skeleton.test_students import register, sign_in

POSITION = "/api/v1/practice/explanation-position"
SHEET = "/api/v1/practice/sheet"
EXAMPLE = f"{BOOK}/p010/ex1"
STROKE = {"tool": "pen", "points": [{"x": 0.12, "y": 0.3, "p": 0.5}]}
STARTED = {"explanation_version": 1, "position_ms": 12400, "step_index": 2}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


class Student:
    """A signed-in student who sends what a write needs."""

    def __init__(self, client: AsyncClient, csrf: str) -> None:
        self.client, self.csrf = client, csrf

    async def put(self, url: str, body: Any, operation: UUID | None = None) -> Response:
        headers = {"X-CSRF-Token": self.csrf, "Idempotency-Key": str(operation or uuid4())}
        return await self.client.put(url, json=body, headers=headers)

    async def get(self, url: str, activity: str = EXAMPLE) -> Response:
        return await self.client.get(url, params={"activity": activity})


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> Student:  # noqa: F811
    shelf.put(10, FIRST)
    shelf.put(11, SECOND)
    await shelf.load(db_session)
    await register(client)

    return Student(client, await sign_in(client))


@pytest.fixture
async def racing(a_session_per_request: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> Student:  # noqa: F811
    """A student whose requests can run at once."""
    shelf.put(10, FIRST)
    shelf.put(11, SECOND)
    await shelf.load(db_session)
    await register(a_session_per_request)

    return Student(a_session_per_request, await sign_in(a_session_per_request))


def position(sequence: int, ms: int = 12400, **more: Any) -> dict[str, Any]:
    return {
        "activity_id": EXAMPLE,
        "explanation_version": 1,
        "position_ms": ms,
        "step_index": 2,
        "client_sequence": sequence,
        **more,
    }


def sheet(base: int = 0, *typed: str, **more: Any) -> dict[str, Any]:
    return {
        "activity_id": EXAMPLE,
        "base_revision": base,
        "started_from": STARTED,
        "strokes": [STROKE],
        "typed": list(typed),
        **more,
    }


def said(answer: Response) -> tuple[int, str | None]:
    return answer.status_code, answer.json().get("code")


async def count(db: AsyncSession, what: Any) -> int:
    return await db.scalar(select(func.count()).select_from(what)) or 0


# --- position -----------------------------------------------------------------------------------------------------


async def test_a_position_is_stored_and_moves_forward_or_back(student: Student):
    assert said(await student.get(POSITION)) == (404, "no_position")

    saved = await student.put(POSITION, position(7))
    back = await student.put(POSITION, position(8, ms=2000, step_index=1))
    stored = (await student.get(POSITION)).json()

    assert saved.status_code == back.status_code == 200
    assert {name: saved.json()[name] for name in position(7)} == position(7)
    assert stored == back.json()
    assert (stored["position_ms"], stored["step_index"], stored["client_sequence"]) == (2000, 1, 8)


@pytest.mark.parametrize("sequence", [7, 6])
async def test_a_late_write_is_refused_with_the_stored_position(student: Student, sequence: int):
    await student.put(POSITION, position(7, ms=320_000))

    late = await student.put(POSITION, position(sequence, ms=490_000))

    assert said(late) == (409, "stale_position")
    assert late.json()["position"]["position_ms"] == 320_000
    assert (await student.get(POSITION)).json() == late.json()["position"]


async def test_the_same_write_again_gets_the_first_answer(student: Student):
    operation = uuid4()
    first = await student.put(POSITION, position(7), operation)
    again = await student.put(POSITION, position(7), operation)
    other = await student.put(POSITION, position(8), operation)

    assert again.json() == first.json()
    assert again.headers["Idempotency-Replayed"] == "true"
    assert said(other) == (409, "operation_id_conflict")


async def test_writes_at_the_same_moment_leave_the_last_one(racing: Student):
    answers = await asyncio.gather(*(racing.put(POSITION, position(sequence, ms=sequence)) for sequence in range(1, 9)))

    assert {answer.status_code for answer in answers} <= {200, 409}
    assert (await racing.get(POSITION)).json()["client_sequence"] == 8


async def test_each_version_of_the_explanation_has_its_own_position(student: Student):
    await student.put(POSITION, position(7, explanation_version=2))
    old = await student.put(POSITION, position(1, explanation_version=1))

    assert old.status_code == 200
    assert (await student.get(POSITION)).json()["explanation_version"] == 2


@pytest.mark.parametrize(
    "change",
    [
        {"position_ms": -1},
        {"position_ms": 10**9},
        {"step_index": -1},
        {"client_sequence": 0},
        {"client_sequence": 2**53},
        {"explanation_version": 0},
        {"explanation_version": 2**31},
        {"activity_id": "ex1"},
        {"watched": True},
    ],
)
async def test_a_position_that_makes_no_sense(student: Student, change: dict[str, Any]):
    assert (await student.put(POSITION, position(7, **change))).status_code == 422


# --- sheet --------------------------------------------------------------------------------------------------------


async def test_a_sheet_is_created_changed_and_read(student: Student, db_session: AsyncSession):
    assert said(await student.get(SHEET)) == (404, "no_sheet")

    first = await student.put(SHEET, sheet(0, "$2$"))
    second = await student.put(SHEET, sheet(1, "$2$", "$3$", started_from=None))
    stored = (await student.get(SHEET)).json()

    assert (first.status_code, first.json()["revision"]) == (200, 1)
    assert (second.status_code, second.json()["revision"]) == (200, 2)
    assert stored == {
        "activity_id": EXAMPLE,
        "revision": 2,
        "saved_at": second.json()["saved_at"],
        "started_from": None,
        "strokes": [STROKE],
        "typed": ["$2$", "$3$"],
    }
    outbox = LEDGER.outbox
    events = (await db_session.execute(select(outbox.c.event_type, outbox.c.record_id, outbox.c.record_version))).all()
    sheet_id = await db_session.scalar(select(Sheet.id))
    assert [tuple(event) for event in events] == [("SheetCreated", str(sheet_id), 1)]
    assert LEDGER in LEDGERS


async def test_a_conflict_keeps_both_copies(student: Student, db_session: AsyncSession):
    await student.put(SHEET, sheet(0, "from the phone"))

    refused = await student.put(SHEET, sheet(0, "from the laptop"))
    body = refused.json()

    assert said(refused) == (409, "sheet_conflict")
    assert (body["sheet"]["revision"], body["sheet"]["typed"]) == (1, ["from the phone"])
    assert (await student.get(SHEET)).json() == body["sheet"]
    kept = await student.client.get(f"{SHEET}/rejected-copies/{body['rejected_copy_id']}")
    assert kept.status_code == 200
    assert (kept.json()["typed"], kept.json()["base_revision"], kept.json()["started_from"]) == (
        ["from the laptop"],
        0,
        STARTED,
    )
    assert kept.json()["activity_id"] == EXAMPLE

    resolved = await student.put(SHEET, sheet(1, "from the phone", "from the laptop"))
    assert (resolved.status_code, resolved.json()["revision"]) == (200, 2)
    assert await count(db_session, RejectedSheetCopy) == 1


async def test_the_same_refused_work_is_one_copy(student: Student, db_session: AsyncSession):
    await student.put(SHEET, sheet(0, "phone"))
    operation = uuid4()

    answers = [
        await student.put(SHEET, sheet(0, "laptop"), operation),
        await student.put(SHEET, sheet(0, "laptop"), operation),
        await student.put(SHEET, sheet(0, "laptop")),
    ]
    other = await student.put(SHEET, sheet(0, "laptop", "more"))

    assert [answer.status_code for answer in answers] == [409] * 3
    assert len({answer.json()["rejected_copy_id"] for answer in answers}) == 1
    assert other.json()["rejected_copy_id"] != answers[0].json()["rejected_copy_id"]
    assert await count(db_session, RejectedSheetCopy) == 2


@pytest.mark.parametrize("base", [0, 1])
async def test_of_saves_at_the_same_moment_one_wins_and_the_rest_are_kept(racing: Student, db_session: AsyncSession, base: int):
    if base:
        await racing.put(SHEET, sheet(0, "start"))

    answers = await asyncio.gather(*(racing.put(SHEET, sheet(base, f"copy {n}")) for n in range(5)))

    assert sorted(answer.status_code for answer in answers) == [200, 409, 409, 409, 409]
    assert (await racing.get(SHEET)).json()["revision"] == base + 1
    assert await count(db_session, RejectedSheetCopy) == 4
    assert await count(db_session, Sheet) == await count(db_session, LEDGER.outbox) == 1


async def test_a_retried_save_is_one_save(student: Student):
    operation = uuid4()
    first = await student.put(SHEET, sheet(0, "a"), operation)
    again = await student.put(SHEET, sheet(0, "a"), operation)

    assert (again.status_code, again.json()) == (200, first.json())
    assert again.headers["Idempotency-Replayed"] == "true"
    assert (await student.get(SHEET)).json()["revision"] == 1
    assert said(await student.put(SHEET, sheet(0, "b"), operation)) == (409, "operation_id_conflict")


async def test_a_revision_of_a_sheet_that_is_not_there(student: Student, db_session: AsyncSession):
    assert said(await student.put(SHEET, sheet(3))) == (404, "no_sheet")
    assert await count(db_session, Sheet) == 0


@pytest.mark.parametrize(
    ("change", "limit", "maximum"),
    [
        ({"strokes": [STROKE] * (SHEET_MAX_STROKES + 1)}, "strokes", SHEET_MAX_STROKES),
        (
            {"strokes": [{"tool": "pen", "points": [{"x": 0, "y": 0, "p": 0}] * (SHEET_MAX_POINTS + 1)}]},
            "points",
            SHEET_MAX_POINTS,
        ),
        ({"typed": [""] * (SHEET_MAX_LINES + 1)}, "typed_lines", SHEET_MAX_LINES),
        ({"typed": ["x" * (SHEET_MAX_LINE_LENGTH + 1)]}, "typed_line_length", SHEET_MAX_LINE_LENGTH),
    ],
)
async def test_the_limits_say_which_one(student: Student, change: dict[str, Any], limit: str, maximum: int):
    answer = await student.put(SHEET, sheet(**change))

    assert said(answer) == (422, "sheet_limit")
    assert (answer.json()["limit"], answer.json()["maximum"], answer.json()["received"]) == (limit, maximum, maximum + 1)


async def test_a_sheet_at_every_limit_fits(student: Student):
    per_stroke = SHEET_MAX_POINTS // SHEET_MAX_STROKES
    points = [{"x": 0.1234, "y": 12.1234, "p": 0.5123}] * per_stroke
    full = sheet(strokes=[{"tool": "pen", "points": points}] * SHEET_MAX_STROKES, typed=["x" * 1000] * SHEET_MAX_LINES)

    assert (await student.put(SHEET, full)).status_code == 200


async def test_a_body_past_the_limit_is_refused_with_or_without_a_length(student: Student):
    headers = {"X-CSRF-Token": student.csrf, "Idempotency-Key": str(uuid4()), "Content-Type": "application/json"}

    async def chunks():
        for _ in range(SHEET_MAX_BYTES // 65536 + 1):
            yield b" " * 65536

    declared = await student.client.put(SHEET, content=b" " * (SHEET_MAX_BYTES + 1), headers=headers)
    streamed = await student.client.put(SHEET, content=chunks(), headers=headers)

    assert said(declared) == said(streamed) == (413, "sheet_too_large")
    assert declared.json()["maximum_bytes"] == SHEET_MAX_BYTES


@pytest.mark.parametrize(
    "change",
    [
        {"strokes": [{"tool": "crayon", "points": STROKE["points"]}]},
        {"strokes": [{"tool": "pen", "points": []}]},
        {"strokes": [{"tool": "pen", "points": [{"x": 5, "y": 0, "p": 0}]}]},
        {"strokes": [{"tool": "pen", "points": [{"x": 0, "y": 0, "p": 2}]}]},
        {"typed": ["a\0b"]},
        {"base_revision": -1},
        {"activity_id": "ex1"},
        {"board": []},
    ],
)
async def test_a_sheet_that_makes_no_sense(student: Student, change: dict[str, Any]):
    assert (await student.put(SHEET, sheet(**change))).status_code == 422


async def test_an_infinite_point_is_refused(student: Student):
    headers = {"X-CSRF-Token": student.csrf, "Idempotency-Key": str(uuid4()), "Content-Type": "application/json"}
    body = json.dumps(sheet(strokes=[{"tool": "pen", "points": [{"x": float("nan"), "y": 0, "p": 0}]}]))

    assert (await student.client.put(SHEET, content=body, headers=headers)).status_code == 422


# --- both ---------------------------------------------------------------------------------------------------------


async def test_an_activity_over_two_pages_has_one_sheet_and_one_position(student: Student, db_session: AsyncSession):
    start, later = f"{BOOK}/p010/ex1.q2", f"{BOOK}/p011/ex1.q2"
    await student.put(SHEET, sheet(0, "a", activity_id=later))
    await student.put(POSITION, position(1, activity_id=later))

    assert (await student.put(SHEET, sheet(1, "b", activity_id=start))).json()["revision"] == 2
    assert (await student.get(SHEET, later)).json() == (await student.get(SHEET, start)).json()
    assert (await student.get(SHEET, later)).json()["activity_id"] == start
    assert (await student.get(POSITION, later)).json()["activity_id"] == start
    assert await count(db_session, Sheet) == 1


async def test_an_unsolved_question_has_a_sheet(student: Student):
    question = f"{BOOK}/p011/pr1.a"

    assert (await student.put(SHEET, sheet(activity_id=question, started_from=None))).status_code == 200


@pytest.mark.parametrize("key", ["p010/nope", "p010/p1", "p099/ex1"])
async def test_no_work_on_what_the_library_does_not_have(student: Student, key: str):
    activity = f"{BOOK}/{key}"
    answers = [
        await student.get(SHEET, activity),
        await student.get(POSITION, activity),
        await student.put(SHEET, sheet(activity_id=activity)),
        await student.put(POSITION, position(1, activity_id=activity)),
    ]

    assert [said(answer) for answer in answers] == [(404, "activity_not_found")] * 4


async def test_students_do_not_meet_each_others_work(student: Student):
    await student.put(SHEET, sheet(0, "mine"))
    copy = (await student.put(SHEET, sheet(0, "mine too"))).json()["rejected_copy_id"]
    await student.put(POSITION, position(5))
    student.client.cookies.clear()
    await register(student.client, "omar_12")
    other = Student(student.client, await sign_in(student.client, "omar_12"))

    assert said(await other.get(SHEET)) == (404, "no_sheet")
    assert said(await other.get(POSITION)) == (404, "no_position")
    assert said(await other.client.get(f"{SHEET}/rejected-copies/{copy}")) == (404, "no_rejected_copy")
    assert (await other.put(SHEET, sheet(0, "other"))).json()["revision"] == 1


async def test_writes_need_a_session_a_csrf_token_and_an_operation_id(student: Student):
    for url, body in ((SHEET, sheet()), (POSITION, position(1))):
        no_token = await student.client.put(url, json=body, headers={"Idempotency-Key": str(uuid4())})
        no_operation = await student.client.put(url, json=body, headers={"X-CSRF-Token": student.csrf})
        assert no_token.status_code == 403
        assert said(no_operation) == (400, "operation_id_required")

    student.client.cookies.clear()
    for url, body in ((SHEET, sheet()), (POSITION, position(1))):
        assert (await student.put(url, body)).status_code == 401
        assert (await student.get(url)).status_code == 401
    assert (await student.client.get(f"{SHEET}/rejected-copies/{uuid4()}")).status_code == 401
