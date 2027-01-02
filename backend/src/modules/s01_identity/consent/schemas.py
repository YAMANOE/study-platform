from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ...common.schemas import EncodableText
from .constants import TOKEN_MAX_LENGTH, ConsentKind, Withdrawer

Token = Annotated[str, Field(min_length=1, max_length=TOKEN_MAX_LENGTH, description="What follows # in the link.")]
TextVersion = Annotated[str, Field(min_length=1, max_length=40, description="The version of the text that was shown.")]


class ConsentRead(BaseModel):
    kind: ConsentKind
    given_at: datetime
    text: str
    text_version: str
    withdrawn_at: datetime | None
    withdrawn_by: Withdrawer | None


class ConsentStatus(BaseModel):
    in_force: bool
    consent: ConsentRead | None
    """The last one given, withdrawn or not."""
    adult_text: str
    """What a student of 18 or more agrees to alone."""
    text_version: str


class LinkRequest(BaseModel):
    """Nothing to say. Here so the operation id has a body to remember."""

    model_config = ConfigDict(extra="forbid")


class ConsentLinkCreated(BaseModel):
    expires_at: datetime


class ConsentLinkRead(ConsentLinkCreated):
    link: str
    """The student sends it themselves. The platform sends nothing."""


class SelfConsent(EncodableText):
    model_config = ConfigDict(extra="forbid")

    birth_date: date
    text_version: TextVersion
    agreed: Literal[True]


class TokenOnly(EncodableText):
    model_config = ConfigDict(extra="forbid")

    token: Token


class GuardianPage(BaseModel):
    """What a guardian sees: whose account, and what they agree to. No marks and no conversations (D246, D197)."""

    student_name: str
    text: str
    text_version: str
    expires_at: datetime


class GuardianConsent(TokenOnly):
    text_version: TextVersion
    agreed: Literal[True]


class GuardianConsentGiven(BaseModel):
    given_at: datetime
    withdrawal_link: str
    """For the guardian to keep: the way to withdraw without an account."""


class ConsentWithdrawn(BaseModel):
    withdrawn_at: datetime
