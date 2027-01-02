"""Settings of sign-up. Each one an owner still has to decide is here once, with its default."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings

from ...infrastructure.config.base import config


class SignupSettings(BaseSettings):
    """How a student proves the family's number and the email, and how the codes are sent."""

    SIGNUP_CONFIRMATION: Literal["either", "phone", "both"] = config("SIGNUP_CONFIRMATION", default="either")  # type: ignore[assignment]
    """What has to be confirmed before the account exists. ``either`` takes one code over either channel, and leaves the
    other address unconfirmed until the student confirms it later. A code proves only the address it went to."""
    SIGNUP_ACCOUNTS_PER_PHONE: int = Field(default=config("SIGNUP_ACCOUNTS_PER_PHONE", default=5, cast=int), ge=1)
    """Open accounts that may hold one confirmed family number."""
    SIGNUP_CODE_LIFETIME_SECONDS: int = Field(default=config("SIGNUP_CODE_LIFETIME_SECONDS", default=600, cast=int), ge=60)
    SIGNUP_RESEND_SECONDS: int = Field(default=config("SIGNUP_RESEND_SECONDS", default=30, cast=int), ge=1)
    """The wait before another code to the same address. 30 is what the approved screen counts down."""
    SIGNUP_WHATSAPP_SENDER: Literal["development", "provider"] = config("SIGNUP_WHATSAPP_SENDER", default="development")  # type: ignore[assignment]
    SIGNUP_EMAIL_SENDER: Literal["development", "provider"] = config("SIGNUP_EMAIL_SENDER", default="development")  # type: ignore[assignment]
    """``development`` writes the code to the log and to a table, and works only where ENVIRONMENT is development or
    local. ``provider`` is not written yet: no provider is chosen, and a channel set to it answers 503."""
