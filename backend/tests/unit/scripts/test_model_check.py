"""The one call that says whether the key works, against the stand-in server."""

import pytest
from pydantic import SecretStr

from scripts import model_check
from src.infrastructure.config.base import EnvironmentOption
from src.infrastructure.config.settings import settings
from tests.messages_api import KEY, MessagesApi, Reply, error_body, messages_api, whole


@pytest.fixture
async def api(monkeypatch: pytest.MonkeyPatch):
    async with messages_api() as running:
        given = {
            "MODEL_ADAPTER": "anthropic",
            "MODEL_BASE_URL": running.url,
            "MODEL_API_KEY": SecretStr(KEY),
            "MODEL_NAME": "claude-haiku-5-5",
            "MODEL_INPUT_USD_PER_MILLION": 0.10,
            "MODEL_OUTPUT_USD_PER_MILLION": 0.50,
        }
        for name, value in given.items():
            monkeypatch.setattr(settings, name, value)
        yield running


async def test_it_says_in_one_line_that_it_answered(api: MessagesApi, capsys: pytest.CaptureFixture[str]):
    api.will(whole("ready"))

    await model_check.main()

    out, err = capsys.readouterr()
    assert out == "OK: anthropic answered with the model claude-haiku-5-5 (200 tokens in, 60 out, about $0.000050).\n"
    assert KEY not in out + err


@pytest.mark.parametrize(
    ("status", "body", "says"),
    [
        (401, error_body("authentication_error", f"invalid {KEY}"), "refused the key"),
        (400, error_body("invalid_request_error", "Your credit balance is too low"), "no credit"),
        (404, error_body("not_found_error", "model: claude-haiku-5-5"), "does not know the model"),
        (400, error_body("invalid_request_error", "output_config: Extra inputs"), "It said: output_config: Extra inputs"),
        (529, error_body("overloaded_error"), "overloaded"),
    ],
)
async def test_it_says_why_not_and_never_the_key(
    api: MessagesApi, capsys: pytest.CaptureFixture[str], status: int, body: dict, says: str
):
    api.will(Reply(body, status=status))

    with pytest.raises(SystemExit):
        await model_check.main()

    out, err = capsys.readouterr()
    assert says in err and "\nFIX: " in err
    assert KEY not in out + err


async def test_no_network(api: MessagesApi, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    monkeypatch.setattr(settings, "MODEL_BASE_URL", "http://127.0.0.1:1")

    with pytest.raises(SystemExit):
        await model_check.main()

    assert "could not be reached" in capsys.readouterr().err


async def test_it_refuses_outside_development(api: MessagesApi, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", EnvironmentOption.PRODUCTION)

    with pytest.raises(SystemExit):
        await model_check.main()

    assert api.asked == []
