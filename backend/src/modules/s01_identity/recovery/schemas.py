import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ....infrastructure.auth.password_policy import password_policy
from ...common.schemas import EncodableText
from ..consent.constants import TOKEN_MAX_LENGTH
from ..user.constants import USERNAME_MAX_LENGTH
from .constants import REASON_MAX_LENGTH, STATEMENT_MAX_LENGTH, Basis, Decision, Evidence, RequestState

TypedUsername = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=USERNAME_MAX_LENGTH)
]


class Asked(EncodableText):
    model_config = ConfigDict(extra="forbid")


class CodeStatus(BaseModel):
    issued_at: datetime | None
    """When the code in force was issued. The code itself is never shown again."""


class CodeReplace(Asked):
    password: Annotated[str, Field(min_length=1, description="The student's current password, typed again (D159).")]


class CodeIssued(BaseModel):
    recovery_code: Annotated[str, Field(examples=["7K2M-9QXD-4T8A-W3EH"], description="Shown once.")]
    issued_at: datetime


class CodeUse(Asked):
    username: TypedUsername
    recovery_code: Annotated[str, Field(min_length=1, max_length=60)]
    new_password: password_policy.body_field()  # type: ignore[valid-type]


class Recovered(BaseModel):
    username: str
    recovery_code: str
    """The next one, shown once. The one that was used is worth nothing now."""


class RequestAsk(Asked):
    username: TypedUsername | None = None
    """What the person remembers of it, or nothing. The answer does not say whether it exists."""
    statement: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=STATEMENT_MAX_LENGTH)]


class RequestAsked(BaseModel):
    reference: str
    link: Annotated[str, Field(description="Follows the request, and sets the password once it is approved.")]


class RequestToken(Asked):
    token: Annotated[str, Field(max_length=TOKEN_MAX_LENGTH)]


class RequestStatus(BaseModel):
    reference: str
    state: RequestState
    asked_at: datetime
    approved_until: datetime | None
    usable: bool
    """Whether a new password can be set with it now."""


class RequestComplete(RequestToken):
    new_password: password_policy.body_field()  # type: ignore[valid-type]


class DecisionRead(BaseModel):
    decision: Decision
    basis: Basis | None
    evidence: list[Evidence]
    reason: str | None
    decided_by: int
    decided_at: datetime


class RequestRead(BaseModel):
    """What the person who checks sees. It says nothing of the family's other accounts (D165).

    ``username``, ``statement`` and each decision's ``reason`` are null for all but the owners: people type names and
    phones there (D277).
    """

    id: uuid.UUID
    reference: str
    username: str | None
    statement: str | None
    state: RequestState
    asked_at: datetime
    student_id: uuid.UUID | None
    approved_until: datetime | None
    completed_at: datetime | None
    decisions: list[DecisionRead]


class RequestList(BaseModel):
    requests: list[RequestRead]


class RequestDecide(Asked):
    decision: Decision
    username: TypedUsername | None = None
    """Of the account it is, to approve. The request may name another, or none."""
    basis: Basis | None = None
    evidence: Annotated[list[Evidence], Field(max_length=len(Evidence))] = []
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=REASON_MAX_LENGTH)]

    @model_validator(mode="after")
    def _approval_names_an_account(self) -> Self:
        if self.decision is Decision.APPROVE and (self.username is None or self.basis is None):
            raise ValueError("an approval names the account's username and its basis")

        return self


class RequestDecision(RequestDecide):
    """One decision, as the operation id remembers it."""

    request_id: uuid.UUID
