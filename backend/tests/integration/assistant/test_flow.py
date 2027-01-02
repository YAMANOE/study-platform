"""One request, one answer, one charge; limits, the exam, memory and deletion (D20, D136, D139, D193, D207, D245)."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.infrastructure.config.settings import settings
from src.interfaces.main import app
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.models import UsageReservation
from src.modules.s10_assistant import wording
from src.modules.s10_assistant.ledger import LEDGER
from src.modules.s10_assistant.models import Conversation, Message, Preference
from src.modules.s10_assistant.routes import model_chooser
from src.modules.s12_agent_ops import service as agent_ops
from src.modules.s12_agent_ops.exceptions import UNAVAILABLE
from src.modules.s12_agent_ops.model.choose import chosen_model
from src.modules.s12_agent_ops.model.fake import FakeModel
from src.modules.s12_agent_ops.model.port import ModelError
from src.modules.s12_agent_ops.models import ModelCall
from tests.integration.assistant.conftest import API, BOOK, SOLVED, SUBJECT, Pupil, place
from tests.integration.entitlements.helpers import consented, events, hold, said, subscribed
from tests.integration.exams.conftest import publish  # noqa: F401
from tests.integration.library.conftest import shelf  # noqa: F401
from tests.integration.skeleton.test_students import register, sign_in

ASKED = "متى تأسست مدينة المرجان؟"
GOOD = "تأسست مدينة المرجان في عام 1420م [[1]]. كانت المياه العذبة قريبة منها [[1]]."
LASTING = "من هسا دايمًا اختصرلي"


async def usage(db: AsyncSession) -> list[str]:
    return list(await db.scalars(select(UsageReservation.state).order_by(UsageReservation.reserved_at)))


async def calls(db: AsyncSession) -> list[tuple[str, str | None]]:
    return [
        (state, error)
        for state, error in await db.execute(select(ModelCall.state, ModelCall.error).order_by(ModelCall.started_at))
    ]


async def finished(pupil: Pupil, message_id: str) -> dict[str, Any]:
    for _ in range(100):
        answer = (await pupil.get(f"/messages/{message_id}")).json()
        if answer["state"] != "pending":
            return dict(answer)
        await asyncio.sleep(0.05)
    raise AssertionError("the answer never ended")


# --- the stream ---------------------------------------------------------------------------------------------------


async def test_the_answer_is_streamed_in_checked_sentences_and_stored(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say(GOOD)
    conversation = await pupil.start(place())

    told = await pupil.stream(conversation, ASKED)

    assert [name for name, _ in told] == ["begin", "text", "text", "end"]
    end = told[-1][1]
    assert "".join(data["text"] for name, data in told if name == "text").strip() == end["text"] == GOOD
    assert end["id"] == told[0][1]["answer_id"]
    assert (await pupil.get(f"/messages/{end['id']}")).json() == end
    assert await usage(db_session) == ["confirmed"]
    call = (await db_session.scalars(select(ModelCall))).one()
    assert (call.state, call.cost_micros is not None, call.first_text_at is not None) == ("succeeded", True, True)
    assert [kind for kind, _, _ in await events(db_session, LEDGER)] == [
        "ConversationStarted",
        "AssistantAsked",
        "AssistantAnswered",
    ]


async def test_what_a_rule_answers_is_streamed_too(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    told = await pupil.stream(await pupil.start(place(activity=SOLVED)), "اعطيني الحل")

    assert [name for name, _ in told] == ["begin", "end"]
    assert told[-1][1]["kind"] == "ladder"
    assert await usage(db_session) == [] and await calls(db_session) == []


async def test_an_answer_stopped_halfway_is_replaced(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say("نبدأ بعكس الجمع في المعادلة [[1]]. ثم نقسم فيكون $x=4$ [[1]]. وهكذا.")

    told = await pupil.stream(await pupil.start(place(activity=SOLVED)), "كيف ببدأ بحل المعادلة الخطية؟")

    assert [data["text"].strip() for name, data in told if name == "text"] == ["نبدأ بعكس الجمع في المعادلة [[1]]."]
    assert (told[-1][1]["kind"], told[-1][1]["text"]) == ("ladder", wording.STOPPED_LEAK)
    assert await usage(db_session) == ["released"]
    assert await calls(db_session) == [("failed", "refused_leak")]


# --- once, however often it is sent (D207) -------------------------------------------------------------------------


async def test_the_same_request_again_gives_the_same_answer_and_one_charge(
    pupil: Pupil, model: FakeModel, db_session: AsyncSession
):
    model.will_say(GOOD)
    conversation, operation = await pupil.start(place()), uuid4()

    first = await pupil.say(conversation, ASKED, operation)
    again = await pupil.say(conversation, ASKED, operation)
    other = await pupil.say(conversation, "سؤال ثاني عن المدينة", operation)

    assert first.json() == again.json()
    assert said(other) == (409, "operation_id_conflict")
    assert len(model.asked) == 1
    assert await usage(db_session) == ["confirmed"]


async def test_a_listener_who_leaves_finds_the_answer_later(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say(GOOD)
    model.wait_between = 0.02
    conversation = await pupil.start(place())
    asking = asyncio.create_task(pupil.say(conversation, ASKED))
    while not model.asked:
        await asyncio.sleep(0.01)
    asking.cancel()
    await asyncio.gather(asking, return_exceptions=True)

    messages = (await pupil.get(f"/conversations/{conversation}")).json()["messages"]
    answer = await finished(pupil, messages[-1]["id"])

    assert answer["text"] == GOOD
    assert len(model.asked) == 1
    assert await usage(db_session) == ["confirmed"]


async def test_one_answer_at_a_time(pupil: Pupil, model: FakeModel):
    model.wait_before = 0.5
    conversation = await pupil.start(place())
    asking = asyncio.create_task(pupil.say(conversation, ASKED))
    while not model.asked:
        await asyncio.sleep(0.01)

    refused = await pupil.say(conversation, "وليش على الساحل؟")

    assert said(refused) == (409, "answer_in_progress")
    assert (await asking).status_code == 200


async def test_an_answer_whose_program_died_can_be_asked_for_again(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say(GOOD)
    conversation, operation = await pupil.start(place()), uuid4()
    await pupil.say(conversation, ASKED, operation)
    long_ago = datetime.now(UTC) - timedelta(minutes=10)
    await db_session.execute(update(Message).where(Message.author == "assistant").values(state="pending", begun_at=long_ago))
    await db_session.commit()
    model.will_say(GOOD)

    again = await pupil.say(conversation, ASKED, operation)

    assert (again.status_code, again.json()["text"]) == (200, GOOD)


# --- the model fails ----------------------------------------------------------------------------------------------


async def test_a_passing_fault_is_tried_once_more(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say(ModelError("provider_busy", temporary=True), GOOD)

    answer = await pupil.ask(ASKED, place())

    assert answer["text"] == GOOD
    assert await calls(db_session) == [("failed", "provider_busy"), ("succeeded", None)]
    assert await usage(db_session) == ["confirmed"]


@pytest.mark.parametrize(
    ("fault", "tries"),
    [(ModelError("key_refused", temporary=False), 1), (ModelError("connection_lost", temporary=True), 2)],
)
async def test_a_failure_costs_nothing_and_can_be_tried_again(
    pupil: Pupil, model: FakeModel, db_session: AsyncSession, fault: ModelError, tries: int
):
    model.will_say(*[fault] * tries, GOOD)
    conversation, operation = await pupil.start(place()), uuid4()

    failed = await pupil.say(conversation, ASKED, operation)

    assert said(failed) == (503, "assistant_failed")
    assert failed.json()["message"] == wording.FAILED
    assert len(model.asked) == tries
    assert await usage(db_session) == ["released"]
    again = await pupil.say(conversation, ASKED, operation)
    assert (again.status_code, again.json()["text"]) == (200, GOOD)
    assert await usage(db_session) == ["confirmed"]


async def test_a_model_too_slow_is_left(
    pupil: Pupil, model: FakeModel, monkeypatch: pytest.MonkeyPatch, db_session: AsyncSession
):
    monkeypatch.setattr(settings, "MODEL_TOTAL_SECONDS", 0.2)
    model.wait_before = 5

    answer = await pupil.say(await pupil.start(place()), ASKED)

    assert said(answer) == (503, "assistant_failed")
    assert await calls(db_session) == [("failed", "timeout")]


async def test_an_endless_answer_ends_at_a_whole_sentence(pupil: Pupil, model: FakeModel):
    model.will_say("تقع مدينة المرجان على الساحل [[1]]. " * 200)

    answer = await pupil.ask(ASKED, place())

    assert (answer["cut"], len(answer["text"]) <= 2_400, answer["text"].endswith("[[1]].")) == (True, True, True)


async def test_the_student_can_stop_it_and_keeps_what_was_said(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say("تقع مدينة المرجان على الساحل [[1]]. " * 50)
    model.wait_between = 0.03
    conversation = await pupil.start(place())
    asking = asyncio.create_task(pupil.say(conversation, ASKED))
    await asyncio.sleep(0.6)
    message = (await pupil.get(f"/conversations/{conversation}")).json()["messages"][-1]

    await pupil.send("POST", f"/messages/{message['id']}/stop")

    answer = (await asking).json()
    assert (answer["state"], answer["text"].startswith("تقع")) == ("stopped", True)
    assert len(answer["text"]) < 1_700
    assert await usage(db_session) == ["confirmed"]


# --- limits -------------------------------------------------------------------------------------------------------


async def test_the_day_ends_for_the_assistant_and_for_nothing_else(
    pupil: Pupil, model: FakeModel, monkeypatch: pytest.MonkeyPatch, db_session: AsyncSession
):
    monkeypatch.setattr(settings, "ASSISTANT_REPLIES_PER_DAY", 2)
    model.will_say(GOOD, GOOD)
    conversation = await pupil.start(place())
    for _ in range(2):
        assert (await pupil.say(conversation, ASKED)).status_code == 200

    refused = await pupil.say(conversation, ASKED)

    assert said(refused) == (403, "assistant_limit")
    assert (refused.json()["limit"], refused.json()["message"]) == ("student_day", agent_ops.DAY_USED)
    assert len(model.asked) == 2
    assert await usage(db_session) == ["confirmed", "confirmed", "released"]
    left = (await pupil.get("/allowance")).json()
    assert (left["replies_today"], left["replies_per_day"], left["near_limit"], left["available"]) == (2, 2, True, True)
    assert (await pupil.say(conversation, "بدي تلميح", place=place(activity=SOLVED))).json()["kind"] == "ladder"
    assert (await pupil.client.get(f"/api/v1/library/books/{BOOK}/pages/10")).status_code == 200


async def test_answers_that_were_stopped_count_against_the_day(pupil: Pupil, model: FakeModel, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "ASSISTANT_REPLIES_PER_DAY", 1)
    model.will_say("الجواب هو 4.")
    where = place(activity=SOLVED)
    await pupil.ask("كيف ببدأ بحل المعادلة الخطية؟", where)

    assert said(await pupil.say(await pupil.start(where), "كيف ببدأ بحل المعادلة الخطية؟")) == (403, "assistant_limit")


@pytest.mark.parametrize(
    ("setting", "limit"), [("ASSISTANT_USD_PER_DAY", "everyone_day"), ("ASSISTANT_USD_PER_STUDENT_MONTH", "student_month")]
)
async def test_a_cost_ceiling_is_never_passed(
    pupil: Pupil, model: FakeModel, monkeypatch: pytest.MonkeyPatch, setting: str, limit: str
):
    monkeypatch.setattr(settings, setting, 0.000_1)

    refused = await pupil.say(await pupil.start(place()), ASKED)

    assert (said(refused), refused.json()["limit"]) == ((403, "assistant_limit"), limit)
    assert model.asked == []


async def test_many_at_once_do_not_pass_the_limit(pupil: Pupil, model: FakeModel, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "ASSISTANT_REPLIES_PER_DAY", 2)
    model.wait_before = 0.2
    rooms = [await pupil.start(place()) for _ in range(5)]

    answers = await asyncio.gather(*(pupil.say(room, ASKED) for room in rooms))

    assert sorted(one.status_code for one in answers) == [200, 200, 403, 403, 403]


async def test_the_owners_can_stop_it(pupil: Pupil, model: FakeModel, sessions: async_sessionmaker[AsyncSession]):
    async with sessions() as db:
        await agent_ops.switch(db, 1, stopped=True, reason="تجربة")

    refused = await pupil.say(await pupil.start(place()), ASKED)

    assert (said(refused), refused.json()["message"]) == ((503, "assistant_unavailable"), UNAVAILABLE)
    assert (await pupil.get("/allowance")).json()["available"] is False
    async with sessions() as db:
        await agent_ops.switch(db, 1, stopped=False, reason="انتهت التجربة")
    model.will_say(GOOD)
    assert (await pupil.ask(ASKED, place()))["text"] == GOOD


async def test_without_a_model_the_rules_still_answer(pupil: Pupil):
    app.dependency_overrides[model_chooser] = lambda: chosen_model

    asked = await pupil.say(await pupil.start(place()), ASKED)
    ruled = await pupil.ask("اعطيني الحل", place(activity=SOLVED))

    assert said(asked) == (503, "assistant_unavailable")
    assert ruled["kind"] == "ladder"


# --- an exam (D20, D131, D132) -------------------------------------------------------------------------------------


async def test_the_assistant_is_closed_during_an_exam(pupil: Pupil, model: FakeModel, publish):  # noqa: F811
    model.will_say(GOOD)
    conversation = await pupil.start(place())
    message = (await pupil.say(conversation, ASKED)).json()["id"]
    await publish()
    started = await pupil.send("POST", "/api/v1/exams/TEST-1/attempts")
    assert started.status_code == 201, started.text

    refused = [
        await pupil.say(conversation, ASKED),
        await pupil.send("POST", "/conversations", {"place": place()}),
        await pupil.get("/conversations"),
        await pupil.get(f"/conversations/{conversation}"),
        await pupil.get(f"/messages/{message}"),
        await pupil.get("/find", text="اللؤلؤ", book=BOOK),
        await pupil.get("/held-questions"),
    ]

    assert [said(one) for one in refused] == [(409, "exam_in_progress")] * len(refused)
    assert len(model.asked) == 1
    await pupil.send("POST", f"/api/v1/exams/attempts/{started.json()['id']}/submit")
    assert (await pupil.get(f"/conversations/{conversation}")).status_code == 200


async def test_an_answer_under_way_ends_when_an_exam_begins(
    pupil: Pupil,
    model: FakeModel,
    publish,  # noqa: F811
    db_session: AsyncSession,
):
    model.will_say("تقع مدينة المرجان على الساحل [[1]]. " * 40)
    model.wait_between = 0.05
    await publish()
    asking = asyncio.create_task(pupil.say(await pupil.start(place()), ASKED))
    while not model.asked:
        await asyncio.sleep(0.01)
    assert (await pupil.send("POST", "/api/v1/exams/TEST-1/attempts")).status_code == 201

    assert said(await asking) == (503, "assistant_failed")
    assert await db_session.scalar(select(Message.text).where(Message.author == "assistant")) == ""
    assert await usage(db_session) == ["released"]


# --- plans and consent (D194, D246) --------------------------------------------------------------------------------


async def test_an_open_question_begins_with_plus_and_finding_with_basic(
    pupil: Pupil, model: FakeModel, db_session: AsyncSession
):
    registered = await register(pupil.client, "basic_1")
    csrf = await sign_in(pupil.client, "basic_1")
    basic = Pupil(pupil.client, csrf, registered.json()["id"])

    assert said(await basic.send("POST", "/conversations", {"place": place()})) == (403, "consent_required")
    await consented(db_session, registered.json()["id"])
    await hold(db_session, registered.json()["id"], Plan.BASIC)
    refused = await basic.send("POST", "/conversations", {"place": place()})
    assert (said(refused), refused.json()["needed_plan"]) == ((403, "feature_not_in_plan"), "plus")
    assert (await basic.get("/find", text="اللؤلؤ", book=BOOK)).status_code == 200
    assert await db_session.scalar(select(func.count()).select_from(Conversation)) == 0


async def test_another_students_conversation_does_not_exist(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say(GOOD)
    conversation = await pupil.start(place())
    message = (await pupil.say(conversation, ASKED)).json()["id"]
    registered = await subscribed(pupil.client, db_session, "other_1", Plan.PLUS)
    other = Pupil(pupil.client, await sign_in(pupil.client, "other_1"), registered.json()["id"])

    assert (await other.get("/conversations")).json() == {"conversations": []}
    assert said(await other.get(f"/conversations/{conversation}")) == (404, "conversation_not_found")
    assert said(await other.get(f"/messages/{message}")) == (404, "message_not_found")
    assert said(await other.say(conversation, ASKED)) == (404, "conversation_not_found")
    assert said(await other.send("DELETE", f"/conversations/{conversation}")) == (404, "conversation_not_found")
    assert said(await other.send("POST", f"/messages/{message}/stop")) == (404, "message_not_found")


# --- memory (D136) ------------------------------------------------------------------------------------------------


async def preferences(pupil: Pupil) -> list[tuple[str, str, str, bool]]:
    found = (await pupil.get("/memory")).json()["preferences"]
    return [(one["subject"], one["key"], one["value"], one["lasting"]) for one in found]


async def used(pupil: Pupil, model: FakeModel, **more: Any) -> dict[str, str]:
    model.will_say(GOOD)
    await pupil.ask(ASKED, place(), **more)
    return dict(json.loads(model.last_asked.turns[-1].text)["preferences"])


async def test_a_lasting_choice_is_kept_and_a_passing_one_does_not_change_it(pupil: Pupil, model: FakeModel):
    lasting = await pupil.ask(f"{LASTING} بـ{SUBJECT}", place())
    passing = await pupil.ask("اليوم اشرحلي بالتفصيل", place())

    assert (lasting["kind"], passing["text"]) == ("memory", wording.MEMORY_TODAY)
    assert sorted(await preferences(pupil)) == [(SUBJECT, "detail", "long", False), (SUBJECT, "detail", "short", True)]
    assert await used(pupil, model) == {"detail": "long"}
    assert await used(pupil, model, without_memory=True) == {}


async def test_a_passing_choice_is_over_with_the_day(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    await pupil.ask(LASTING, place())
    await pupil.ask("اليوم اشرحلي بالتفصيل", place())
    await db_session.execute(
        update(Preference).where(Preference.lasting.is_(False)).values(until=datetime.now(UTC) - timedelta(seconds=1))
    )
    await db_session.commit()

    assert await used(pupil, model) == {"detail": "short"}
    assert await db_session.scalar(select(func.count()).select_from(Preference)) == 1


@pytest.mark.parametrize(
    "words", ["اختصرلي الشرح", "أنا بحب القطط وساكن بعمان", "ليش دايمًا لازم نرسم؟", "عمري 16 سنة وتعبان اليوم"]
)
async def test_nothing_else_the_student_says_is_remembered(pupil: Pupil, model: FakeModel, words: str):
    await pupil.ask(words, place())

    assert await preferences(pupil) == []


async def test_a_choice_stays_in_its_subject_unless_the_student_says_everywhere(pupil: Pupil, model: FakeModel):
    await pupil.ask("من هسا دايما اشرحلي بالرسم بكل المواد", place())

    assert await preferences(pupil) == [("*", "style", "drawing", True)]
    answer = await pupil.send("PUT", "/memory/preferences", {"subject": "مادة غريبة", "key": "detail", "value": "short"})
    assert said(answer) == (404, "subject_not_found")


async def test_forgetting_really_forgets(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    conversation = await pupil.start(place())
    await pupil.say(conversation, LASTING)

    forgotten = (await pupil.say(conversation, "انسَ إني بحب الشرح المختصر")).json()

    assert forgotten["text"] == wording.MEMORY_FORGOTTEN
    assert await db_session.scalar(select(func.count()).select_from(Preference)) == 0
    # The old conversation is open again, and does not bring it back.
    model.will_say(GOOD)
    await pupil.say(conversation, ASKED)
    whole = "\n".join(turn.text for turn in model.last_asked.turns)
    assert "اختصرلي" not in whole and "short" not in whole


async def test_forgetting_from_the_settings(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    for key, value in (("detail", "short"), ("style", "story")):
        body = {"subject": SUBJECT, "key": key, "value": value}
        assert (await pupil.send("PUT", "/memory/preferences", body)).json() == {"changed": True}

    assert (await pupil.send("POST", "/memory/forget", {"subject": SUBJECT, "key": "style"})).json() == {"changed": True}
    assert await preferences(pupil) == [(SUBJECT, "detail", "short", True)]
    assert (await pupil.send("POST", "/memory/forget", {})).json() == {"changed": True}
    assert (await pupil.send("POST", "/memory/forget", {})).json() == {"changed": False}


async def test_deleting_a_conversation_leaves_no_word_of_it(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say(GOOD)
    conversation = await pupil.start(place())
    await pupil.say(conversation, f"{ASKED} كلمةمميزة")

    assert (await pupil.send("DELETE", f"/conversations/{conversation}")).json() == {"changed": True}

    assert said(await pupil.get(f"/conversations/{conversation}")) == (404, "conversation_not_found")
    tables = await db_session.execute(
        text("SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema ~ '^s1[02]_'")
    )
    for schema, table in tables.all():
        for row in (await db_session.execute(text(f'SELECT t::text FROM "{schema}"."{table}" t'))).scalars():
            assert "كلمةمميزة" not in row and "المياه العذبة" not in row, table


async def test_deleting_while_an_answer_is_written(pupil: Pupil, model: FakeModel, db_session: AsyncSession):
    model.will_say(GOOD)
    model.wait_before = 0.4
    conversation = await pupil.start(place())
    asking = asyncio.create_task(pupil.say(conversation, ASKED))
    while not model.asked:
        await asyncio.sleep(0.01)
    await pupil.send("DELETE", f"/conversations/{conversation}")

    assert said(await asking) == (404, "message_not_found")
    assert await db_session.scalar(select(func.count()).select_from(Message)) == 0
    assert await usage(db_session) == ["released"]


# --- a request of several parts (D139) -----------------------------------------------------------------------------


async def test_each_part_is_done_waits_or_is_said_to_be_left(pupil: Pupil, model: FakeModel, publish):  # noqa: F811
    await publish(subject=SUBJECT)

    answer = await pupil.ask("راجع معي آخر امتحان واشرحلي تجارة اللؤلؤ وجهزلي امتحان وحط الباقي لبكرا", place())

    steps = {one["what"]: one for one in answer["steps"]}
    assert answer["kind"] == "request"
    assert {name: one["state"] for name, one in steps.items()} == {
        "last_exam": "not_done",
        "explain": "done",
        "exam": "waits_for_student",
        "plan": "not_done",
    }
    assert steps["last_exam"]["message"] == wording.NO_EXAM_YET
    assert steps["exam"]["actions"][0]["exam_id"] == "TEST-1"
    assert steps["plan"]["message"] == wording.NO_PLANNER
    attempts = (await pupil.client.get("/api/v1/exams")).json()["exams"]
    assert attempts[0]["attempt"] is None
    assert model.asked == []


async def test_the_idea_comes_from_the_last_exam(pupil: Pupil, model: FakeModel, publish):  # noqa: F811
    await publish(subject=SUBJECT)
    attempt = (await pupil.send("POST", "/api/v1/exams/TEST-1/attempts")).json()["id"]
    body = {"question_id": "q1", "option_id": "b", "sequence": 1}
    assert (await pupil.send("PUT", f"/api/v1/exams/attempts/{attempt}/answers", body)).status_code == 200
    await pupil.send("POST", f"/api/v1/exams/attempts/{attempt}/submit")

    answer = await pupil.ask("راجعلي شو غلطت بآخر امتحان ودربني عليها", place())

    last, practice = answer["steps"]
    assert (last["state"], "SECRET IDEA 1" in last["message"]) == ("done", True)
    assert (practice["what"], practice["state"]) == ("practice", "not_done")


async def test_a_write_needs_an_operation_id(pupil: Pupil, model: FakeModel):
    conversation = await pupil.start(place())
    answer = await pupil.client.post(
        f"{API}/conversations/{conversation}/messages", json={"text": ASKED}, headers={"X-CSRF-Token": pupil.csrf}
    )

    assert said(answer) == (400, "operation_id_required")
