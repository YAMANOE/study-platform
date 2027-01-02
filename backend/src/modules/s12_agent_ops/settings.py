"""Settings of the model behind the assistant. Nothing is chosen here: without them no model answers."""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings

from ...infrastructure.config.base import config


class ModelSettings(BaseSettings):
    MODEL_ADAPTER: Literal["none", "fake", "anthropic", "chat_completions"] = config("MODEL_ADAPTER", default="none")  # type: ignore[assignment]
    """``fake`` is for development and refuses to run in production. ``chat_completions`` needs the five below, and
    ``anthropic`` all of them but the address."""
    MODEL_BASE_URL: str = config("MODEL_BASE_URL", default="")
    """Up to and without ``/chat/completions``. Left empty for ``anthropic``, unless its calls go through a gateway."""
    MODEL_API_KEY: SecretStr = SecretStr(config("MODEL_API_KEY", default=""))
    MODEL_NAME: str = config("MODEL_NAME", default="")
    MODEL_INPUT_USD_PER_MILLION: float = config("MODEL_INPUT_USD_PER_MILLION", default=0.0, cast=float)
    """The price of a million tokens. Without it no ceiling can be kept, so the adapter refuses to start."""
    MODEL_OUTPUT_USD_PER_MILLION: float = config("MODEL_OUTPUT_USD_PER_MILLION", default=0.0, cast=float)
    MODEL_EFFORT: Literal["", "low", "medium", "high", "xhigh", "max"] = config("MODEL_EFFORT", default="low")  # type: ignore[assignment]
    """Of ``anthropic``: how much it thinks before it writes, which costs time and output tokens. Empty: not sent."""
    MODEL_FIRST_TEXT_SECONDS: float = config("MODEL_FIRST_TEXT_SECONDS", default=15.0, cast=float)
    MODEL_TOTAL_SECONDS: float = config("MODEL_TOTAL_SECONDS", default=60.0, cast=float)

    ASSISTANT_REPLIES_PER_DAY: int = config("ASSISTANT_REPLIES_PER_DAY", default=30, cast=int)
    """Of one student, in a day of Jordan's time. A guard against runaway use, and no plan's allowance (D245)."""
    ASSISTANT_USD_PER_DAY: float = config("ASSISTANT_USD_PER_DAY", default=5.0, cast=float)
    """Of all students together. Reaching it stops the assistant and nothing else."""
    ASSISTANT_USD_PER_STUDENT_MONTH: float = config("ASSISTANT_USD_PER_STUDENT_MONTH", default=0.0, cast=float)
    """The student's ceiling of D245. 0 while no price is set: the cost is counted and stops nobody."""
