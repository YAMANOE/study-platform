"""Practice on the bank over HTTP, against docs/api-question-bank.md."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.s07_quality import question_gate
from src.modules.s07_quality.question_rules import Stock, Use
from src.modules.s08_practice import bank
from src.modules.s08_practice.evidence import read_evidence, read_practice
from src.modules.s08_practice.ledger import LEDGER
from src.modules.s08_practice.models import BankAttempt, HelpOpening, StudentActivity
from src.modules.s11_progress.record import keep_help, read_record
from tests.integration.entitlements.helpers import events, said, send, subscribed
from tests.integration.entitlements.test_entitlements import staff_sign_in
from tests.integration.exams.conftest import Publish, phone, publish, sessions, time  # noqa: F401
from tests.integration.exams.helpers import Seat
from tests.integration.library.conftest import BOOK, Shelf
from tests.integration.practice.test_api import Student
from tests.integration.question_bank.helpers import (
    FIRST_PAGE,
    NEXT_FIRST_PAGE,
    PASSED,
    Sets,
    fill_library,
    question,
    verdict,
)
from tests.integration.skeleton.test_students import register, sign_in

BANK = "/api/v1/practice/bank"
OPERATOR = "/api/v1/question-bank"
LESSON = {"book_id": BOOK, "first_page": FIRST_PAGE}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


class Practice(Student):
    student_id: UUID

    async def next(self, **more: Any) -> Response:
        return await self.post(f"{BANK}/next", {**LESSON, **more})

    async def given(self, **more: Any) -> dict[str, Any]:
        answer = await self.next(**more)
        assert answer.status_code == 200, answer.text
        return answer.json()["question"]

    async def on(self, action: str, attempt: dict[str, Any], operation: UUID | None = None, **more: Any) -> Response:
        return await self.post(f"{BANK}/{action}", {"attempt_id": attempt["attempt_id"], **more}, operation)

    async def solve(self, attempt: dict[str, Any]) -> None:
        assert (await self.on("answer", attempt, option="c")).json()["correct"] is True


def number(shown: dict[str, Any]) -> int:
    """Which made-up question it is."""
    return int(shown["activity_id"].rpartition(".")[2])


@pytest.fixture(autouse=True)
async def library(shelf: Shelf, db_session: AsyncSession) -> None:
    await fill_library(shelf, db_session)


async def practising(client: AsyncClient, db: AsyncSession) -> Practice:
    registered = await subscribed(client, db)
    one = Practice(client, await sign_in(client))
    one.student_id = UUID(registered.json()["id"])
    return one


@pytest.fixture
async def student(client: AsyncClient, db_session: AsyncSession) -> Practice:
    return await practising(client, db_session)


# --- one question, from the first look to the solution --------------------------------------------------------------


async def test_a_question_does_not_say_its_answer(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    answer = await student.next()
    shown = answer.json()["question"]

    assert shown["stem"] == "كم يساوي $1+1$؟"
    assert shown["options"][0] == {"id": "a", "text": "$1$"}
    assert (shown["tries"], shown["correct"], shown["finished"], shown["seen_before"]) == (0, None, False, False)
    assert (shown["hints_prepared"], shown["hints"], shown["solution"]) == (2, [], None)
    for hidden in ("نسيان الواحد", "نجمع", "تلميح", "MATH-U1", "GM-001"):
        assert hidden not in answer.text


async def test_answers_hints_and_the_solution(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    given = await student.given()

    wrong = (await student.on("answer", given, option="a")).json()
    assert (wrong["correct"], wrong["finished"], wrong["last_option"], wrong["solution"]) == (False, False, "a", None)
    assert said(await student.on("answer", given, option="e")) == (404, "no_such_option")

    assert said(await student.on("hint", given, level=2)) == (409, "hint_out_of_order")
    first = (await student.on("hint", given, level=1)).json()
    both = (await student.on("hint", given, level=2)).json()
    assert [len(one["hints"]) for one in (first, both)] == [1, 2]
    assert (await student.on("hint", given, level=3)).status_code == 422

    solution = (await student.on("solution", given)).json()
    assert solution["finished"] is True
    assert solution["solution"]["label"] == "حلّ المنصة"
    assert (solution["solution"]["answer"], solution["solution"]["pages"]) == ("c", [10, 11])
    assert {one["option"]: one["text"] for one in solution["solution"]["why_wrong"]}["a"] == "نسيان الواحد"
    assert said(await student.on("answer", given, option="c")) == (409, "attempt_finished")
    assert (await student.client.get(f"{BANK}/attempts/{given['attempt_id']}")).json() == solution

    row = (await db_session.scalars(select(BankAttempt).execution_options(populate_existing=True))).one()
    assert (row.first_option, row.first_correct, row.first_with_hints, row.solved_at) == ("a", False, 0, None)
    assert [kind for kind, _, _ in await events(db_session, LEDGER)] == ["PracticeScored", *["HelpOpened"] * 3]


async def test_the_first_answer_is_kept_beside_the_right_one(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)], **PASSED)
    given = await student.given()
    await student.on("answer", given, option="b")
    await student.on("hint", given, level=1)
    await student.solve(given)

    found = await read_practice(db_session, UUID(given["attempt_id"]))
    assert found is not None
    assert (found.first_correct, found.first_independent, found.solved_independent) == (False, True, False)
    assert found.counts_toward_mastery is True
    assert await read_practice(db_session, uuid4()) is None


async def test_what_can_be_guessed_is_no_evidence(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)], checked=330, guess={"program_seeing_options_only": 169})
    given = await student.given()
    await student.solve(given)

    found = await read_practice(db_session, UUID(given["attempt_id"]))
    assert found is not None and found.counts_toward_mastery is False


async def test_the_same_request_again_changes_nothing(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1), question(2)])
    given, operation = await student.given(), uuid4()
    first = await student.on("answer", given, operation, option="a")
    again = await student.on("answer", given, operation, option="a")

    assert (again.json(), again.headers["Idempotency-Replayed"]) == (first.json(), "true")
    assert again.json()["tries"] == 1
    assert said(await student.on("answer", given, operation, option="b")) == (409, "operation_id_conflict")


# --- which question comes ------------------------------------------------------------------------------------------


async def test_they_come_in_order_and_the_open_one_comes_back(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(3), question(1), question(2)])

    first = await student.given()
    assert (number(first), (await student.given())["attempt_id"]) == (1, first["attempt_id"])
    await student.solve(first)
    second = await student.given()
    assert number(second) == 2
    # Passed over, it comes back after the new ones, and is the same attempt.
    third = await student.given(skip=True)
    assert number(third) == 3
    await student.solve(third)
    assert (await student.given())["attempt_id"] == second["attempt_id"]
    await student.solve(second)
    assert await student.given() is None

    overview = await student.client.get(f"{BANK}/lesson", params={"book": BOOK, "first_page": FIRST_PAGE})
    assert overview.json() == {**LESSON, "questions": 3, "tried": 3, "solved": 3}


async def test_a_solved_question_returns_after_a_time_and_says_so(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    await student.solve(await student.given())
    assert await student.given() is None

    past = "solved_at = solved_at - interval '31 days', touched_at = touched_at - interval '31 days'"
    await db_session.execute(text(f"UPDATE s08_practice.bank_attempt SET {past}, given_at = given_at - interval '31 days'"))
    await db_session.commit()
    again = await student.given()
    assert (number(again), again["seen_before"], again["tries"]) == (1, True, 0)


async def test_a_question_given_away_is_never_given(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1), question(2), question(3)], same_fact_pairs=[["001", "002"]])

    seen = []
    while (given := await student.given()) is not None:
        seen.append(number(given))
        await student.solve(given)
    assert seen == [1, 3]


async def test_similar_shares_the_pattern_then_the_skill_and_comes_from_no_later_lesson(
    student: Practice, sets: Sets, db_session: AsyncSession
):
    await sets.load(
        db_session,
        [
            question(1),
            question(2, skill="مهارة 1"),
            question(3, parallels=["MATH-U1-2.9", "MATH-U1-2.1"]),
            question(4),
            question(5, lesson=3, book_page="11", skill="مهارة 1"),
        ],
    )
    given = await student.given()

    similar = (await student.on("similar", given)).json()
    assert number(similar) == 3
    await student.solve(similar)
    other = (await student.on("similar", given)).json()
    assert number(other) == 2
    await student.solve(other)
    assert said(await student.on("similar", given)) == (404, "no_similar_question")


async def test_a_similar_question_that_gives_one_ahead_away_waits(student: Practice, sets: Sets, db_session: AsyncSession):
    alike = [question(1), question(2), question(3, skill="مهارة 1")]
    await sets.load(db_session, alike, leaks_later_to_earlier=[["002", "003"]])
    given = await student.given()

    assert said(await student.on("similar", given)) == (404, "no_similar_question")


async def test_two_requests_at_once_give_one_question(a_session_per_request: AsyncClient, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1), question(2)])
    student = await practising(a_session_per_request, db_session)

    both = await asyncio.gather(student.next(), student.next())

    assert [one.status_code for one in both] == [200, 200]
    assert both[0].json() == both[1].json()


async def test_an_exam_is_offered_only_its_own_stock_and_nothing_met(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1), question(2)], name="practice", **PASSED)
    await sets.load(db_session, [question(3), question(4)], name="exam", stock=Stock.EXAM, **PASSED)

    lesson = (BOOK, FIRST_PAGE)
    offered = await bank.pick(db_session, student.student_id, Use.EXAM, lesson=lesson, limit=9)
    assert [one.question_id for one in offered] == ["GM-003", "GM-004"]
    offered = await bank.pick(db_session, student.student_id, Use.PRACTICE, lesson=lesson, limit=9)
    assert [one.question_id for one in offered] == ["GM-001", "GM-002"]


# --- never served ---------------------------------------------------------------------------------------------------

AGAINST = {
    "held": ({}, "محجوز: سبب"),
    "rejected": ({}, "مرفوض: سبب"),
    "verse": ({"contains_verse_or_hadith": True}, "مؤكَّد"),
    "generator held": ({"status": "محجوز: سبب"}, "مؤكَّد"),
}


@pytest.mark.parametrize("name", list(AGAINST))
async def test_a_question_that_is_not_confirmed_is_served_by_no_path(
    student: Practice, sets: Sets, db_session: AsyncSession, name: str
):
    changed, verdict_said = AGAINST[name]
    both = [question(1), question(2, skill="مهارة 1", **changed)]
    await sets.load(db_session, both, [verdict("GM-001"), verdict("GM-002", verdict_said)])

    given = await student.given()
    assert number(given) == 1
    assert said(await student.on("similar", given)) == (404, "no_similar_question")
    assert number(await student.given(skip=True)) == 1
    await student.solve(given)
    assert await student.given() is None
    for use in Use:
        assert await question_gate.read_usable(db_session, use, "GM-002", 1) is None


async def test_a_question_held_while_open_stops_at_once_and_counts_nothing(
    student: Practice, sets: Sets, db_session: AsyncSession
):
    two, operation = [question(1), question(2)], uuid4()
    await sets.load(db_session, two)
    given = (await student.post(f"{BANK}/next", LESSON, operation)).json()["question"]
    await sets.load(db_session, two, [verdict("GM-001", "محجوز: خطأ"), verdict("GM-002")], name="again")

    for action, more in (("answer", {"option": "c"}), ("hint", {"level": 1}), ("solution", {})):
        refused = await student.on(action, given, **more)
        assert said(refused) == (409, "question_withdrawn")
        assert refused.json()["message"]
    assert said(await student.client.get(f"{BANK}/attempts/{given['attempt_id']}")) == (409, "question_withdrawn")
    # Not by repeating the request that gave it, either.
    assert said(await student.post(f"{BANK}/next", LESSON, operation)) == (409, "question_withdrawn")
    assert number(await student.given()) == 2
    assert await db_session.scalar(select(func.count()).select_from(HelpOpening)) == 0
    row = await db_session.get(BankAttempt, UUID(given["attempt_id"]), populate_existing=True)
    assert row is not None and row.tries == 0


async def test_a_student_goes_on_with_the_version_they_began(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    given = await student.given()
    await sets.load(db_session, [question(1, text="نص جديد")], [verdict("GM-001", notes="new")], name="repair")

    assert (await student.on("answer", given, option="a")).json()["stem"] == "كم يساوي $1+1$؟"
    await student.solve(given)


async def test_a_lesson_without_questions_and_no_such_lesson(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)], [verdict("GM-001", "محجوز: سبب")])

    assert said(await student.next()) == (404, "no_bank_questions")
    assert said(await student.next(first_page=NEXT_FIRST_PAGE)) == (404, "no_bank_questions")
    assert said(await student.next(first_page=11)) == (404, "lesson_not_found")
    assert said(await student.next(book_id="NO_BOOK")) == (404, "book_not_found")


async def test_an_attempt_is_its_students_alone(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    given = await student.given()
    await subscribed(student.client, db_session, "other_1")
    other = Practice(student.client, await sign_in(student.client, username="other_1"))

    assert said(await other.client.get(f"{BANK}/attempts/{given['attempt_id']}")) == (404, "no_bank_attempt")
    for action, more in (("answer", {"option": "c"}), ("hint", {"level": 1}), ("solution", {}), ("similar", {})):
        assert said(await other.on(action, given, **more)) == (404, "no_bank_attempt")


async def test_without_a_plan_only_the_trial_lesson_is_open(
    client: AsyncClient, sets: Sets, shelf: Shelf, db_session: AsyncSession
):
    await sets.load(db_session, [question(1)])
    await register(client)
    student = Practice(client, await sign_in(client))
    assert said(await student.next()) == (403, "consent_required")

    shelf.describe(title="الرياضيات", trial_lesson=FIRST_PAGE)
    await shelf.load(db_session)
    given = await student.given()
    assert (await student.on("hint", given, level=1)).status_code == 200
    assert (await student.on("solution", given)).status_code == 200


@pytest.fixture
async def examinee(phone: Seat, publish: Publish) -> AsyncIterator[Seat]:  # noqa: F811
    yield phone


async def test_nothing_opens_while_an_exam_runs(examinee: Seat, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    student = Practice(examinee.client, examinee.csrf)
    given = await student.given()
    await examinee.start()

    assert said(await student.next()) == (409, "exam_in_progress")
    for action, more in (("answer", {"option": "c"}), ("hint", {"level": 1}), ("solution", {}), ("similar", {})):
        assert said(await student.on(action, given, **more)) == (409, "exam_in_progress")
    assert said(await student.client.get(f"{BANK}/attempts/{given['attempt_id']}")) == (409, "exam_in_progress")


# --- what other modules read ---------------------------------------------------------------------------------------


async def test_help_reaches_the_students_record_under_its_lesson(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    given = await student.given()
    await student.on("hint", given, level=1)
    opening = (await db_session.scalars(select(HelpOpening))).one()
    found = await read_evidence(db_session, opening.id)
    assert found is not None and found.activity_id == f"{BOOK}/p010/bank.gm.001" == given["activity_id"]
    await keep_help(db_session, found)
    await db_session.commit()

    record = await read_record(db_session, student.student_id)
    assert [(one.lesson.first_page, one.hints) for subject in record.subjects for one in subject.lessons] == [(FIRST_PAGE, 1)]


# --- the operator ---------------------------------------------------------------------------------------------------


async def test_the_operator_counts_lists_and_withdraws(
    student: Practice, sets: Sets, db_session: AsyncSession, test_superuser: dict[str, Any], test_db_engine
):
    questions = [question(1), question(2), question(9, lesson=3, book_page="11")]
    await sets.load(db_session, questions, [verdict("GM-001"), verdict("GM-002", "محجوز: سبب"), verdict("GM-009")])
    given = await student.given()
    for path in ("counts", "loads", "questions/GM-001", f"questions?book={BOOK}&first_page={FIRST_PAGE}"):
        assert (await student.client.get(f"{OPERATOR}/{path}")).status_code == 403
    assert (await student.post(f"{OPERATOR}/questions/GM-001/withdraw", {"reason": "x"})).status_code == 403

    client = student.client
    csrf = await staff_sign_in(client, test_superuser)
    lessons = (await client.get(f"{OPERATOR}/counts")).json()["lessons"]
    assert [(one["subject"], one["first_page"], one["states"], one["uses"]) for one in lessons] == [
        ("الرياضيات", FIRST_PAGE, {"confirmed": 1, "held": 1}, {"practice": 1, "similar": 1}),
        ("الرياضيات", NEXT_FIRST_PAGE, {"confirmed": 1}, {"practice": 1, "similar": 1}),
    ]
    held = await client.get(f"{OPERATOR}/questions", params={**{"book": BOOK, "first_page": FIRST_PAGE}, "state": "held"})
    assert [(one["question_id"], one["reasons"]) for one in held.json()["questions"]] == [
        ("GM-002", [{"reason": "checker_held", "detail": "محجوز: سبب"}])
    ]
    assert (await client.get(f"{OPERATOR}/loads")).json()["loads"][0]["report"]["read"] == 3

    url = f"{OPERATOR}/questions/GM-001/withdraw"
    assert (await send(client, url, {"reason": "خطأ في المفتاح"}, csrf)).json()["uses"] == []
    assert said(await send(client, url, {"reason": "مرة أخرى"}, csrf)) == (409, "question_not_in_use")
    assert said(await send(client, url.replace("001", "777"), {"reason": "x"}, csrf)) == (404, "question_not_found")
    # The same files with another name do not bring it back.
    await sets.load(db_session, questions, name="again")
    assert (await client.get(f"{OPERATOR}/questions/GM-001")).json()["versions"][0]["state"] == "withdrawn"

    async with async_sessionmaker(test_db_engine)() as db:
        assert await question_gate.read_usable(db, Use.PRACTICE, "GM-001", 1) is None
    await sign_in(client)
    assert said(await client.get(f"{BANK}/attempts/{given['attempt_id']}")) == (409, "question_withdrawn")


async def test_an_answer_is_noted_as_a_study_act_of_its_lesson(student: Practice, sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    given = await student.given()
    await student.on("answer", given, option="a")
    await student.on("answer", given, option="c")

    noted = (await db_session.scalars(select(StudentActivity))).one()

    assert (noted.student_id, noted.book_id, noted.pdf_page, noted.act) == (
        student.student_id,
        BOOK,
        FIRST_PAGE,
        "question_answered",
    )
