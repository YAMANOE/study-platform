"""The model's port: the one real adapter against its documented stream, and what is refused before it is asked."""

import json

import httpx
import pytest
from pydantic import SecretStr

from src.infrastructure.config.base import EnvironmentOption
from src.infrastructure.config.settings import settings
from src.modules.s12_agent_ops.exceptions import ModelUnavailableError
from src.modules.s12_agent_ops.model.anthropic_messages import AnthropicModel
from src.modules.s12_agent_ops.model.chat_completions import ChatCompletionsModel
from src.modules.s12_agent_ops.model.choose import NEEDED, chosen_model
from src.modules.s12_agent_ops.model.fake import FakeModel
from src.modules.s12_agent_ops.model.port import ModelError, Prompt, Turn, Usage, cost_micros, most_micros

PROMPT = Prompt(turns=[Turn("system", "قواعد"), Turn("user", "سؤال")], max_output_tokens=50)


def chunk(**more: object) -> str:
    return f"data: {json.dumps(more, ensure_ascii=False)}\n\n"


def said(text: str, reason: str | None = None) -> str:
    return chunk(choices=[{"index": 0, "delta": {"content": text}, "finish_reason": reason}])


WHOLE = (
    said("مرحبا ")
    + said("بك", "stop")
    + chunk(choices=[], usage={"prompt_tokens": 9, "completion_tokens": 2})
    + "data: [DONE]\n\n"
)


def adapter(handler) -> ChatCompletionsModel:
    return ChatCompletionsModel(
        base_url="https://model.test/v1/",
        api_key="a-key",
        name="a-model",
        input_usd_per_million=2,
        output_usd_per_million=10,
        first_text_seconds=1,
        transport=httpx.MockTransport(handler),
    )


async def hear(model: ChatCompletionsModel) -> tuple[str, object, Usage | None]:
    pieces = [piece async for piece in model.answer(PROMPT)]

    return "".join(piece.text for piece in pieces), pieces[-1].ended, pieces[-1].usage


async def test_it_asks_as_the_documents_say_and_reads_the_stream():
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text=WHOLE, headers={"Content-Type": "text/event-stream"})

    assert await hear(adapter(answer)) == ("مرحبا بك", "complete", Usage(9, 2))
    assert (str(seen[0].url), seen[0].headers["Authorization"]) == ("https://model.test/v1/chat/completions", "Bearer a-key")
    assert json.loads(seen[0].content) == {
        "model": "a-model",
        "messages": [{"role": "system", "content": "قواعد"}, {"role": "user", "content": "سؤال"}],
        "max_completion_tokens": 50,
        "stream": True,
        "stream_options": {"include_usage": True},
        "store": False,
    }


@pytest.mark.parametrize(
    ("reason", "ended"), [("length", "too_long"), ("content_filter", "refused"), ("tool_calls", "refused")]
)
async def test_how_it_ended_is_told(reason: str, ended: str):
    assert (await hear(adapter(lambda _: httpx.Response(200, text=said("نص", reason)))))[1] == ended


@pytest.mark.parametrize(
    ("status", "text", "kind", "temporary"),
    [
        (401, "", "key_refused", False),
        (429, "", "provider_busy", True),
        (500, "", "http_500", True),
        (400, "", "http_400", False),
        (200, said("نصف جواب"), "connection_lost", True),
        (200, "data: {broken\n\n", "unreadable_answer", False),
        (200, chunk(error={"message": "SECRET"}), "provider_error", True),
    ],
)
async def test_a_failure_has_a_name_and_says_nothing_else(status: int, text: str, kind: str, temporary: bool):
    with pytest.raises(ModelError) as failed:
        await hear(adapter(lambda _: httpx.Response(status, text=text)))

    assert (failed.value.kind, failed.value.temporary, str(failed.value)) == (kind, temporary, kind)


async def test_a_silent_provider_is_a_timeout():
    def silent(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(ModelError, match="timeout"):
        await hear(adapter(silent))


def test_cost_is_in_millionths_and_the_estimate_is_above_it():
    model = adapter(lambda _: httpx.Response(200))

    assert cost_micros(model, Usage(1_000, 100)) == 3_000
    assert most_micros(model, PROMPT) == 9 * 2 + 50 * 10


# --- choosing -----------------------------------------------------------------------------------------------------


def test_nothing_is_chosen_by_default():
    with pytest.raises(ModelUnavailableError):
        chosen_model()


def test_the_stand_in_does_not_run_in_production(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "MODEL_ADAPTER", "fake")
    assert isinstance(chosen_model(), FakeModel)

    monkeypatch.setattr(settings, "ENVIRONMENT", EnvironmentOption.PRODUCTION)
    with pytest.raises(ModelUnavailableError):
        chosen_model()


@pytest.mark.parametrize("missing", NEEDED)
def test_a_real_one_without_its_key_or_price_names_what_is_missing(monkeypatch: pytest.MonkeyPatch, missing: str):
    given = {
        "MODEL_ADAPTER": "chat_completions",
        "MODEL_BASE_URL": "https://model.test/v1",
        "MODEL_API_KEY": SecretStr("a-key"),
        "MODEL_NAME": "a-model",
        "MODEL_INPUT_USD_PER_MILLION": 1.0,
        "MODEL_OUTPUT_USD_PER_MILLION": 1.0,
    }
    for name, value in given.items():
        monkeypatch.setattr(settings, name, value)
    assert isinstance(chosen_model(), ChatCompletionsModel)

    monkeypatch.setattr(settings, missing, SecretStr("") if missing == "MODEL_API_KEY" else type(given[missing])())
    with pytest.raises(ModelUnavailableError, match=missing):
        chosen_model()


def test_no_adapter_that_reaches_a_provider_is_given_a_students_handwriting():
    """The port carries words alone, so only the stand-in may be asked to correct a sheet (D268)."""
    assert (AnthropicModel.reads_sheets, ChatCompletionsModel.reads_sheets, FakeModel().reads_sheets) == (False, False, True)
