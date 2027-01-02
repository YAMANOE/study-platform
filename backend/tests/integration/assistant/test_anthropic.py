"""A student's question all the way through the Anthropic adapter, against a stand-in server. No real call is made."""

import logging
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import select
from sqlalchemy import text as sql
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from scripts.assistant_ask import ask
from src.interfaces.main import app
from src.modules.s01_identity.student.models import Student
from src.modules.s01_identity.user.models import User
from src.modules.s10_assistant.routes import model_chooser
from src.modules.s10_assistant.schemas import OpenPlace
from src.modules.s12_agent_ops.model.anthropic_messages import AnthropicModel
from src.modules.s12_agent_ops.models import ModelCall
from tests.integration.assistant.conftest import BOOK, Pupil, place
from tests.messages_api import KEY, MessagesApi, Reply, begun, broken, ended, error_body, messages_api, text, thought, whole

FOUNDED = "متى تأسست مدينة المرجان؟"
GOOD = "تأسست مدينة المرجان في عام 1420م قرب المياه العذبة [[1]]."


@pytest.fixture
async def api(pupil: Pupil) -> AsyncIterator[MessagesApi]:
    async with messages_api() as running:
        app.dependency_overrides[model_chooser] = lambda: lambda: claude(running)
        yield running


def claude(api: MessagesApi) -> AnthropicModel:
    return AnthropicModel(
        base_url=api.url,
        api_key=KEY,
        name="claude-haiku-5-5",
        input_usd_per_million=0.10,
        output_usd_per_million=0.50,
        first_text_seconds=1,
    )


async def calls(db: AsyncSession) -> list[tuple[str, str | None, int | None, int | None, int | None]]:
    found = await db.scalars(select(ModelCall).order_by(ModelCall.started_at).execution_options(populate_existing=True))
    return [(one.state, one.error, one.input_tokens, one.output_tokens, one.cost_micros) for one in found]


async def ask_and_fail(pupil: Pupil) -> None:
    answer = await pupil.say(await pupil.start(place()), FOUNDED)
    assert (answer.status_code, answer.json()["code"]) == (503, "assistant_failed")


async def test_the_answer_is_checked_and_its_real_cost_written_down(pupil: Pupil, api: MessagesApi, db_session: AsyncSession):
    api.will(whole(GOOD[:20], GOOD[20:]))

    answer = await pupil.ask(FOUNDED, place())

    assert (answer["kind"], answer["text"], answer["citations"][0]["page"]) == ("answer", GOOD, 10)
    assert await calls(db_session) == [("succeeded", None, 200, 60, 50)]  # 200 x 0.10 + 60 x 0.50, in millionths


async def test_a_sentence_the_checks_refuse_is_not_shown_and_is_paid_for(
    pupil: Pupil, api: MessagesApi, db_session: AsyncSession
):
    api.will(whole("تأسست مدينة المرجان في عام 1890م [[1]]."))

    assert (await pupil.ask(FOUNDED, place()))["kind"] == "missing"
    ((state, error, *_),) = await calls(db_session)
    assert (state, error) == ("failed", "refused_unsupported")


async def test_an_answer_cut_by_the_limit_ends_at_a_whole_sentence(pupil: Pupil, api: MessagesApi, db_session: AsyncSession):
    api.will(begun() + thought() + text(f"{GOOD} والسبب الثاني هو") + ended("max_tokens", 3_900))

    answer = await pupil.ask(FOUNDED, place())

    assert (answer["text"], answer["cut"]) == (GOOD, True)
    assert await calls(db_session) == [("succeeded", None, 200, 3_900, 1_970)]


async def test_overloaded_once_is_tried_again(pupil: Pupil, api: MessagesApi, db_session: AsyncSession):
    api.will(Reply(error_body("overloaded_error"), status=529), whole(GOOD))

    assert (await pupil.ask(FOUNDED, place()))["text"] == GOOD
    assert [one[:2] for one in await calls(db_session)] == [("failed", "provider_overloaded"), ("succeeded", None)]


@pytest.mark.parametrize(
    ("reply", "error", "times"),
    [
        (Reply(error_body("authentication_error", f"invalid x-api-key {KEY}"), status=401), "key_refused", 1),
        (Reply(error_body("rate_limit_error"), status=429), "provider_busy", 2),
        (Reply(begun() + text(f"{GOOD} ثم") + broken("overloaded_error")), "provider_overloaded", 1),
        (Reply(begun() + thought() + ended("end_turn", 40)), "empty_answer", 1),
        (Reply(whole(GOOD), wait=3), "timeout", 2),
    ],
    ids=["401", "429", "breaks", "empty", "slow"],
)
async def test_a_failure_is_named_in_s12_and_the_key_is_nowhere(
    pupil: Pupil,
    api: MessagesApi,
    db_session: AsyncSession,
    caplog: pytest.LogCaptureFixture,
    reply: Reply,
    error: str,
    times: int,
):
    api.will(reply)

    with caplog.at_level(logging.DEBUG):
        await ask_and_fail(pupil)

    assert [one[1] for one in await calls(db_session)] == [error] * times
    assert any(KEY in value for value in api.headers[0].values())  # it was really used
    logged = "\n".join(logging.Formatter().format(record) for record in caplog.records)
    assert KEY not in logged
    assert FOUNDED not in logged
    assert await tables_that_hold(db_session, KEY) == []
    assert await tables_that_hold(db_session, FOUNDED) == ["s10_assistant.message"]


async def tables_that_hold(db: AsyncSession, words: str) -> list[str]:
    """Every table whose rows, written as text, hold the words."""
    tables = await db.execute(
        sql(
            "SELECT format('%I.%I', schemaname, tablename) FROM pg_tables"
            " WHERE schemaname NOT IN ('pg_catalog', 'information_schema') ORDER BY 1"
        )
    )
    found = []
    for (name,) in tables.all():
        if await db.scalar(sql(f"SELECT EXISTS (SELECT FROM {name} t WHERE strpos(t::text, :words) > 0)"), {"words": words}):
            found.append(name)

    return found


async def test_the_command_prints_the_answer_its_pages_and_what_was_sent(
    pupil: Pupil, api: MessagesApi, sessions: async_sessionmaker[AsyncSession], db_session: AsyncSession
):
    username = await db_session.scalar(
        select(User.username).join(Student, Student.account_id == User.id).where(Student.id == pupil.id)
    )
    assert username is not None
    here = OpenPlace(book_id=BOOK, page=10)
    api.will(whole(GOOD), Reply(error_body("authentication_error"), status=401))

    told = "\n".join(await ask(sessions, claude(api), username, FOUNDED, here))

    assert GOOD in told and "[[1]]" in told and "page 8 (sheet 10, book)" in told
    assert api.asked[0]["system"] in told and '"student_says"' in told and "$0.000050" in told
    assert KEY not in told and username not in told and str(pupil.id) not in told

    told = "\n".join(await ask(sessions, claude(api), username, FOUNDED, here))
    assert "PROBLEM: the provider refused the key" in told
