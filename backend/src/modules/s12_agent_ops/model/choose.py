"""Which model answers, from the settings alone. The owner chooses; the program only refuses what is incomplete."""

from functools import lru_cache

from ....infrastructure.config.base import EnvironmentOption
from ....infrastructure.config.settings import settings
from ....infrastructure.logging import get_logger
from ..exceptions import ModelUnavailableError
from .anthropic_messages import AnthropicModel
from .chat_completions import ChatCompletionsModel
from .fake import FakeModel
from .port import Model

logger = get_logger()

NEEDED = (
    "MODEL_BASE_URL",
    "MODEL_API_KEY",
    "MODEL_NAME",
    "MODEL_INPUT_USD_PER_MILLION",
    "MODEL_OUTPUT_USD_PER_MILLION",
)


@lru_cache(maxsize=1)
def _fake() -> FakeModel:
    return FakeModel()


def chosen_model() -> Model:
    """The model the settings name. A dependency of the routes, so a test puts its own in its place.

    Raises:
        ModelUnavailableError: None is named, a setting is missing, or the stand-in is named in production.
    """
    if settings.MODEL_ADAPTER == "none":
        raise ModelUnavailableError("MODEL_ADAPTER is none")
    if settings.MODEL_ADAPTER == "fake":
        if settings.ENVIRONMENT is EnvironmentOption.PRODUCTION:
            raise ModelUnavailableError("the stand-in model does not run in production")
        return _fake()

    key = settings.MODEL_API_KEY.get_secret_value()
    given = {name: key if name == "MODEL_API_KEY" else getattr(settings, name) for name in NEEDED}
    if settings.MODEL_ADAPTER == "anthropic":
        del given["MODEL_BASE_URL"]  # its address is known
    missing = [name for name, value in given.items() if not value]
    if missing:
        logger.error(f"The assistant's model cannot start. Missing settings: {', '.join(missing)}")
        raise ModelUnavailableError(f"missing settings: {', '.join(missing)}")

    if settings.MODEL_ADAPTER == "anthropic":
        return AnthropicModel(
            base_url=settings.MODEL_BASE_URL,
            api_key=key,
            name=settings.MODEL_NAME,
            input_usd_per_million=settings.MODEL_INPUT_USD_PER_MILLION,
            output_usd_per_million=settings.MODEL_OUTPUT_USD_PER_MILLION,
            first_text_seconds=settings.MODEL_FIRST_TEXT_SECONDS,
            effort=settings.MODEL_EFFORT,
        )

    return ChatCompletionsModel(
        base_url=settings.MODEL_BASE_URL,
        api_key=key,
        name=settings.MODEL_NAME,
        input_usd_per_million=settings.MODEL_INPUT_USD_PER_MILLION,
        output_usd_per_million=settings.MODEL_OUTPUT_USD_PER_MILLION,
        first_text_seconds=settings.MODEL_FIRST_TEXT_SECONDS,
    )
