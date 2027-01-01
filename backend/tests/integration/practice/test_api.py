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
from src.modules.s08_practice.models import ArchivedSheet, RejectedSheetCopy, Sheet
from src.wiring.events import LEDGERS
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.integration.library.test_explanation import FIRST, SECOND
from tests.integration.skeleton.test_students import sign_in

POSITION = "/api/v1/practice/explanation-position"
SHEET = "/api/v1/practice/sheet"
NEW, RESTORE, ARCHIVED = f"{SHEET}/new", f"{SHEET}/restore", f"{SHEET}/archived"
EXAMPLE = f"{BOOK}/p010/ex1"
STROKE = {"tool": "pen", "points": [{"x": 0.12, "y": 0.3, "p": 0.5}]}
STARTED = {"explanation_version": 1, "position_ms": 12400, "step_index": 2}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


class Student:
    """A signed-in student who sends what a write needs."""

    def __init__(self, client: AsyncClient, csrf: str) -> None:
        self.client, self.csrf = client, csrf

    async def put(self, url: str, body: Any, operation: UUID | None = None) -> Response:
        return await self.send("PUT", url, body, operation)

    async def post(self, url: str, body: Any, operation: UUID | None = None) -> Response:
        return await self.send("POST", url, body, operation)

    async def send(self, method: str, url: str, body: Any, operation: UUID | None) -> Response:
        headers = {"X-CSRF-Token": self.csrf, "Idempotency-Key": str(operation or uuid4())}
        return await self.client.request(method, url, json=body, headers=headers)

    async def get(self, url: str, activity: str = EXAMPLE) -> Response:
        return await self.client.get(url, params={"activity": activity})


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> Student:  # noqa: F811
    shelf.put(10, FIRST)
    shelf.put(11, SECOND)
    await shelf.load(db_session)
    await subscribed(client, db_session)

    return Student(client, await sign_in(client))


@pytest.fixture
async def racing(a_session_per_request: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> Student:  # noqa: F811
    """A student whose requests can run at once."""
    shelf.put(10, FIRST)
    shelf.put(11, SECOND)
    await shelf.load(db_session)
    await subscribed(a_session_per_request, db_session)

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
        {"strokes": [{"tool": "pen", "points": [{"x": 21, "y": 0, "p": 0}]}]},
        {"strokes": [{"tool": "pen", "points": [{"x": 0, "y": 101, "p": 0}]}]},
        {"strokes": [{**STROKE, "color": "#ff0000"}]},
        {"strokes": [{**STROKE, "width": 12}]},
        {"strokes": [{**STROKE, "picture": "data:image/png;base64,AAAA"}]},
        {"strokes": [{"tool": "pen", "points": [{"x": 0, "y": 0, "p": 2}]}]},
        {"typed": ["a\0b"]},
        {"base_revision": -1},
        {"activity_id": "ex1"},
        {"board": []},
    ],
)
async def test_a_sheet_that_makes_no_sense(student: Student, change: dict[str, Any]):
    assert (await student.put(SHEET, sheet(**change))).status_code == 422


async def test_ink_of_the_board_comes_back_as_it_was_written(student: Student):
    """D268: a colour by its name, two widths, what is set aside, and writing on every side of the first column."""
    board = [
        {"tool": "pen", "points": [{"x": -3.5, "y": -2.25, "p": 0.5}, {"x": 7.125, "y": 40, "p": 1}], "color": "rose"},
        {**STROKE, "color": "green", "width": "bold", "draft": True},
    ]
    old = [STROKE, {**STROKE, "tool": "eraser"}]

    saved = await student.put(SHEET, sheet(strokes=[*old, *board]))

    assert saved.status_code == 200
    # An older stroke gains no fields, so the same old sheet put away twice is still one (its content is hashed).
    assert (await student.get(SHEET)).json()["strokes"] == [*old, *board]


async def test_an_infinite_point_is_refused(student: Student):
    headers = {"X-CSRF-Token": student.csrf, "Idempotency-Key": str(uuid4()), "Content-Type": "application/json"}
    body = json.dumps(sheet(strokes=[{"tool": "pen", "points": [{"x": float("nan"), "y": 0, "p": 0}]}]))

    assert (await student.client.put(SHEET, content=body, headers=headers)).status_code == 422


# --- a new sheet, and the ones put away --------------------------------------------------------------------------


ASKED = {"activity_id": EXAMPLE}


async def archived(student: Student) -> list[dict[str, Any]]:
    answer = await student.get(ARCHIVED)
    assert answer.status_code == 200
    return answer.json()["archived_sheets"]


async def restore(student: Student, sheet_id: str, operation: UUID | None = None) -> Response:
    return await student.post(RESTORE, {"archived_sheet_id": sheet_id}, operation)


async def test_a_new_sheet_is_clean_and_the_old_one_comes_back_whole(student: Student, db_session: AsyncSession):
    await student.put(SHEET, sheet(0, "old"))
    old = (await student.get(SHEET)).json()

    cleared = await student.post(NEW, ASKED)
    clean = (await student.get(SHEET)).json()
    [kept] = await archived(student)

    assert cleared.status_code == 200
    assert cleared.json() == {"activity_id": EXAMPLE, "revision": 2, "archived_sheet_id": kept["id"]}
    assert (clean["revision"], clean["started_from"], clean["strokes"], clean["typed"]) == (2, None, [], [])
    assert (kept["saved_at"], kept["restored_at"]) == (old["saved_at"], None)

    assert (await student.put(SHEET, sheet(2, "new", started_from=None))).json()["revision"] == 3
    restored = await restore(student, kept["id"])
    back = (await student.get(SHEET)).json()
    newest, oldest = await archived(student)

    assert restored.json() == {"activity_id": EXAMPLE, "revision": 4, "archived_sheet_id": newest["id"]}
    assert (back["started_from"], back["strokes"], back["typed"]) == (STARTED, [STROKE], ["old"])
    assert oldest["id"] == kept["id"]
    assert oldest["restored_at"] is not None
    assert newest["restored_at"] is None

    # The newer work comes back the same way, and going to and fro adds no rows.
    await restore(student, newest["id"])
    assert (await student.get(SHEET)).json()["typed"] == ["new"]
    assert [one["id"] for one in await archived(student)] == [kept["id"], newest["id"]]
    assert await count(db_session, ArchivedSheet) == 2
    outbox = LEDGER.outbox
    events = await db_session.execute(select(outbox.c.event_type, outbox.c.record_version).order_by(outbox.c.position))
    assert [tuple(event) for event in events] == [
        ("SheetCreated", 1),
        ("SheetCleared", 2),
        ("SheetRestored", 4),
        ("SheetRestored", 5),
    ]


async def test_work_changed_after_it_came_back_is_a_sheet_of_its_own(student: Student):
    await student.put(SHEET, sheet(0, "old"))
    first = (await student.post(NEW, ASKED)).json()["archived_sheet_id"]
    await restore(student, first)
    await student.put(SHEET, sheet(3, "old", "and more"))

    second = (await student.post(NEW, ASKED)).json()["archived_sheet_id"]

    assert [one["id"] for one in await archived(student)] == [second, first]
    await restore(student, first)
    assert (await student.get(SHEET)).json()["typed"] == ["old"]


async def test_a_new_sheet_with_nothing_to_put_away(student: Student, db_session: AsyncSession):
    never = await student.post(NEW, ASKED)
    assert never.json() == {"activity_id": EXAMPLE, "revision": 0, "archived_sheet_id": None}
    assert await count(db_session, Sheet) == 0

    # Only the place it began at: no work, but the clean sheet does not keep it.
    await student.put(SHEET, sheet(0, strokes=[]))
    first, again = await student.post(NEW, ASKED), await student.post(NEW, ASKED)

    assert (await student.get(SHEET)).json()["started_from"] is None
    assert first.json() == again.json() == {"activity_id": EXAMPLE, "revision": 2, "archived_sheet_id": None}
    assert await archived(student) == []


async def test_a_retried_new_sheet_or_restore_happens_once(student: Student, db_session: AsyncSession):
    await student.put(SHEET, sheet(0, "old"))
    clear, back = uuid4(), uuid4()

    first = await student.post(NEW, ASKED, clear)
    await student.put(SHEET, sheet(2, "new"))
    again = await student.post(NEW, ASKED, clear)

    assert again.json() == first.json()
    assert again.headers["Idempotency-Replayed"] == "true"
    assert (await student.get(SHEET)).json()["typed"] == ["new"]

    old = first.json()["archived_sheet_id"]
    restored, replayed = await restore(student, old, back), await restore(student, old, back)
    assert replayed.json() == restored.json()
    assert (await student.get(SHEET)).json()["revision"] == 4
    assert await count(db_session, ArchivedSheet) == 2

    question = {"activity_id": f"{BOOK}/p011/pr1.a"}
    assert said(await student.post(NEW, question, clear)) == (409, "operation_id_conflict")


async def test_a_save_built_on_the_sheet_before_is_a_conflict(student: Student):
    await student.put(SHEET, sheet(0, "old"))
    await student.post(NEW, ASKED)

    late = await student.put(SHEET, sheet(1, "late"))

    assert said(late) == (409, "sheet_conflict")
    kept = await student.client.get(f"{SHEET}/rejected-copies/{late.json()['rejected_copy_id']}")
    assert kept.json()["typed"] == ["late"]


async def test_new_sheets_and_a_save_at_the_same_moment_lose_nothing(racing: Student, db_session: AsyncSession):
    await racing.put(SHEET, sheet(0, "old"))

    *cleared, saved = await asyncio.gather(*(racing.post(NEW, ASKED) for _ in range(4)), racing.put(SHEET, sheet(1, "late")))

    assert {answer.status_code for answer in cleared} == {200}
    assert saved.status_code in (200, 409)
    everywhere = [
        *(await db_session.scalars(select(ArchivedSheet.content))),
        *(await db_session.scalars(select(RejectedSheetCopy.content))),
        *(await db_session.scalars(select(Sheet.content))),
    ]
    typed = [one["typed"] for one in everywhere]
    assert ["late"] in typed
    # Either it was put away, or the student's own save on it came first and replaced it.
    assert ["old"] in typed or saved.status_code == 200


async def test_an_activity_over_two_pages_has_one_archive(student: Student):
    start, later = f"{BOOK}/p010/ex1.q2", f"{BOOK}/p011/ex1.q2"
    await student.put(SHEET, sheet(0, "a", activity_id=start))

    assert (await student.post(NEW, {"activity_id": later})).json()["activity_id"] == start
    lists = [(await student.get(ARCHIVED, one)).json() for one in (start, later)]
    assert lists[0] == lists[1]
    assert len(lists[0]["archived_sheets"]) == 1


async def test_archived_sheets_are_the_students_own(student: Student, db_session: AsyncSession):
    await student.put(SHEET, sheet(0, "mine"))
    mine = (await student.post(NEW, ASKED)).json()["archived_sheet_id"]
    student.client.cookies.clear()
    await subscribed(student.client, db_session, "omar_12")
    other = Student(student.client, await sign_in(student.client, "omar_12"))
    await other.put(SHEET, sheet(0, "other"))

    assert await archived(other) == []
    assert said(await restore(other, mine)) == (404, "no_archived_sheet")
    assert (await other.get(SHEET)).json()["typed"] == ["other"]
    assert said(await restore(other, str(uuid4()))) == (404, "no_archived_sheet")


async def test_the_new_sheet_endpoints_refuse_what_the_others_do(student: Student):
    nothing = {"activity_id": f"{BOOK}/p010/nope"}
    assert said(await student.post(NEW, nothing)) == (404, "activity_not_found")
    assert said(await student.get(ARCHIVED, nothing["activity_id"])) == (404, "activity_not_found")
    assert (await student.post(NEW, {**ASKED, "typed": []})).status_code == 422

    writes = ((NEW, ASKED), (RESTORE, {"archived_sheet_id": str(uuid4())}))
    for url, body in writes:
        no_token = await student.client.post(url, json=body, headers={"Idempotency-Key": str(uuid4())})
        no_operation = await student.client.post(url, json=body, headers={"X-CSRF-Token": student.csrf})
        assert no_token.status_code == 403
        assert said(no_operation) == (400, "operation_id_required")
    student.client.cookies.clear()
    for url, body in writes:
        assert (await student.post(url, body)).status_code == 401
    assert (await student.get(ARCHIVED)).status_code == 401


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


async def test_students_do_not_meet_each_others_work(student: Student, db_session: AsyncSession):
    await student.put(SHEET, sheet(0, "mine"))
    copy = (await student.put(SHEET, sheet(0, "mine too"))).json()["rejected_copy_id"]
    await student.put(POSITION, position(5))
    student.client.cookies.clear()
    await subscribed(student.client, db_session, "omar_12")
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
