"""Hints, opened solutions, places in the books and a lesson's work over HTTP, against docs/api-practice.md."""

import json
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library.load import load
from src.modules.s08_practice.ledger import LEDGER
from src.modules.s08_practice.models import HelpOpening
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import BOOK, META, Shelf, png, record, shelf  # noqa: F401
from tests.integration.practice.test_api import Student, position, said, sheet
from tests.integration.skeleton.test_students import sign_in

PRACTICE = "/api/v1/practice"
HINTS, OPEN = f"{PRACTICE}/hints", f"{PRACTICE}/hints/open"
SOLUTIONS = f"{PRACTICE}/solutions/opened"
PLACE, PLACES = f"{PRACTICE}/book-place", f"{PRACTICE}/book-places"
WORK = f"{PRACTICE}/lesson-work"
WORKBOOK = "TEST_WB1"
EXAMPLE, QUESTION, OTHER = f"{BOOK}/p010/ex1", f"{BOOK}/p010/q1", f"{BOOK}/p011/q1"
SOLUTION = {"source": "platform", "result": "$4$"}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def fill(shelf: Shelf, db: AsyncSession, second_hint: str = "تلميح ثانٍ") -> None:  # noqa: F811
    """The student book with a solution under two questions and hints under one, and a one-page workbook."""
    shelf.book_meta.write_text(json.dumps([META, {**META, "id": WORKBOOK, "kind": "workbook"}]))
    page = json.loads(json.dumps(record(5)).replace(BOOK, WORKBOOK))
    page["sections"] = []
    name = f"{WORKBOOK}-p005"
    (shelf.records / f"{name}.json").write_text(json.dumps(page))
    (shelf.pages / f"{name}.png").write_bytes(png())
    solutions, hints = shelf.book_meta.parent / "solutions.json", shelf.book_meta.parent / "hints.json"
    solutions.write_text(json.dumps({QUESTION: SOLUTION, OTHER: SOLUTION}))
    hints.write_text(json.dumps({QUESTION: [{"level": 1, "text": "تلميح أول"}, {"level": 2, "text": second_hint}]}))
    await load(
        db,
        records=shelf.records,
        pages=shelf.pages,
        book_meta=shelf.book_meta,
        storage=shelf.storage,
        solutions=solutions,
        hints=hints,
    )


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> Student:  # noqa: F811
    await fill(shelf, db_session)
    await subscribed(client, db_session)

    return Student(client, await sign_in(client))


async def another(student: Student, db: AsyncSession) -> Student:
    await subscribed(student.client, db, "other_1")
    return Student(student.client, await sign_in(student.client, username="other_1"))


async def ask(student: Student, level: int, activity: str = QUESTION, **more: Any) -> Response:
    return await student.post(OPEN, {"activity_id": activity, "level": level}, **more)


def texts(answer: Response) -> list[str]:
    return [hint["text"] for hint in answer.json()["opened"]]


async def opened(db: AsyncSession) -> int:
    return await db.scalar(select(func.count()).select_from(HelpOpening)) or 0


# --- hints --------------------------------------------------------------------------------------------------------


async def test_hints_come_one_at_a_time_and_only_when_asked(student: Student, db_session: AsyncSession):
    before = await student.get(HINTS, QUESTION)
    assert before.json() == {"activity_id": QUESTION, "prepared": 2, "opened": []}
    assert "تلميح" not in before.text

    assert said(await ask(student, 2)) == (409, "hint_out_of_order")
    first = await ask(student, 1)
    assert (first.status_code, texts(first), "تلميح ثانٍ" in first.text) == (200, ["تلميح أول"], False)
    second = await ask(student, 2)
    assert texts(second) == ["تلميح أول", "تلميح ثانٍ"]
    assert (await ask(student, 3)).status_code == 422

    # Opening it again, or coming back, starts no new count.
    assert (await ask(student, 1)).json() == second.json()
    assert (await student.get(HINTS, QUESTION)).json() == second.json()
    assert await opened(db_session) == 2
    outbox = LEDGER.outbox
    events = await db_session.scalar(select(func.count()).where(outbox.c.event_type == "HelpOpened"))
    assert events == 2


async def test_the_same_request_again_gets_the_first_answer(student: Student):
    operation = uuid4()
    first = await ask(student, 1, operation=operation)
    again = await ask(student, 1, operation=operation)

    assert again.json() == first.json()
    assert again.headers["Idempotency-Replayed"] == "true"


async def test_no_hints_and_no_such_question(student: Student):
    assert (await student.get(HINTS, OTHER)).json() == {"activity_id": OTHER, "prepared": 0, "opened": []}
    assert said(await ask(student, 1, OTHER)) == (404, "no_hints")
    assert said(await student.get(HINTS, f"{BOOK}/p010/nope")) == (404, "activity_not_found")
    assert said(await ask(student, 1, f"{BOOK}/p010/nope")) == (404, "activity_not_found")


async def test_a_changed_hint_is_shown_as_it_is_now(
    student: Student,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
):
    await ask(student, 1)
    await fill(shelf, db_session, second_hint="تلميح معدّل")

    assert texts(await ask(student, 2)) == ["تلميح أول", "تلميح معدّل"]
    versions = await db_session.scalars(select(HelpOpening.content_version).order_by(HelpOpening.help))
    assert list(versions) == [1, 2]


# --- solutions ----------------------------------------------------------------------------------------------------


async def test_opened_solutions_are_recorded_once(student: Student, db_session: AsyncSession):
    both = await student.post(SOLUTIONS, {"activity_ids": [QUESTION, OTHER]})
    again = await student.post(SOLUTIONS, {"activity_ids": [OTHER, OTHER]})

    assert (both.status_code, both.json(), again.json()) == (200, {"recorded": 2}, {"recorded": 0})
    assert await opened(db_session) == 2


async def test_a_question_without_a_solution_records_nothing(student: Student, db_session: AsyncSession):
    answer = await student.post(SOLUTIONS, {"activity_ids": [QUESTION, f"{BOOK}/p012/q1"]})

    assert said(answer) == (404, "no_solution")
    assert (await student.post(SOLUTIONS, {"activity_ids": []})).status_code == 422
    assert await opened(db_session) == 0


# --- places -------------------------------------------------------------------------------------------------------


async def test_each_book_keeps_its_own_place(student: Student, db_session: AsyncSession):
    assert (await student.client.get(PLACES)).json() == {"places": []}

    await student.put(PLACE, {"book_id": BOOK, "page": 10})
    await student.put(PLACE, {"book_id": WORKBOOK, "page": 5})
    saved = await student.put(PLACE, {"book_id": BOOK, "page": 11, "activity_id": OTHER, "view": "sheet"})

    assert saved.status_code == 200
    place = saved.json()
    assert place == {
        "book_id": BOOK,
        "page": 11,
        "printed_page_number": "9",
        "lesson_name": "درس",
        "activity_id": OTHER,
        "view": "sheet",
        "saved_at": place["saved_at"],
    }
    listed = (await student.client.get(PLACES)).json()["places"]
    assert listed[0] == place
    assert [(one["book_id"], one["page"], one["lesson_name"]) for one in listed] == [(BOOK, 11, "درس"), (WORKBOOK, 5, None)]

    assert (await (await another(student, db_session)).client.get(PLACES)).json() == {"places": []}


@pytest.mark.parametrize(
    ("body", "answer"),
    [
        ({"book_id": "NOPE", "page": 1}, (404, "book_not_found")),
        ({"book_id": BOOK, "page": 30}, (404, "page_not_prepared")),
        ({"book_id": BOOK, "page": 10, "activity_id": f"{BOOK}/p010/f1.a", "view": "question"}, (404, "activity_not_found")),
        ({"book_id": BOOK, "page": 10, "activity_id": OTHER, "view": "question"}, (422, None)),
        ({"book_id": BOOK, "page": 10, "activity_id": QUESTION}, (422, None)),
        ({"book_id": BOOK, "page": 0}, (422, None)),
        ({"book_id": BOOK, "page": 10, "view": "elsewhere", "activity_id": QUESTION}, (422, None)),
    ],
)
async def test_a_place_must_be_somewhere(student: Student, body: dict[str, Any], answer: tuple[int, str | None]):
    assert said(await student.put(PLACE, body)) == answer
    assert (await student.client.get(PLACES)).json() == {"places": []}


# --- the lesson's work --------------------------------------------------------------------------------------------


async def work_of(student: Student) -> dict[str, dict[str, Any]]:
    answer = await student.client.get(WORK, params={"book": BOOK, "first_page": 10})
    assert answer.status_code == 200
    assert (answer.json()["book_id"], answer.json()["first_page"]) == (BOOK, 10)

    return {one["activity_id"]: one for one in answer.json()["activities"]}


async def test_the_work_of_a_lesson_is_what_was_recorded(student: Student, db_session: AsyncSession):
    fresh = await work_of(student)
    assert list(fresh) == [f"{BOOK}/p{page:03d}/{key}" for page in (10, 11, 12) for key in ("ex1", "q1")]
    nothing = {"explanation": None, "hints_opened": 0, "solution_opened": False, "sheet_written": False}
    assert fresh[EXAMPLE] == {
        "activity_id": EXAMPLE,
        "page": 10,
        "kind": "example",
        "label": "مثال 1",
        "number": None,
        "box": [0.1, 0.11, 0.9, 0.19],
        **nothing,
    }
    assert fresh[QUESTION] == {
        "activity_id": QUESTION,
        "page": 10,
        "kind": "question",
        "label": None,
        "number": "7",
        "box": pytest.approx([0.1, 0.31, 0.9, 0.39]),
        **nothing,
    }

    await student.put(f"{PRACTICE}/explanation-position", position(1, ms=10))
    await ask(student, 1)
    await student.post(SOLUTIONS, {"activity_ids": [OTHER]})
    await student.put(f"{PRACTICE}/sheet", sheet(0, "x", activity_id=QUESTION))
    await student.put(f"{PRACTICE}/sheet", sheet(0, activity_id=OTHER, strokes=[], started_from=None))
    done = await work_of(student)

    assert done[EXAMPLE] == {**fresh[EXAMPLE], "explanation": "opened"}
    assert done[QUESTION] == {**fresh[QUESTION], "hints_opened": 1, "sheet_written": True}
    # A sheet that was only opened is not written on.
    assert done[OTHER] == {**fresh[OTHER], "solution_opened": True}

    # Work put away for a clean sheet is still work.
    await student.post(f"{PRACTICE}/sheet/new", {"activity_id": QUESTION})
    assert (await work_of(student))[QUESTION]["sheet_written"] is True

    assert await work_of(await another(student, db_session)) == fresh


async def test_an_explanation_watched_to_its_end_stays_finished(student: Student):
    explanation = (await student.client.get("/api/v1/library/explanation", params={"activity": EXAMPLE})).json()
    url = f"{PRACTICE}/explanation-position"

    await student.put(url, position(1, ms=explanation["duration_ms"]))
    await student.put(url, position(2, ms=0))
    assert (await student.get(url)).json()["position_ms"] == 0
    assert (await work_of(student))[EXAMPLE]["explanation"] == "finished"

    # A refused write moves nothing, and an end reached in another version is not the end of this one.
    late = await student.put(url, position(1, ms=1, activity_id=f"{BOOK}/p011/ex1", explanation_version=9))
    assert late.status_code == 200
    assert (await work_of(student))[f"{BOOK}/p011/ex1"]["explanation"] == "opened"


async def test_a_new_version_of_an_explanation_keeps_the_old_place_beside_it(
    student: Student,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
):
    """What the web needs to say «تغيّر هذا الشرح من آخر مرة» (D228)."""
    url = f"{PRACTICE}/explanation-position"
    await student.put(url, position(5, ms=3000))
    page = record(10)
    next(one for one in page["elements"] if one["type"] == "solution_step")["text"] = "$2+2=4+0$"
    shelf.put(10, page)
    await fill(shelf, db_session)

    now = (await student.client.get("/api/v1/library/explanation", params={"activity": EXAMPLE})).json()
    assert now["version"] == 2
    assert (await student.get(url)).json()["explanation_version"] == 1
    assert (await student.put(url, position(1, ms=100, explanation_version=2))).status_code == 200
    stored = (await student.get(url)).json()
    assert (stored["explanation_version"], stored["position_ms"]) == (2, 100)


async def test_activities_are_named_and_counted_as_on_the_page(
    client: AsyncClient,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
):
    page = record(10)
    prefix = f"{BOOK}/p010"
    order = 8

    def add(key: str, kind: str, **more: Any) -> None:
        nonlocal order
        page["elements"].append(
            {
                "id": f"{prefix}/{key}",
                "type": kind,
                "reading_order": order,
                "bbox": [0.1, 0.9, 0.9, 0.95],
                "position_source": "text_layer",
                **more,
            }
        )
        order += 1

    add("h1", "heading", level=1, text="عنوان الدرس")
    add("q2", "question", text="سؤال")
    add("h2", "heading", level=2, text="مسألة")
    add("q3", "question", text="سؤال")
    add("pr1", "practice", printed_label="أتدرّب")
    add("pr1.q1", "question", parent_id=f"{prefix}/pr1", number="1", text="سؤال")
    # A rule worked out in the lesson has no buttons, so it is not counted.
    add("demo1", "example", text="برهان")
    add("ex1.q1", "question", parent_id=f"{prefix}/ex1", number="1", text="سؤال")
    page["relations"].append({"type": "continues_on_next_page", "source": f"{prefix}/ex1", "target": f"{BOOK}/p011/ex1"})
    shelf.put(10, page)
    await fill(shelf, db_session)
    await subscribed(client, db_session)
    student = Student(client, await sign_in(client))

    activities = await work_of(student)

    named = [(key.split("/", 1)[1], one["label"], one["number"]) for key, one in activities.items()]
    assert named[:7] == [
        ("p010/q1", None, "7"),
        ("p010/q2", None, None),
        ("p010/q3", "مسألة", None),
        ("p010/pr1.q1", "أتدرّب", "1"),
        # The example has one numbered part, which stands for it. Its end on page 11 is not another one.
        ("p010/ex1.q1", "مثال 1", "1"),
        ("p011/q1", None, "7"),
        ("p012/ex1", "مثال 1", None),
    ]
    assert activities[f"{prefix}/ex1.q1"]["kind"] == "example"


async def test_no_such_lesson(student: Student):
    for book, page, code in ((BOOK, 11, "lesson_not_found"), ("NOPE", 10, "book_not_found")):
        assert said(await student.client.get(WORK, params={"book": book, "first_page": page})) == (404, code)


# --- sessions -----------------------------------------------------------------------------------------------------


async def test_everything_needs_a_session_and_writes_need_their_headers(student: Student):
    writes: tuple[tuple[str, str, dict[str, Any]], ...] = (
        ("POST", OPEN, {"activity_id": QUESTION, "level": 1}),
        ("POST", SOLUTIONS, {"activity_ids": [QUESTION]}),
        ("PUT", PLACE, {"book_id": BOOK, "page": 10}),
    )
    for method, url, body in writes:
        no_id = await student.client.request(method, url, json=body, headers={"X-CSRF-Token": student.csrf})
        assert said(no_id) == (400, "operation_id_required")
        no_csrf = await student.client.request(method, url, json=body, headers={"Idempotency-Key": str(uuid4())})
        assert no_csrf.status_code == 403

    student.client.cookies.clear()
    reads = (f"{HINTS}?activity={QUESTION}", PLACES, f"{WORK}?book={BOOK}&first_page=10", f"/api/v1/library/books/{BOOK}/pages")
    for url in reads:
        assert (await student.client.get(url)).status_code == 401
    for method, url, body in writes:
        answer = await student.client.request(method, url, json=body, headers={"Idempotency-Key": str(uuid4())})
        assert answer.status_code == 401
