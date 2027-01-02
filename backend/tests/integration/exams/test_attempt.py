"""The done-test of build step 5 on the server: D130, D133, D160 and D207, against docs/api-exams.md."""

import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.s07_quality.exam_release import ReleaseError
from src.modules.s09_exams.ledger import LEDGER
from src.modules.s09_exams.models import AnswerChange, Attempt, Exam, Outage, Submission
from src.modules.s09_exams.service import submit_due
from src.wiring.events import LEDGERS
from tests.integration.entitlements.helpers import events, said, subscribed
from tests.integration.exams.conftest import Publish
from tests.integration.exams.helpers import Seat, Time, left, question, seat

HOUR = 3600


async def count(db: AsyncSession, what) -> int:
    return await db.scalar(select(func.count()).select_from(what)) or 0


def chosen(answer) -> dict[str, str | None]:
    return {one["question_id"]: one["option_id"] for one in answer.json()["answers"]}


# --- the paper ----------------------------------------------------------------------------------------------------


async def test_what_is_known_before_starting_and_reading_it_starts_nothing(phone: Seat, db_session: AsyncSession):
    exam = (await phone.get("/TEST-1")).json()

    assert (exam["duration_minutes"], exam["question_count"]) == (60, 4)
    assert (exam["outage_allowance_seconds"], exam["counted_by_school"], exam["attempt"]) == (300, False, None)
    assert [one["id"] for one in (await phone.get()).json()["exams"]] == ["TEST-1"]
    assert "questions" not in exam
    assert await count(db_session, Attempt) == 0
    assert said(await phone.get("/NONE")) == (404, "exam_not_found")


async def test_the_paper_has_no_answer_solution_or_idea(phone: Seat):
    started = await phone.start()
    opened = await phone.open()
    saved = await phone.choose("q1", "b")
    there = await phone.here()

    assert started.status_code == 201
    assert left(started) == (HOUR, 300)
    assert [one["id"] for one in started.json()["questions"]] == ["q1", "q2", "q3", "q4"]
    for answer in (started, opened, saved, there, await phone.get("/TEST-1"), await phone.get()):
        assert "SECRET" not in answer.text
        assert '"answer"' not in answer.text
        assert "correct" not in answer.text
        assert "score" not in answer.text or '"score":null' in answer.text
    assert said(await phone.result()) == (409, "not_submitted")


async def test_one_attempt_however_often_it_is_started(phone: Seat, db_session: AsyncSession, time: Time):
    operation = uuid4()
    first = await phone.start(operation=operation)
    time.pass_(seconds=3)
    again = await phone.start(operation=operation)
    other = await phone.start()

    assert again.json()["id"] == first.json()["id"]
    assert left(again) == (HOUR - 3, 300)
    assert said(other) == (409, "attempt_exists")
    assert other.json()["attempt_id"] == first.json()["id"]
    await phone.submit()
    assert said(await phone.start()) == (409, "attempt_exists")
    assert await count(db_session, Attempt) == 1


async def test_two_starts_at_the_same_moment(phone: Seat, db_session: AsyncSession):
    answers = await asyncio.gather(*(phone.start() for _ in range(4)))

    assert sorted(one.status_code for one in answers) == [201, 409, 409, 409]
    assert await count(db_session, Attempt) == 1


async def test_a_paper_changed_meanwhile_leaves_a_running_attempt_as_it_was(phone: Seat, publish: Publish):
    before = (await phone.start()).json()["questions"]
    await phone.choose("q1", "a")

    assert await publish() == "unchanged"
    assert await publish(questions=[question(1, "d"), question(9)]) == "replaced"
    after = (await phone.open()).json()
    receipt = (await phone.submit()).json()
    result = (await phone.result()).json()

    assert after["questions"] == before
    assert (receipt["answered"], receipt["question_count"]) == (1, 4)
    assert (result["score"], result["total_marks"], result["questions"][0]["answer"]) == (1, 4, "a")


# --- saving -------------------------------------------------------------------------------------------------------


async def test_the_last_confirmed_choice_is_the_answer(phone: Seat, db_session: AsyncSession):
    await phone.start()
    first = await phone.choose("q1", "b")
    second = await phone.choose("q1", "a")
    await phone.mark("q1")
    await phone.mark("q2")

    assert first.status_code == second.status_code == 200
    stored = {one["question_id"]: one for one in (await phone.open()).json()["answers"]}
    assert (stored["q1"]["option_id"], stored["q1"]["marked"]) == ("a", True)
    # Marked and blank: it is not an answer.
    assert (stored["q2"]["option_id"], stored["q2"]["marked"]) == (None, True)
    assert (await phone.submit()).json()["answered"] == 1
    assert await count(db_session, AnswerChange) == 2


async def test_a_save_sent_again_changes_nothing(phone: Seat, db_session: AsyncSession):
    await phone.start()
    operation = uuid4()
    first = await phone.choose("q1", "b", 1, operation)
    await phone.choose("q1", "a", 2)

    again = await phone.choose("q1", "b", 1, operation)

    assert again.json() == first.json()
    assert again.headers["Idempotency-Replayed"] == "true"
    assert chosen(await phone.open()) == {"q1": "a"}
    assert await count(db_session, AnswerChange) == 2
    # D207, case 1: the same id with another answer is a conflict, and does not replace the answer.
    assert said(await phone.choose("q1", "c", 1, operation)) == (409, "operation_id_conflict")
    assert chosen(await phone.open()) == {"q1": "a"}


async def test_an_old_choice_that_arrives_late_does_not_replace_a_newer_one(phone: Seat):
    await phone.start()
    await phone.choose("q1", "a", 5)

    late = await phone.choose("q1", "b", 4)

    assert said(late) == (409, "stale_answer")
    assert late.json()["answer"]["option_id"] == "a"
    assert chosen(await phone.open()) == {"q1": "a"}


@pytest.mark.parametrize(("name", "option"), [("q9", "a"), ("q1", "z")])
async def test_what_is_not_on_the_paper(phone: Seat, name: str, option: str):
    await phone.start()

    assert said(await phone.choose(name, option)) == (404, "no_such_option")


# --- a lost connection (D130) -------------------------------------------------------------------------------------


async def test_the_worked_example_two_minutes_then_four(phone: Seat, time: Time, db_session: AsyncSession):
    await phone.start()
    paper = (await phone.open()).json()["questions"]
    await phone.choose("q1", "a")
    before_first = await phone.stay(10)

    time.pass_(minutes=2)
    back = await phone.open()
    before_second = await phone.stay(8)
    time.pass_(minutes=4)
    again = await phone.open()

    assert left(before_first) == (50 * 60, 300)
    assert left(back) == (50 * 60, 180)
    assert left(before_second) == (42 * 60, 180)
    # Three of the four minutes are stopped, and one is spent.
    assert left(again) == (41 * 60, 0)
    assert again.json()["questions"] == back.json()["questions"] == paper
    assert chosen(again) == {"q1": "a"}
    assert await count(db_session, Outage) == 2
    # The allowance does not come back.
    time.pass_(minutes=1)
    assert left(await phone.open()) == (40 * 60, 0)


async def test_a_counted_school_exam_gets_no_allowance(phone: Seat, publish: Publish, time: Time):
    await publish(id="SCHOOL-1", counted_by_school=True)
    assert (await phone.get("/SCHOOL-1")).json()["outage_allowance_seconds"] == 0
    assert left(await phone.start("SCHOOL-1")) == (HOUR, 0)
    await phone.choose("q1", "a")

    time.pass_(minutes=2)
    assert left(await phone.open()) == (58 * 60, 0)
    time.pass_(minutes=4)
    assert left(await phone.open()) == (54 * 60, 0)
    assert chosen(await phone.open()) == {"q1": "a"}


async def test_leaving_the_page_while_connected_is_no_lost_connection(phone: Seat, time: Time):
    await phone.start()
    await phone.here(away=True)
    time.pass_(minutes=3)

    assert left(await phone.open()) == (57 * 60, 300)
    # It is over with the next contact: the silence after it counts again.
    time.pass_(minutes=1)
    assert left(await phone.open()) == (57 * 60, 240)


async def test_a_short_silence_is_no_outage(phone: Seat, time: Time):
    await phone.start()
    time.pass_(seconds=10)
    assert left(await phone.here()) == (HOUR - 10, 300)
    time.pass_(seconds=11)
    assert left(await phone.here()) == (HOUR - 10, 289)


async def test_a_presence_sent_twice_counts_once(phone: Seat, time: Time):
    await phone.start()
    operation = uuid4()
    await phone.here(operation, away=True)
    time.pass_(minutes=1)
    await phone.here(operation, away=True)

    assert left(await phone.open()) == (59 * 60, 300)


async def test_a_choice_on_its_way_when_the_connection_dropped(phone: Seat, time: Time):
    """It was never confirmed. Sent again after the return, it counts once."""
    await phone.start()
    operation = uuid4()
    time.pass_(minutes=2)
    late = await phone.choose("q2", "b", 1, operation)
    again = await phone.choose("q2", "b", 1, operation)

    assert late.status_code == again.status_code == 200
    opened = await phone.open()
    assert left(opened) == (HOUR, 180)
    assert chosen(opened) == {"q2": "b"}


# --- the end of the time ------------------------------------------------------------------------------------------


async def test_time_that_ends_offline_submits_once(
    phone: Seat, time: Time, sessions: async_sessionmaker[AsyncSession], db_session: AsyncSession
):
    start = time.now
    await phone.start()
    await phone.choose("q1", "a")
    await phone.choose("q2", "a")
    await phone.leave(58)

    # Offline for the last two minutes and the five of the allowance.
    time.pass_(minutes=6, seconds=59)
    assert await submit_due(sessions, time.now) == 0
    time.pass_(seconds=1)
    assert await submit_due(sessions, time.now) == 1
    assert await submit_due(sessions, time.now) == 0
    time.pass_(minutes=30)

    opened = await phone.open()
    receipt = opened.json()["receipt"]
    late = await phone.choose("q3", "c")

    assert (opened.json()["state"], opened.json()["questions"], opened.json()["clock"]) == ("submitted", [], None)
    assert (receipt["submitted_by"], receipt["answered"]) == ("time", 2)
    row = (await db_session.scalars(select(Submission))).one()
    assert row.submitted_at == start + timedelta(minutes=65)
    assert (await phone.submit()).json() == receipt
    # A save after it is refused, and says so with the receipt.
    assert said(late) == (409, "attempt_submitted")
    assert late.json()["receipt"] == receipt
    assert (await phone.result()).json()["score"] == 1
    assert [kind for kind, _, _ in await events(db_session, LEDGER, "AttemptSubmitted", "ExamScored")] == [
        "AttemptSubmitted",
        "ExamScored",
    ]


async def test_the_job_and_the_student_find_the_same_moment(phone: Seat, time: Time, db_session: AsyncSession):
    """Without the job, the first to look hands it in, and the receipt says the same."""
    start = time.now
    await phone.start()
    time.pass_(minutes=90)

    assert (await phone.get("/TEST-1")).json()["attempt"]["state"] == "submitted"
    assert (await db_session.scalars(select(Submission.submitted_at))).one() == start + timedelta(minutes=65)


async def test_a_counted_exam_ends_on_time_offline(
    phone: Seat, publish: Publish, time: Time, sessions: async_sessionmaker[AsyncSession], db_session: AsyncSession
):
    await publish(id="SCHOOL-1", counted_by_school=True)
    start = time.now
    await phone.start("SCHOOL-1")
    time.pass_(minutes=60)

    assert await submit_due(sessions, time.now) == 1
    assert (await db_session.scalars(select(Submission.submitted_at))).one() == start + timedelta(minutes=60)


async def test_a_save_in_the_last_second_and_one_after_it(phone: Seat, time: Time):
    await phone.start()
    await phone.leave(59)
    time.pass_(seconds=9)
    await phone.here()
    for _ in range(10):
        time.pass_(seconds=5)
        await phone.here()
    assert left(await phone.here()) == (1, 300)

    in_time = await phone.choose("q1", "a")
    time.pass_(seconds=1)
    after = await phone.choose("q2", "b")

    assert in_time.status_code == 200
    assert said(after) == (409, "attempt_submitted")
    assert (after.json()["receipt"]["submitted_by"], after.json()["receipt"]["answered"]) == ("time", 1)


async def test_a_replayed_save_after_the_submission(phone: Seat):
    """The answer to it was lost, and the exam handed in meanwhile. It says what was true, and changes nothing."""
    await phone.start()
    operation = uuid4()
    first = await phone.choose("q1", "a", 1, operation)
    await phone.submit()

    again = await phone.choose("q1", "a", 1, operation)

    assert (again.status_code, again.json()) == (200, first.json())
    assert (await phone.result()).json()["score"] == 1


# --- submitting ---------------------------------------------------------------------------------------------------


async def test_submitting_twice_gives_one_receipt(phone: Seat, db_session: AsyncSession, time: Time):
    await phone.start()
    await phone.choose("q1", "a")
    operation = uuid4()
    first = await phone.submit(operation)
    time.pass_(minutes=3)
    lost_and_sent_again = await phone.submit(operation)
    pressed_again = await phone.submit()

    assert first.status_code == 200
    assert first.json() == lost_and_sent_again.json() == pressed_again.json()
    assert (first.json()["submitted_by"], first.json()["answered"]) == ("student", 1)
    assert await count(db_session, Submission) == 1


async def test_saving_submitting_and_moving_at_the_same_moment(phone: Seat, time: Time, db_session: AsyncSession):
    """D207, case 2: one submission, holding the last confirmed answer."""
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        tablet.attempt = phone.attempt
        await phone.choose("q1", "b", 1)

        saves = [phone.choose("q1", option, order + 2) for order, option in enumerate("cda")]
        answers = await asyncio.gather(*saves, phone.submit(), phone.submit(), tablet.move(), return_exceptions=False)
        await phone.submit()
        await tablet.submit()

        confirmed = [one.json() for one in answers[:3] if one.status_code == 200]
        last = max(confirmed, key=lambda one: one["sequence"], default={"option_id": "b"})
        result = (await tablet.result()).json()

        assert await count(db_session, Submission) == 1
        assert result["questions"][0]["option_id"] == last["option_id"]
        assert {one.status_code for one in answers} <= {200, 409}


# --- another device (D160) ----------------------------------------------------------------------------------------


async def test_a_second_device_goes_on_with_the_same_attempt(phone: Seat, time: Time, db_session: AsyncSession):
    async with seat(time, device="Tablet") as tablet:
        paper = (await phone.start()).json()["questions"]
        await phone.choose("q1", "a", 1)
        await phone.stay(5)
        # Two minutes of the allowance are used on the phone.
        time.pass_(minutes=2)
        assert left(await phone.open()) == (55 * 60, 180)
        tablet.attempt = phone.attempt

        # Signing in and looking takes nothing from the phone, and shows nothing of the paper.
        looked = await tablet.open()
        assert said(looked) == (409, "attempt_on_other_device")
        assert looked.json()["answered"] == 1
        assert "كم" not in looked.text
        assert said(await tablet.start()) == (409, "study_on_another_device")
        assert said(await tablet.choose("q1", "b", 9)) == (409, "attempt_on_other_device")
        assert said(await tablet.submit()) == (409, "attempt_on_other_device")
        assert (await phone.choose("q2", "c", 1)).status_code == 200

        # The phone is dead, and it takes three minutes to move. Moving gives none of them back.
        time.pass_(minutes=3)
        moved = await tablet.move()
        assert moved.status_code == 200
        assert left(moved) == (52 * 60, 180)
        assert moved.json()["questions"] == paper
        assert chosen(moved) == {"q1": "a", "q2": "c"}

        # The phone comes back to life: nothing from it counts.
        assert said(await phone.choose("q2", "b", 2)) == (409, "attempt_on_other_device")
        assert said(await phone.submit()) == (409, "attempt_on_other_device")
        assert (await tablet.choose("q2", "b", 2)).status_code == 200
        await tablet.submit()

        assert (await tablet.result()).json()["score"] == 2
        assert (await phone.open()).json()["state"] == "submitted"
        assert await count(db_session, Attempt) == 1


async def test_moving_after_the_time_ran_out_shows_the_receipt(phone: Seat, time: Time):
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        tablet.attempt = phone.attempt
        time.pass_(minutes=61)

        moved = await tablet.move()

        assert moved.json()["state"] == "submitted"
        assert moved.json()["receipt"]["submitted_by"] == "time"


async def test_a_device_that_is_not_registered(phone: Seat, time: Time):
    async with seat(time, device="Tablet"), seat(time, device="Laptop"), seat(time, device=None) as unknown:
        assert said(await unknown.start()) == (409, "device_not_registered")
        assert (await unknown.get("/TEST-1")).status_code == 200


# --- the result ---------------------------------------------------------------------------------------------------


async def test_the_result_and_the_review(phone: Seat, time: Time):
    await phone.start()
    await phone.here(viewing="q1")
    time.pass_(seconds=7)
    await phone.choose("q1", "b")
    await phone.choose("q1", "a")
    await phone.here(viewing="q2")
    time.pass_(seconds=4)
    await phone.choose("q2", "d")
    receipt = (await phone.submit()).json()

    result = (await phone.result()).json()

    assert result["receipt"] == receipt
    assert [result[name] for name in ("score", "total_marks", "percentage", "correct", "wrong", "blank")] == [1, 4, 25, 1, 1, 2]
    first, second, third, _ = result["questions"]
    assert (first["outcome"], first["option_id"], first["answer"], first["why_wrong"]) == ("correct", "a", "a", None)
    assert [one["option_id"] for one in first["changes"]] == ["b", "a"]
    assert (first["spent_seconds"], second["spent_seconds"]) == (7, 4)
    assert (second["outcome"], second["answer"], second["why_wrong"]) == ("wrong", "b", "SECRET WHY d")
    assert (third["outcome"], third["option_id"], third["changes"]) == ("blank", None, [])
    assert third["solution"] == ["SECRET SOLUTION $3+1=4$"]
    listed = (await phone.get()).json()["exams"][0]["attempt"]
    assert (listed["state"], listed["score"], listed["percentage"]) == ("submitted", 1, 25)


async def test_marks_are_added_up(phone: Seat, publish: Publish):
    await publish(id="MARKS", questions=[question(1, marks=3), question(2, marks=5)])
    await phone.start("MARKS")
    await phone.choose("q2", "a")
    await phone.submit()

    result = (await phone.result()).json()

    assert (result["score"], result["total_marks"], result["percentage"]) == (5, 8, 63)


async def test_another_students_attempt_is_not_there(phone: Seat, time: Time, a_session_per_request, db_session: AsyncSession):
    await phone.start()
    await subscribed(a_session_per_request, db_session, "brother_11")
    async with seat(time, "brother_11") as other:
        other.attempt = phone.attempt
        answers = [
            await other.open(),
            await other.here(),
            await other.choose("q1", "a"),
            await other.mark("q1"),
            await other.move(),
            await other.submit(),
            await other.result(),
        ]
    assert {said(one) for one in answers} == {(404, "attempt_not_found")}


# --- events and publishing ----------------------------------------------------------------------------------------


async def test_every_change_is_an_event_without_its_content(phone: Seat, time: Time, db_session: AsyncSession):
    await phone.start()
    await phone.choose("q1", "a")
    async with seat(time, device="Tablet") as tablet:
        tablet.attempt = phone.attempt
        await tablet.move()
        await tablet.submit()
    attempt = phone.attempt

    assert LEDGER in LEDGERS
    assert await events(db_session, LEDGER) == [
        ("ExamPublished", "TEST-1", 1),
        ("AttemptStarted", attempt, 1),
        ("SaveAnswer", attempt, 2),
        ("AttemptMoved", attempt, 3),
        ("AttemptSubmitted", attempt, 4),
        ("ExamScored", attempt, 4),
    ]


async def test_an_exam_no_teacher_approved_needs_to_be_let_in(phone: Seat, publish: Publish, db_session: AsyncSession):
    new = [question(1, approved_by=None)]
    with pytest.raises(ReleaseError, match="approval"):
        await publish(id="NEW", questions=new)
    assert await db_session.get(Exam, "NEW") is None

    assert await publish(id="NEW", questions=new, allow_unreviewed=True) == "added"
    assert (await phone.get("/NEW")).json()["review_status"] == "unreviewed"
    assert (await phone.get("/TEST-1")).json()["review_status"] == "reviewed"
