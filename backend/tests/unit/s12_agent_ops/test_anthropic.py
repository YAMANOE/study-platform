"""The Anthropic adapter against a stand-in server that replays the documented stream. No real call is made."""

import logging
from collections.abc import AsyncIterator

import pytest
from pydantic import SecretStr

from src.infrastructure.config.settings import settings
from src.modules.s12_agent_ops.exceptions import ModelUnavailableError
from src.modules.s12_agent_ops.model.anthropic_messages import ADDRESS, THINKING_TOKENS, AnthropicModel
from src.modules.s12_agent_ops.model.choose import chosen_model
from src.modules.s12_agent_ops.model.port import ModelError, Piece, Prompt, Turn, Usage, cost_micros, most_micros
from tests.messages_api import (
    KEY,
    MessagesApi,
    Reply,
    begun,
    broken,
    ended,
    error_body,
    event,
    messages_api,
    text,
    thought,
    whole,
)

PROMPT = Prompt(turns=[Turn("system", "قواعد"), Turn("user", "سؤال")], max_output_tokens=50)
STUDENT_WORDS = "سؤال"


@pytest.fixture
async def api() -> AsyncIterator[MessagesApi]:
    async with messages_api() as running:
        yield running


def adapter(api: MessagesApi, *, seconds: float = 2, effort: str = "low") -> AnthropicModel:
    return AnthropicModel(
        base_url=api.url,
        api_key=KEY,
        name="claude-haiku-5-5",
        input_usd_per_million=0.10,
        output_usd_per_million=0.50,
        first_text_seconds=seconds,
        effort=effort,
    )


async def hear(model: AnthropicModel, prompt: Prompt = PROMPT) -> list[Piece]:
    return [piece async for piece in model.answer(prompt)]


async def test_it_asks_as_the_documents_say_and_reads_the_stream(api: MessagesApi):
    api.will(whole("مرحبا ", "بك"))

    pieces = await hear(adapter(api))

    assert [piece.text for piece in pieces] == ["مرحبا ", "بك", ""]
    assert (pieces[-1].ended, pieces[-1].usage) == ("complete", Usage(200, 60))
    assert api.paths == ["/v1/messages"]
    assert api.asked == [
        {
            "model": "claude-haiku-5-5",
            "system": "قواعد",
            "messages": [{"role": "user", "content": "سؤال"}],
            "max_tokens": 50 + THINKING_TOKENS,
            "output_config": {"effort": "low"},
            "stream": True,
        }
    ]
    assert api.headers[0]["anthropic-version"]
    assert KEY in api.headers[0].get("authorization", "") + api.headers[0].get("x-api-key", "")


async def test_the_first_turn_is_the_students_and_none_is_empty(api: MessagesApi):
    api.will(whole("نعم"))
    turns = [Turn("system", "أ"), Turn("assistant", "قديم"), Turn("user", " "), Turn("user", "س"), Turn("assistant", "ج")]

    await hear(adapter(api, effort=""), Prompt([*turns, Turn("user", "ثم")], 50))

    assert [(one["role"], one["content"]) for one in api.asked[0]["messages"]] == [
        ("user", "س"),
        ("assistant", "ج"),
        ("user", "ثم"),
    ]
    assert "output_config" not in api.asked[0]


@pytest.mark.parametrize(
    ("reason", "how"),
    [
        ("end_turn", "complete"),
        ("max_tokens", "too_long"),
        ("model_context_window_exceeded", "too_long"),
        ("refusal", "refused"),
        ("a_reason_of_tomorrow", "refused"),
    ],
)
async def test_how_it_ended_is_told(api: MessagesApi, reason: str, how: str):
    api.will(begun() + text("نص") + ended(reason))

    last = (await hear(adapter(api)))[-1]

    assert (last.ended, last.usage) == (how, Usage(200, 60))


async def test_a_refusal_without_a_word_is_a_refusal_and_not_an_empty_answer(api: MessagesApi):
    api.will(begun() + ended("refusal", 0))

    assert await hear(adapter(api)) == [Piece(ended="refused", usage=Usage(200, 0))]


@pytest.mark.parametrize("reason", ["end_turn", "max_tokens"])
async def test_an_empty_answer_is_a_failure_that_tells_what_it_used(api: MessagesApi, reason: str):
    """``max_tokens`` here is a model that thought until its room was gone."""
    api.will(begun() + thought() + ended(reason, 900))
    heard = []

    with pytest.raises(ModelError, match="empty_answer") as failed:
        async for piece in adapter(api).answer(PROMPT):
            heard.append(piece)

    assert heard == [Piece(usage=Usage(200, 900))]
    assert not failed.value.temporary


@pytest.mark.parametrize(
    ("status", "body", "kind", "temporary"),
    [
        (401, error_body("authentication_error", "invalid x-api-key"), "key_refused", False),
        (403, error_body("permission_error"), "key_refused", False),
        (402, error_body("billing_error"), "no_credit", False),
        (400, error_body("invalid_request_error", "Your credit balance is too low to access the API."), "no_credit", False),
        (429, error_body("rate_limit_error", error_code="enforced_spend_limit_reached"), "no_credit", False),
        (429, error_body("rate_limit_error"), "provider_busy", True),
        (529, error_body("overloaded_error"), "provider_overloaded", True),
        (404, error_body("not_found_error", "model: claude-haiku-9"), "model_not_found", False),
        (400, error_body("invalid_request_error", "effort: not supported"), "http_400", False),
        (500, error_body("api_error"), "provider_error", True),
        (503, {"unknown": "shape"}, "http_503", True),
        (401, {"unknown": "shape"}, "key_refused", False),
    ],
)
async def test_a_refused_call_has_a_name(api: MessagesApi, status: int, body: dict, kind: str, temporary: bool):
    api.will(Reply(body, status=status))

    with pytest.raises(ModelError) as failed:
        await hear(adapter(api))

    assert (failed.value.kind, failed.value.temporary, str(failed.value)) == (kind, temporary, kind)
    assert len(api.asked) == 1  # the library does not try again by itself: each call is written down with its cost


@pytest.mark.parametrize(
    ("body", "kind", "temporary"),
    [
        (broken("overloaded_error"), "provider_overloaded", True),
        (broken("api_error"), "provider_error", True),
        (broken("a_kind_of_tomorrow"), "provider_error", True),
        ("", "connection_lost", True),
        ("event: content_block_delta\ndata: {broken\n\n", "unreadable_answer", False),
        (event("content_block_delta", index=1), "unreadable_answer", False),
    ],
)
async def test_a_stream_that_breaks_keeps_what_was_heard(api: MessagesApi, body: str, kind: str, temporary: bool):
    api.will(begun() + text("نصف جواب") + body)
    heard = []

    with pytest.raises(ModelError) as failed:
        async for piece in adapter(api).answer(PROMPT):
            heard.append(piece.text)

    assert heard == ["نصف جواب"]
    assert (failed.value.kind, failed.value.temporary) == (kind, temporary)


async def test_a_connection_cut_in_the_middle(api: MessagesApi):
    api.will(Reply(begun() + text("نصف جواب"), cut=True))

    with pytest.raises(ModelError, match="connection_lost"):
        await hear(adapter(api))


@pytest.mark.parametrize(
    "reply", [Reply(whole("نعم"), wait=5), Reply("", wait_after=begun() + thought())], ids=["silent", "thinks"]
)
async def test_the_first_word_is_waited_for_so_long_and_no_longer(api: MessagesApi, reply: Reply):
    """Also when bytes keep coming, as they do while a model thinks."""
    api.will(reply)

    with pytest.raises(ModelError, match="timeout") as failed:
        await hear(adapter(api, seconds=0.3))

    assert failed.value.temporary


async def test_no_server_at_all():
    model = adapter(MessagesApi(url="http://127.0.0.1:1"))

    with pytest.raises(ModelError, match="connection_lost"):
        await hear(model)


def test_the_estimate_is_above_the_cost_and_counts_the_thinking():
    model = adapter(MessagesApi(url="http://127.0.0.1:1"))

    assert cost_micros(model, Usage(10_000, 1_000)) == 1_500
    assert most_micros(model, PROMPT) == round(9 * 0.10 + (50 + THINKING_TOKENS) * 0.50)


# --- the key ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "reply",
    [
        Reply(whole("نعم")),
        Reply(error_body("authentication_error", f"invalid x-api-key {KEY}"), status=401),
        Reply(begun() + broken("api_error")),
        Reply(begun(), cut=True),
    ],
)
async def test_the_key_and_the_students_words_are_in_no_log_and_no_error(
    api: MessagesApi, reply: Reply, caplog: pytest.LogCaptureFixture
):
    model = adapter(api)
    api.will(reply)

    with caplog.at_level(logging.DEBUG):
        try:
            await hear(model)
        except ModelError as error:
            kept = "".join(logging.Formatter().formatException((type(error), error, error.__traceback__)))
            assert KEY not in f"{error!r} {error.detail} {kept}"

    logged = "\n".join(logging.Formatter().format(record) for record in caplog.records)
    assert KEY not in logged
    assert STUDENT_WORDS not in logged


async def test_a_key_that_no_header_can_carry_is_in_no_error(api: MessagesApi):
    model = adapter(api)
    model._key = f"{KEY}\nمفتاح"

    with pytest.raises(ModelError) as failed:
        await hear(model)

    assert KEY not in "".join(logging.Formatter().formatException((ModelError, failed.value, failed.value.__traceback__)))


# --- choosing -----------------------------------------------------------------------------------------------------

GIVEN = {
    "MODEL_ADAPTER": "anthropic",
    "MODEL_BASE_URL": "",
    "MODEL_API_KEY": SecretStr(KEY),
    "MODEL_NAME": "claude-haiku-5-5",
    "MODEL_INPUT_USD_PER_MILLION": 0.10,
    "MODEL_OUTPUT_USD_PER_MILLION": 0.50,
}


@pytest.fixture
def chosen(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in GIVEN.items():
        monkeypatch.setattr(settings, name, value)


def test_it_needs_no_address(chosen: None):
    model = chosen_model()

    assert isinstance(model, AnthropicModel)
    assert (model.name, model._address, model._effort) == ("claude-haiku-5-5", ADDRESS, "low")


@pytest.mark.parametrize(
    "missing", ["MODEL_API_KEY", "MODEL_NAME", "MODEL_INPUT_USD_PER_MILLION", "MODEL_OUTPUT_USD_PER_MILLION"]
)
def test_without_its_key_or_price_it_names_what_is_missing(chosen: None, monkeypatch: pytest.MonkeyPatch, missing: str):
    monkeypatch.setattr(settings, missing, SecretStr("") if missing == "MODEL_API_KEY" else type(GIVEN[missing])())

    with pytest.raises(ModelUnavailableError, match=missing) as refused:
        chosen_model()

    assert KEY not in str(refused.value)
