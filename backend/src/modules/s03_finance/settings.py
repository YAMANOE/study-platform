"""Settings of S03."""

from pydantic_settings import BaseSettings

from ...infrastructure.config.base import config


class FinanceSettings(BaseSettings):
    ACTIVATION_CODE_DAYS: int = config("ACTIVATION_CODE_DAYS", default=7, cast=int)
    """How long a code waits to be used. No document gives a number: 7 is a proposal, and the owners decide."""
    CODE_BATCH_MAX: int = config("CODE_BATCH_MAX", default=200, cast=int)
    """How many codes one batch may hold. Whoever holds such a code may use it, so the numbers stay small."""
    CODE_BATCH_MAX_A_DAY: int = config("CODE_BATCH_MAX_A_DAY", default=500, cast=int)
    """How many codes all the batches of 24 hours may hold."""
