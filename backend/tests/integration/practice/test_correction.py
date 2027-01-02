"""«صحّح حلّي» over HTTP, against docs/api-practice.md section 3.2. No real model is called, and none can be."""

import json
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.interfaces.main import app
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s08_practice.ledger import LEDGER
from src.modules.s08_practice.routes import sheet_reader
from src.modules.s12_agent_ops.exceptions import ModelUnavailableError
from src.modules.s12_agent_ops.model.fake import SAMPLE_REASON, FakeModel
from src.modules.s12_agent_ops.model.port import ModelError
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import Shelf, shelf  # noqa: F401
from tests.integration.practice.test_api import Student, said
from tests.integration.practice.test_lesson_flow import EXAMPLE, QUESTION, fill
from tests.integration.skeleton.test_students import sign_in

SHEET = "/api/v1/practice/sheet"
CORRECT = f"{SHEET}/correction"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> Student:  # noqa: F811
    await fill(shelf, db_session)
    await subscribed(client, db_session, plan=Plan.PLUS)

    return Student(client, await sign_in(client))


@pytest.fixture
def model() -> Iterator[FakeModel]:
    stand_in = FakeModel()
    app.dependency_overrides[sheet_reader] = lambda: lambda: stand_in
    yield stand_in
    app.dependency_overrides.pop(sheet_reader, None)


def ink(*rows: float, **more: Any) -> list[dict[str, Any]]:
    """A stroke a tenth high at each of these heights."""
    return [{"tool": "pen", "points": [{"x": 0.1, "y": y, "p": 0.5}, {"x": 0.6, "y": y + 0.1, "p": 0.5}], **more} for y in rows]


async def write(student: Student, strokes: list[dict[str, Any]], *typed: str, activity: str = QUESTION, base: int = 0) -> int:
    body = {"activity_id": activity, "base_revision": base, "strokes": strokes, "typed": list(typed)}
    saved = await student.put(SHEET, body)
    assert saved.status_code == 200, saved.text

    return int(saved.json()["revision"])


def asked(revision: int = 1, activity: str = QUESTION) -> dict[str, Any]:
    return {"activity_id": activity, "revision": revision}


async def test_without_a_model_it_says_it_is_not_ready(student: Student):
    """The settings of the tests name none, as those of the platform do today."""
    await write(student, ink(0.1))

    answer = await student.post(CORRECT, asked())

    assert said(answer) == (503, "correction_unavailable")
    assert answer.json()["message"] == "التصحيح غير جاهز بعد."


async def test_a_model_that_is_given_no_handwriting_is_not_asked(student: Student, model: FakeModel):
    """Every adapter that reaches a provider is one of these today."""
    model.reads_sheets = False
    await write(student, ink(0.1))

    assert said(await student.post(CORRECT, asked())) == (503, "correction_unavailable")
    assert model.asked == []


async def test_the_stand_in_answers_with_a_marked_sample(student: Student, model: FakeModel, db_session: AsyncSession):
    await write(student, ink(0.1, 0.4, 0.7, 1.0))
    outbox = LEDGER.outbox
    before = await db_session.scalar(select(func.count()).select_from(outbox))

    answer = await student.post(CORRECT, asked())
    body = answer.json()

    assert answer.status_code == 200
    assert (body["activity_id"], body["revision"], body["sample"], body["complete"]) == (QUESTION, 1, True, True)
    assert [(line["number"], line["verdict"], line["typed"]) for line in body["lines"]] == [
        (1, "right", None),
        (2, "right", None),
        (3, "first_wrong", None),
        (4, "follows_wrong", None),
    ]
    assert body["lines"][2]["reason"] == SAMPLE_REASON
    assert body["lines"][0]["box"] == pytest.approx([0.1, 0.1, 0.6, 0.2])
    # Nothing is counted against the student, and the sheet is as it was (D105).
    assert await db_session.scalar(select(func.count()).select_from(outbox)) == before
    assert (await student.get(SHEET, QUESTION)).json()["revision"] == 1


async def test_what_the_model_is_given(student: Student, model: FakeModel):
    """The question, the solution and the lines. Not who the student is, nor what they set aside."""
    await write(student, [*ink(0.1), *ink(0.6, draft=True)], "$x=4$")

    body = (await student.post(CORRECT, asked())).json()

    given = json.loads(model.last_asked.turns[-1].text)
    assert [line["typed"] for line in body["lines"]] == [0, None]
    assert given["lines"] == [
        {"line": 1, "box": None, "typed": "$x=4$"},
        {"line": 2, "box": pytest.approx([0.1, 0.1, 0.6, 0.2]), "typed": None},
    ]
    assert given["model_result"] == "$4$"
    assert given["question"]
    assert set(given) == {"task", "question", "model_steps", "model_result", "lines"}
    assert "ahmad" not in model.last_asked.turns[-1].text


async def test_an_example_is_corrected_against_the_steps_the_book_prints(student: Student, model: FakeModel):
    await write(student, ink(0.1), activity=EXAMPLE)

    answer = await student.post(CORRECT, asked(activity=EXAMPLE))

    assert answer.status_code == 200
    assert json.loads(model.last_asked.turns[-1].text)["model_steps"]


@pytest.mark.parametrize(
    "words",
    [
        "كل شيء صحيح",
        '{"lines": [], "complete": true}',
        '{"lines": [{"line": 1, "verdict": "right"}], "complete": true}',
        '{"lines": [{"line": 1, "verdict": "first_wrong"}, {"line": 2, "verdict": "first_wrong"}], "complete": true}',
        '{"lines": [{"line": 2, "verdict": "right"}, {"line": 3, "verdict": "right"}], "complete": true}',
        '{"lines": [{"line": 1, "verdict": "right"}, {"line": 2, "verdict": "great"}], "complete": true}',
        '{"lines": [{"line": 1, "verdict": "right"}, {"line": 2, "verdict": "right"}], "complete": true, "next": "$x$"}',
    ],
)
async def test_an_answer_of_another_shape_is_never_shown(student: Student, model: FakeModel, words: str):
    """Of two lines: words, no lines, too few, two first mistakes, other numbers, another verdict, more than was asked."""
    await write(student, ink(0.1, 0.5))
    model.will_say(words)

    assert said(await student.post(CORRECT, asked())) == (503, "correction_unavailable")


async def test_a_model_that_fails_says_the_same(student: Student, model: FakeModel):
    await write(student, ink(0.1))
    model.will_say(ModelError("overloaded", temporary=True))

    assert said(await student.post(CORRECT, asked())) == (503, "correction_unavailable")


async def test_what_cannot_be_corrected(student: Student, model: FakeModel):
    assert said(await student.post(CORRECT, asked())) == (404, "no_sheet")

    await write(student, ink(0.1, draft=True))
    assert said(await student.post(CORRECT, asked())) == (422, "nothing_to_correct")
    await write(student, ink(0.1), base=1)
    assert said(await student.post(CORRECT, asked(1))) == (409, "sheet_changed")
    assert (await student.post(CORRECT, asked(2))).status_code == 200
    assert said(await student.post(CORRECT, asked(activity="TEST_SE1/p010/zz9"))) == (404, "activity_not_found")
    assert (await student.post(CORRECT, {**asked(2), "name": "x"})).status_code == 422
    unsigned = await student.client.post(CORRECT, json=asked(2), headers={"Idempotency-Key": str(uuid4())})
    assert unsigned.status_code == 403


async def test_a_reader_that_was_stopped(student: Student):
    def none() -> FakeModel:
        raise ModelUnavailableError("MODEL_ADAPTER is none")

    app.dependency_overrides[sheet_reader] = lambda: none
    await write(student, ink(0.1))
    answer = await student.post(CORRECT, asked())
    app.dependency_overrides.pop(sheet_reader, None)

    assert said(answer) == (503, "correction_unavailable")
