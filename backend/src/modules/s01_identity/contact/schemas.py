from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from ...common.schemas import EncodableText
from .addresses import WESTERN_DIGITS
from .constants import CODE_LENGTH, Channel


def _as_digits(typed: Any) -> Any:
    return "".join(typed.translate(WESTERN_DIGITS).split()) if isinstance(typed, str) else typed


TypedCode = Annotated[
    str,
    BeforeValidator(_as_digits),
    Field(pattern=rf"^[0-9]{{{CODE_LENGTH}}}$", examples=["048213"], description="Arabic or Western digits."),
]


class CodeSent(BaseModel):
    """What the page needs for its clock. It says nothing about whether the message arrived."""

    channel: Channel
    expires_at: datetime
    resend_at: datetime
    """From when another code to the same address may be asked for."""
    codes_left: int
    """How many more may be asked for within the hour."""


class CodeAsk(EncodableText):
    model_config = ConfigDict(extra="forbid")

    channel: Channel


class CodeConfirm(EncodableText):
    model_config = ConfigDict(extra="forbid")

    code: TypedCode


class ContactState(BaseModel):
    family_phone_verified: bool
    email_verified: bool
