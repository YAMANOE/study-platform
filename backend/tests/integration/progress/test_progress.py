"""The record and the notebook over HTTP, from real attempts at a made-up exam. The contract is docs/api-progress.md."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Collection
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from uuid import UUID, uuid4

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient, Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.common.events import EventEnvelope, dispatch_pending
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.models import Entitlement
from src.modules.s07_quality.question_rules import Use
from src.modules.s08_practice.ledger import LEDGER as PRACTICE
from src.modules.s09_exams.evidence import read_evidence
from src.modules.s09_exams.ledger import LEDGER as EXAMS
from src.modules.s09_exams.models import Attempt, ExamKey
from src.modules.s11_progress import handlers, mastery, readiness
from src.modules.s11_progress.ledger import LEDGER
from src.modules.s11_progress.models import CardWork, Evidence, ExamRecord, HelpRecord
from src.modules.s11_progress.record import keep_attempt
from src.modules.s11_progress.routes import router
from src.wiring.events import EVENT_HANDLERS, LEDGERS
from tests.integration.entitlements.helpers import consented, events, hold, said, subscribed
from tests.integration.exams.conftest import Publish, phone, publish, sessions, time  # noqa: F401
from tests.integration.exams.helpers import Seat, Time, question, seat
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.integration.practice.test_lesson_flow import OPEN, QUESTION, SOLUTIONS, fill
from tests.integration.skeleton.test_students import register

PROGRESS = "/api/v1/progress"
Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture(autouse=True)
def worker(sessions: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    monkeypatch.setattr(handlers, "get_taskiq_session_factory", lambda: sessions)


@pytest.fixture
async def plus(
    time: Time,  # noqa: F811
    publish: Publish,  # noqa: F811
    a_session_per_request: AsyncClient,
    db_session: AsyncSession,
    fresh_login_lockout,
) -> AsyncIterator[Seat]:
    """A student with Plus at a registered phone, and one exam to sit."""
    await subscribed(a_session_per_request, db_session, plan=Plan.PLUS)
    await publish()
    async with seat(time) as one:
        yield one


async def sit(one: Seat, exam: str = "TEST-1", chosen: str = "aab") -> None:
    """Answers the first questions with these letters, and hands it in. TEST-1's right ones are a, b, c, d."""
    assert (await one.start(exam)).status_code == 201
    for number, option in enumerate(chosen, start=1):
        assert (await one.choose(f"q{number}", option)).status_code == 200
    assert (await one.submit()).status_code == 200


async def get(one: Seat, path: str, **params: object) -> Response:
    return await one.client.get(f"{PROGRESS}/{path}", params=params)


async def write(one: Seat, method: str, path: str, body: object = None, operation: UUID | None = None) -> Response:
    headers = {"X-CSRF-Token": one.csrf, "Idempotency-Key": str(operation or uuid4())}
    return await one.client.request(method, f"{PROGRESS}/{path}", json=body, headers=headers)


async def mistakes(one: Seat, **params: object) -> list[dict]:
    return (await get(one, "mistakes", **params)).json()["mistakes"]


async def deliver(sessions: Sessions) -> None:  # noqa: F811
    for ledger in LEDGERS:
        assert (await dispatch_pending(sessions, ledger, EVENT_HANDLERS)).failed == 0


async def sent(db: AsyncSession, ledger, kind: str) -> list[EventEnvelope]:
    outbox = ledger.outbox
    names = EventEnvelope.__dataclass_fields__
    rows = await db.execute(select(*(outbox.c[name] for name in names)).where(outbox.c.event_type == kind))
    return [EventEnvelope(**row._mapping) for row in rows]


async def snapshot(sessions: Sessions) -> list[tuple]:  # noqa: F811
    async with sessions() as db:
        found = await db.execute(
            select(
                Evidence.attempt_id, Evidence.question_id, Evidence.outcome, Evidence.idea, ExamRecord.version, ExamRecord.score
            )
            .join(ExamRecord, ExamRecord.attempt_id == Evidence.attempt_id)
            .order_by(Evidence.attempt_id, Evidence.question_id)
        )
        return [tuple(row) for row in found]


# --- the record ---------------------------------------------------------------------------------------------------


async def test_the_record_is_exactly_the_attempt(plus: Seat):
    empty = await get(plus, "record")
    assert (empty.status_code, empty.json()) == (200, {"subjects": []})

    await sit(plus)  # a right, b wrong, c wrong is "b", d blank
    result = (await plus.result()).json()
    [subject] = (await get(plus, "record")).json()["subjects"]

    counts = {name: result[name] for name in ("correct", "wrong", "blank")}
    assert counts == {"correct": 1, "wrong": 2, "blank": 1}
    assert {name: subject[name] for name in counts} == counts
    [exam] = subject["exams"]
    assert (exam["attempt_id"], exam["score"], exam["total_marks"]) == (plus.attempt, result["score"], result["total_marks"])
    assert {one["idea"]: (one["correct"], one["wrong"], one["blank"]) for one in subject["ideas"]} == {
        "SECRET IDEA 1": (1, 0, 0),
        "SECRET IDEA 2": (0, 1, 0),
        "SECRET IDEA 3": (0, 1, 0),
        "SECRET IDEA 4": (0, 0, 1),
    }
    # Each answered question by itself. The one left blank is no try.
    tries = {one["idea"]: [(each["question_number"], each["outcome"]) for each in one["tries"]] for one in subject["ideas"]}
    assert tries == {
        "SECRET IDEA 1": [(1, "correct")],
        "SECRET IDEA 2": [(2, "wrong")],
        "SECRET IDEA 3": [(3, "wrong")],
        "SECRET IDEA 4": [],
    }
    [first] = subject["ideas"][0]["tries"]
    assert (first["attempt_id"], first["submitted_at"]) == (plus.attempt, exam["submitted_at"])


async def test_the_event_alone_fills_the_record_too(plus: Seat, sessions: Sessions, db_session: AsyncSession):  # noqa: F811
    await sit(plus)
    assert await snapshot(sessions) == []

    await deliver(sessions)

    assert len(await snapshot(sessions)) == 4
    assert await events(db_session, LEDGER) == [("EvidenceRecorded", plus.attempt, 5)]


async def test_replayed_late_and_out_of_order_events_give_the_same_record(
    plus: Seat,
    publish: Publish,  # noqa: F811
    sessions: Sessions,  # noqa: F811
    db_session: AsyncSession,
):
    await publish(id="TEST-2")
    await sit(plus)
    await sit(plus, "TEST-2", "abca")
    await get(plus, "record")
    before = await snapshot(sessions)
    assert len(before) == 8

    scored = await sent(db_session, EXAMS, "ExamScored")
    # The later exam first, each twice, one again under an id never seen, and one that says it is older than it is.
    again = replace(scored[0], event_id=uuid4())
    old = replace(scored[0], event_id=uuid4(), record_version=1)
    for envelope in [*reversed(scored), *scored, again, old]:
        await handlers.on_exam_scored(envelope)

    assert await snapshot(sessions) == before
    assert len(await events(db_session, LEDGER, "EvidenceRecorded")) == 2
    assert len(await mistakes(plus)) == 3


async def test_the_page_and_the_event_at_once_keep_it_once(plus: Seat, sessions: Sessions, db_session: AsyncSession):  # noqa: F811
    await sit(plus)
    [scored] = await sent(db_session, EXAMS, "ExamScored")

    await asyncio.gather(*(handlers.on_exam_scored(replace(scored, event_id=uuid4())) for _ in range(3)), get(plus, "record"))

    assert len(await snapshot(sessions)) == 4
    assert len(await events(db_session, LEDGER, "EvidenceRecorded")) == 1


async def test_a_corrected_key_replaces_the_answers_and_an_old_version_does_not(
    plus: Seat,
    sessions: Sessions,  # noqa: F811
    db_session: AsyncSession,
):
    """D43: what a correction will send. S09 has no correction yet, so its rows are changed by hand here."""
    await sit(plus)
    [first, second] = await mistakes(plus)
    await write(plus, "PUT", f"mistakes/{first['id']}/note", {"note": "انتبه"})
    before = await read_evidence(db_session, UUID(plus.attempt))
    assert before is not None
    key = (await db_session.scalars(select(ExamKey))).one()
    key.questions = {**key.questions, "q2": {**key.questions["q2"], "answer": "a"}}
    await db_session.execute(update(Attempt).values(version=Attempt.version + 1))
    await db_session.commit()
    [scored] = await sent(db_session, EXAMS, "ExamScored")

    await handlers.on_exam_scored(replace(scored, event_id=uuid4(), record_version=before.version + 1))

    [left] = await mistakes(plus)
    assert left["occurrences"][0]["question_id"] == "q3"
    # The version of before arrives late, and changes nothing.
    assert await keep_attempt(db_session, before) is False
    assert await db_session.scalar(select(func.count()).select_from(CardWork)) == 1


async def test_an_event_about_nothing_is_not_marked_as_handled(plus: Seat, db_session: AsyncSession):
    await plus.start()
    envelope = EventEnvelope(uuid4(), "ExamScored", 1, plus.attempt, 1, datetime.now(UTC), "t")

    for handler in (handlers.on_exam_scored, handlers.on_help_opened):
        with pytest.raises(handlers.EvidenceMissingError):
            await handler(envelope)

    assert await db_session.scalar(select(func.count()).select_from(LEDGER.inbox)) == 0


async def test_help_and_exams_of_a_lesson_stand_under_it(
    plus: Seat,
    publish: Publish,  # noqa: F811
    shelf: Shelf,  # noqa: F811
    sessions: Sessions,  # noqa: F811
    db_session: AsyncSession,
):
    await fill(shelf, db_session)
    await publish(id="LESSON", kind="lesson", lesson={"book_id": BOOK, "first_page": 10}, subject="كتاب تجريبي", grade=12)
    headers = {"X-CSRF-Token": plus.csrf}
    for level in (1, 2):
        body = {"activity_id": QUESTION, "level": level}
        assert (await plus.client.post(OPEN, json=body, headers=headers | {"Idempotency-Key": str(uuid4())})).status_code == 200
    body = {"activity_ids": [QUESTION]}
    await plus.client.post(SOLUTIONS, json=body, headers=headers | {"Idempotency-Key": str(uuid4())})
    await deliver(sessions)
    for envelope in await sent(db_session, PRACTICE, "HelpOpened"):
        await handlers.on_help_opened(replace(envelope, event_id=uuid4()))
    assert await db_session.scalar(select(func.count()).select_from(HelpRecord)) == 3

    await sit(plus, "LESSON")
    [subject] = (await get(plus, "record")).json()["subjects"]

    [lesson] = subject["lessons"]
    assert (lesson["lesson"]["first_page"], lesson["lesson"]["lesson_name"]) == (10, "درس")
    assert {name: lesson[name] for name in ("correct", "wrong", "blank", "hints", "solutions")} == {
        "correct": 1,
        "wrong": 2,
        "blank": 1,
        "hints": 1,
        "solutions": 1,
    }
    assert lesson["ideas"] == [one["idea"] for one in subject["ideas"]]
    listed = (await get(plus, "mistakes", book=BOOK, first_page=10)).json()
    assert len(listed["mistakes"]) == 2
    assert listed["mistakes"][0]["lesson"]["unit_name"] == "وحدة"
    assert [len(await mistakes(plus, unit=unit)) for unit in ("1", "9")] == [2, 0]


# --- the notebook -------------------------------------------------------------------------------------------------


async def test_a_wrong_answer_is_in_the_notebook_once_and_leads_to_its_solution(plus: Seat, sessions: Sessions):  # noqa: F811
    await plus.start()
    await plus.choose("q2", "a")
    # Nothing enters before the submission is confirmed (D141), and the notebook is closed meanwhile.
    assert said(await get(plus, "mistakes")) == (409, "exam_in_progress")
    assert (await get(plus, "record")).json() == {"subjects": []}
    await plus.submit()
    for _ in range(2):
        await deliver(sessions)
        listed = (await get(plus, "mistakes")).json()

    assert (listed["active"], listed["reviewed"], listed["subjects"]) == (1, 0, ["الرياضيات"])
    [card] = listed["mistakes"]
    assert (card["idea"], card["cause"], card["state"], card["lesson"]) == ("SECRET IDEA 2", None, "active", None)
    [once] = card["occurrences"]
    assert (once["attempt_id"], once["question_id"], once["question_number"]) == (plus.attempt, "q2", 2)

    opened = (await get(plus, f"mistakes/{card['id']}")).json()
    reviewed = (await plus.result()).json()["questions"][1]
    assert opened["question"] == reviewed
    assert (reviewed["option_id"], reviewed["answer"], reviewed["why_wrong"]) == ("a", "b", "SECRET WHY a")
    # Seeing the solution is no review.
    assert (await mistakes(plus))[0]["state"] == "active"


async def test_a_card_leaves_only_by_a_later_success_and_comes_back_when_asked(plus: Seat, publish: Publish, time: Time):  # noqa: F811
    await sit(plus, chosen="aa")
    [card] = await mistakes(plus)
    await write(plus, "PUT", f"mistakes/{card['id']}/note", {"note": " أنسى الإشارة "})
    new = question(20, "b", idea="SECRET IDEA 2")
    time.pass_(minutes=60 * 24)
    await publish(id="SAME", questions=[{**question(2, "b"), "id": "q1"}])
    await sit(plus, "SAME", "b")
    assert (await mistakes(plus))[0]["state"] == "active", "the very same question is no new application"
    await publish(id="NEW", questions=[{**new, "id": "q1"}])
    time.pass_(minutes=1)
    await sit(plus, "NEW", "b")

    assert await mistakes(plus, state="active") == []
    [moved] = await mistakes(plus, state="reviewed")
    assert (moved["id"], moved["note"], moved["reviewed_at"] is not None) == (card["id"], "أنسى الإشارة", True)

    time.pass_(minutes=1)
    operation = uuid4()
    back = await write(plus, "POST", f"mistakes/{card['id']}/restore", operation=operation)
    again = await write(plus, "POST", f"mistakes/{card['id']}/restore", operation=operation)
    assert (back.status_code, back.json()["state"], back.json()["note"]) == (200, "active", "أنسى الإشارة")
    assert (again.json(), again.headers["Idempotency-Replayed"]) == (back.json(), "true")
    assert [one["id"] for one in await mistakes(plus, state="active")] == [card["id"]]


async def test_a_note_is_written_changed_and_taken_away(plus: Seat, db_session: AsyncSession):
    await sit(plus, chosen="aa")
    [card] = await mistakes(plus)
    path = f"mistakes/{card['id']}/note"

    assert (await write(plus, "PUT", path, {"note": "أولى"})).json()["note"] == "أولى"
    assert (await write(plus, "PUT", path, {"note": "  "})).json()["note"] is None
    assert (await write(plus, "PUT", path, {"note": "x" * 1001})).status_code == 422
    assert said(await write(plus, "PUT", f"mistakes/{uuid4()}/note", {"note": "x"})) == (404, "mistake_not_found")
    assert [version for *_, version in await events(db_session, LEDGER, "MistakeNoteSaved")] == [1, 2]
    # A card that is not in «راجعتها» has nothing to come back from.
    assert (await write(plus, "POST", f"mistakes/{card['id']}/restore")).json()["state"] == "active"
    assert await events(db_session, LEDGER, "MistakeRestored") == []


async def test_a_perfect_paper_and_a_blank_one_make_no_card(plus: Seat, publish: Publish):  # noqa: F811
    await publish(id="BLANK")
    await sit(plus, chosen="abcd")
    await sit(plus, "BLANK", "")

    assert (await get(plus, "mistakes")).json() == {"active": 0, "reviewed": 0, "subjects": [], "lessons": [], "mistakes": []}


# --- who may read -------------------------------------------------------------------------------------------------


async def test_a_student_sees_only_their_own(
    plus: Seat,
    time: Time,  # noqa: F811
    a_session_per_request: AsyncClient,
    db_session: AsyncSession,
):
    await sit(plus, chosen="aa")
    [card] = await mistakes(plus)
    await subscribed(a_session_per_request, db_session, "brother_11", plan=Plan.PLUS)
    async with seat(time, "brother_11") as brother:
        assert (await get(brother, "record")).json() == {"subjects": []}
        assert await mistakes(brother) == []
        assert (await get(brother, "readiness", subject="الرياضيات")).json()["ideas"] == []
        path = f"mistakes/{card['id']}"
        for answer in (
            await get(brother, path),
            await write(brother, "PUT", f"{path}/note", {"note": "x"}),
            await write(brother, "POST", f"{path}/restore"),
        ):
            assert said(answer) == (404, "mistake_not_found")


Call = Callable[[Seat, str], Awaitable[Response]]
CALLS: dict[str, tuple[str, Call]] = {
    "record": ("progress.record", lambda one, card: get(one, "record")),
    "readiness": ("progress.mastery", lambda one, card: get(one, "readiness", subject="الرياضيات")),
    "mistakes": ("progress.mastery", lambda one, card: get(one, "mistakes")),
    "mistake": ("progress.mastery", lambda one, card: get(one, f"mistakes/{card}")),
    "note": ("progress.mastery", lambda one, card: write(one, "PUT", f"mistakes/{card}/note", {"note": "x"})),
    "restore": ("progress.mastery", lambda one, card: write(one, "POST", f"mistakes/{card}/restore")),
}


def test_every_route_is_called_here():
    assert len([route for route in router.routes if isinstance(route, APIRoute)]) == len(CALLS)


@pytest.mark.parametrize("name", list(CALLS))
async def test_closed_without_consent_without_a_plan_and_without_the_feature(
    name: str,
    time: Time,  # noqa: F811
    publish: Publish,  # noqa: F811
    a_session_per_request: AsyncClient,
    db_session: AsyncSession,
    fresh_login_lockout,
):
    key, call = CALLS[name]
    student = (await register(a_session_per_request)).json()["id"]
    await publish()
    async with seat(time) as one:
        assert said(await call(one, str(uuid4()))) == (403, "consent_required")
        consent = await consented(db_session, student)
        refused = await call(one, str(uuid4()))
        assert (said(refused), refused.json()["feature"]) == ((403, "subscription_required"), key)
        basic = await hold(db_session, student, Plan.BASIC)
        if key == "progress.mastery":
            assert said(await call(one, str(uuid4()))) == (403, "feature_not_in_plan")
        basic.plan = Plan.PLUS.value
        await db_session.commit()
        await sit(one)
        [card, _] = await mistakes(one)
        assert (await call(one, card["id"])).status_code == 200
        consent.withdrawn_at, consent.withdrawn_by = datetime.now(UTC), "student"
        await db_session.commit()
        assert said(await call(one, card["id"])) == (403, "consent_required")


async def test_after_the_plan_ends_the_record_stays_to_read_and_not_to_write(plus: Seat, db_session: AsyncSession):
    await sit(plus)
    card = (await mistakes(plus))[0]["id"]
    ended = datetime.now(UTC) - timedelta(days=90)
    await db_session.execute(update(Entitlement).values(starts_at=ended - timedelta(days=30), ends_at=ended))
    await db_session.commit()

    statuses = {name: (await call(plus, card)).status_code for name, (_, call) in CALLS.items()}

    assert statuses == {"record": 200, "readiness": 200, "mistakes": 200, "mistake": 200, "note": 403, "restore": 403}


async def test_nobody_is_signed_in(plus: Seat):
    plus.client.cookies.clear()
    for name, (_, call) in CALLS.items():
        assert (await call(plus, str(uuid4()))).status_code == 401, name


async def test_the_notebook_is_closed_during_an_exam(plus: Seat, publish: Publish):  # noqa: F811
    await publish(id="TEST-2")
    await sit(plus)
    card = (await mistakes(plus))[0]["id"]
    await plus.start("TEST-2")

    for name in ("mistakes", "mistake", "note", "restore"):
        assert said(await CALLS[name][1](plus, card)) == (409, "exam_in_progress"), name


async def test_a_basic_student_reads_right_and_wrong_of_each_idea(phone: Seat):  # noqa: F811
    """D251: that much is for everybody, and the notebook begins with Plus."""
    await sit(phone)

    assert len((await get(phone, "record")).json()["subjects"][0]["ideas"]) == 4
    assert said(await get(phone, "mistakes")) == (403, "feature_not_in_plan")


# --- readiness ----------------------------------------------------------------------------------------------------


async def test_readiness_says_no_category_until_a_method_is_there(plus: Seat, monkeypatch: pytest.MonkeyPatch):
    await sit(plus)
    board = (await get(plus, "readiness", subject="الرياضيات")).json()
    assert board["method"] is None
    # The question left blank was never tried, whatever the method (D142).
    assert [one["category"] for one in board["ideas"]] == [None, None, None, "untried"]
    assert [one["open_mistakes"] for one in board["ideas"]] == [0, 1, 1, 0]

    # With reviews planned, an idea still waits for the confirmed list of its lesson (D286).
    monkeypatch.setattr(mastery, "REVIEWS_ARE_PLANNED", True)
    assert (await get(plus, "readiness", subject="الرياضيات")).json()["method"] is None
    registered = board["ideas"][1]["idea"]

    async def one_is(_: AsyncSession, ideas: Collection[str]) -> set[str]:
        return {registered} & set(ideas)

    async def of_it(_: AsyncSession, ideas: Collection[str]) -> dict[str, set[str]]:
        return {idea: {f"GM-{number:03d}" for number in range(8)} for idea in ideas}

    async def but(left_out: int, _: AsyncSession, use: Use, questions: Collection[str]) -> set[str]:
        assert use is Use.MASTERY
        return set(sorted(questions)[left_out:])

    monkeypatch.setattr(readiness, "registered_among", one_is)
    monkeypatch.setattr(readiness, "questions_of", of_it)
    monkeypatch.setattr(readiness, "usable_among", partial(but, 1))
    assert (await get(plus, "readiness", subject="الرياضيات")).json()["method"] is None
    monkeypatch.setattr(readiness, "usable_among", partial(but, 0))
    board = (await get(plus, "readiness", subject="الرياضيات")).json()
    assert board["method"] == mastery.METHOD.name
    assert [one["category"] for one in board["ideas"]] == [None, "needs_review", None, "untried"]
