"""The board draft over HTTP, against docs/api-practice.md section 1, with a made-up example over two pages."""

from typing import Any

import pytest
from crudauth.ratelimit import MemoryRateLimiterBackend
from httpx import AsyncClient, Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.auth.setup import auth
from src.infrastructure.config.settings import settings
from src.modules.s05_library.constants import STEP_MAX_MS, STEP_MIN_MS
from src.modules.s05_library.explanation import step_duration_ms
from src.modules.s05_library.models import BookPage
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import BOOK, Shelf, record
from tests.integration.skeleton.test_students import sign_in

URL = "/api/v1/library/explanation"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


def page(number: int, elements: list[tuple[str, str, dict[str, Any]]], continues: dict[str, str]) -> dict[str, Any]:
    """A page of ``(key, type, fields)``, each under the element its key names before the last dot."""
    prefix = f"{BOOK}/p{number:03d}"
    listed, relations = [], []
    for order, (key, kind, fields) in enumerate(elements):
        parent = f"{prefix}/{key.rsplit('.', 1)[0]}" if "." in key else None
        height = 1 / len(elements)
        listed.append(
            {
                "id": f"{prefix}/{key}",
                "type": kind,
                "parent_id": parent,
                "reading_order": order,
                "bbox": [0.1, order * height, 0.9, (order + 1) * height],
                "position_source": "text_layer",
                **fields,
            }
        )
        if kind == "solution_step":
            relations.append({"type": "solution_step_of", "source": f"{prefix}/{key}", "target": parent})
    for source, target in continues.items():
        relations.append(
            {"type": "continues_on_next_page", "source": f"{prefix}/{source}", "target": f"{BOOK}/p{number + 1:03d}/{target}"}
        )

    return {**record(number), "elements": listed, "relations": relations}


FIRST = page(
    10,
    [
        ("p1", "paragraph", {"text": "نص"}),
        ("ex1", "example", {"printed_label": "مثال 1", "text": "جد الناتج:"}),
        ("ex1.q1", "question", {"number": "1", "text": "$1+1$", "result": "$2$"}),
        ("ex1.q1.s1", "solution_step", {"step_number": 1, "text": "$1+1=2$", "reason": "بالجمع"}),
        ("ex1.q2", "question", {"number": "2", "text": "$2+3+4$"}),
        ("ex1.q2.s1", "solution_step", {"step_number": 1, "text": "$=5+4$", "unresolved": "SECRET NOTE"}),
    ],
    {"ex1": "ex1", "ex1.q2": "ex1.q2"},
)
SECOND = page(
    11,
    [
        ("ex1", "example", {}),
        ("ex1.q2", "question", {"number": "2", "result": "$9$"}),
        ("ex1.q2.s2", "solution_step", {"step_number": 2, "text": "$=9$", "reason": "بالجمع"}),
        ("ex1.q3", "question", {"number": "3", "text": "$7-7$", "result": "$0$"}),
        ("ex1.q3.s1", "solution_step", {"step_number": 1, "text": "$0$"}),
        ("pr1", "practice", {"text": "تدريب"}),
        ("pr1.a", "question", {"number": "a", "text": "$8-1$"}),
    ],
    {},
)


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> AsyncClient:
    shelf.put(10, FIRST)
    shelf.put(11, SECOND)
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    return client


async def ask(client: AsyncClient, key: str) -> Response:
    return await client.get(URL, params={"activity": f"{BOOK}/{key}"})


@pytest.mark.parametrize("key", ["p010/ex1", "p011/ex1"])
async def test_an_example_over_two_pages_is_one_explanation_from_either_page(student: AsyncClient, key: str):
    answer = await ask(student, key)
    body = answer.json()

    assert answer.status_code == 200
    assert (body["activity_id"], body["status"], body["version"]) == (f"{BOOK}/p010/ex1", "board_draft", 1)
    assert (body["has_voice"], body["review_status"], body["not_prepared_reason"]) == (False, "unreviewed", None)
    assert (body["question"], body["result"]) == ("جد الناتج:", None)
    assert [(step["index"], step["id"].split("/", 1)[1], step["question_id"].split("/", 1)[1]) for step in body["steps"]] == [
        (1, "p010/ex1.q1.s1", "p010/ex1.q1"),
        (2, "p010/ex1.q2.s1", "p010/ex1.q2"),
        (3, "p011/ex1.q2.s2", "p010/ex1.q2"),
        (4, "p011/ex1.q3.s1", "p011/ex1.q3"),
    ]
    assert body["questions"] == [
        {"id": f"{BOOK}/p010/ex1.q1", "number": "1", "text": "$1+1$", "result": "$2$"},
        {"id": f"{BOOK}/p010/ex1.q2", "number": "2", "text": "$2+3+4$", "result": "$9$"},
        {"id": f"{BOOK}/p011/ex1.q3", "number": "3", "text": "$7-7$", "result": "$0$"},
    ]


async def test_what_the_steps_say_is_what_the_book_prints(student: AsyncClient):
    answer = await ask(student, "p010/ex1")
    steps = answer.json()["steps"]

    assert [(step["text"], step["reason"]) for step in steps] == [
        ("$1+1=2$", "بالجمع"),
        ("$=5+4$", None),
        ("$=9$", "بالجمع"),
        ("$0$", None),
    ]
    assert [step["unresolved"] for step in steps] == [None, "unsettled", None, None]
    assert "SECRET" not in answer.text


async def test_the_clock_has_no_gaps(student: AsyncClient):
    body = (await ask(student, "p010/ex1")).json()

    assert body["steps"][0]["start_ms"] == 0
    assert [step["start_ms"] for step in body["steps"][1:]] == [step["end_ms"] for step in body["steps"][:-1]]
    assert body["steps"][-1]["end_ms"] == body["duration_ms"]


async def test_no_explanation_is_recorded_yet(student: AsyncClient):
    """The player takes both addresses (D269), and plays the steps in place of a recording while they are null."""
    body = (await ask(student, "p010/ex1")).json()

    assert (body["video_url"], body["captions_url"]) == (None, None)


@pytest.mark.parametrize("key", ["p010/ex1.q2", "p011/ex1.q2"])
async def test_one_question_over_two_pages(student: AsyncClient, key: str):
    body = (await ask(student, key)).json()

    assert (body["activity_id"], body["question"], body["result"]) == (f"{BOOK}/p010/ex1.q2", "جد الناتج: $2+3+4$", "$9$")
    assert [step["text"] for step in body["steps"]] == ["$=5+4$", "$=9$"]
    assert {step["question_id"] for step in body["steps"]} == {f"{BOOK}/p010/ex1.q2"}
    assert body["questions"] == []


async def test_a_question_on_the_second_page_keeps_the_statement_of_the_first(student: AsyncClient):
    body = (await ask(student, "p011/ex1.q3")).json()

    assert (body["activity_id"], body["question"]) == (f"{BOOK}/p011/ex1.q3", "جد الناتج: $7-7$")


async def test_an_example_without_numbered_questions(student: AsyncClient):
    body = (await ask(student, "p012/ex1")).json()

    assert (body["status"], body["question"], body["result"], body["questions"]) == ("board_draft", "جد الناتج", "$4$", [])
    assert [step["question_id"] for step in body["steps"]] == [None]


async def test_an_unsolved_question_is_not_prepared(student: AsyncClient):
    assert (await ask(student, "p011/pr1.a")).json() == {
        "activity_id": f"{BOOK}/p011/pr1.a",
        "status": "not_prepared",
        "not_prepared_reason": "no_steps",
        "version": None,
        "review_status": None,
        "duration_ms": None,
        "question": None,
        "has_voice": False,
        "video_url": None,
        "captions_url": None,
        "questions": [],
        "steps": [],
        "result": None,
    }


@pytest.mark.parametrize(
    ("missing", "keys"),
    [(11, ["p010/ex1", "p010/ex1.q2"]), (10, ["p011/ex1", "p011/ex1.q2", "p011/ex1.q3"])],
)
async def test_an_activity_with_a_page_missing_is_not_shown_in_part(
    client: AsyncClient, shelf: Shelf, db_session: AsyncSession, missing: int, keys: list[str]
):
    shelf.put(10, FIRST)
    shelf.put(11, SECOND)
    (shelf.records / f"{BOOK}-p{missing:03d}.json").unlink()
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    for key in keys:
        body = (await ask(client, key)).json()
        assert (body["status"], body["not_prepared_reason"], body["steps"]) == ("not_prepared", "page_missing", []), key


async def test_a_question_whole_on_its_page_is_shown_though_the_example_goes_on(
    client: AsyncClient, shelf: Shelf, db_session: AsyncSession
):
    shelf.put(10, FIRST)
    (shelf.records / f"{BOOK}-p011.json").unlink()
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    assert (await ask(client, "p010/ex1.q1")).json()["status"] == "board_draft"


async def test_a_reloaded_page_is_another_version(student: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    changed = {**SECOND, "reader": "another"}
    shelf.put(11, changed)
    await shelf.load(db_session)

    assert (await ask(student, "p010/ex1")).json()["version"] == 2
    assert (await ask(student, "p010/ex1.q1")).json()["version"] == 1


async def test_reviewed_only_when_every_page_is(student: AsyncClient, db_session: AsyncSession):
    await db_session.execute(update(BookPage).where(BookPage.pdf_page == 10).values(review_status="reviewed"))
    await db_session.commit()

    assert (await ask(student, "p010/ex1")).json()["review_status"] == "unreviewed"
    assert (await ask(student, "p010/ex1.q1")).json()["review_status"] == "reviewed"


@pytest.mark.parametrize("key", ["p010/nope", "p010/p1", "p011/pr1", "p010/ex1.q1.s1", "p013/ex1"])
async def test_what_is_not_an_activity(student: AsyncClient, key: str):
    answer = await ask(student, key)

    assert (answer.status_code, answer.json()["code"]) == (404, "activity_not_found")


@pytest.mark.parametrize("activity", ["", "ex1", "../p010/ex1", "A/p1/ex1", f"{BOOK}/p010/{'a' * 100}"])
async def test_an_id_no_activity_can_have(student: AsyncClient, activity: str):
    assert (await student.get(URL, params={"activity": activity})).status_code == 422
    assert (await student.get(URL)).status_code == 422


async def test_a_session_is_required(client: AsyncClient):
    assert (await ask(client, "p010/ex1")).status_code == 401


def test_a_step_stays_between_the_bounds_and_longer_maths_longer():
    assert step_duration_ms("$0$", None) == STEP_MIN_MS
    assert step_duration_ms("$" + "x+" * 500 + "$", "س" * 900) == STEP_MAX_MS
    assert step_duration_ms(r"$\frac{x+1}{2}+y=10$", None) > step_duration_ms("$x+y=10$", None)
    assert step_duration_ms(r"$\sin x+a+b+c+d+e$", None) == step_duration_ms(r"$\operatorname x+a+b+c+d+e$", None)


async def test_its_words_count_as_the_pages_they_are_printed_on(student: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    """Two pages for an example over two, once however often it is asked for."""
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 2)
    for _ in range(2):
        assert (await ask(student, "p010/ex1")).status_code == 200
    assert (await student.get(f"/api/v1/library/books/{BOOK}/pages/11")).status_code == 200
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 1)
    monkeypatch.setattr(auth.runtime, "rate_limiter", MemoryRateLimiterBackend())

    refused = await ask(student, "p010/ex1")
    assert (refused.status_code, refused.json()["code"]) == (429, "pages_of_the_day_reached")
    assert "steps" not in refused.json()
