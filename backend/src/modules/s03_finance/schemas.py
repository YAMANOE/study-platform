import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..common.schemas import EncodableText
from ..s01_identity.user.constants import USERNAME_MAX_LENGTH
from ..s04_entitlements.catalogue import Plan
from .constants import MAX_MONTHS, REASON_MAX_LENGTH, TRANSFER_REF_MAX_LENGTH, TYPED_MAX_LENGTH, CodeState


class CodeIssue(EncodableText):
    model_config = ConfigDict(extra="forbid")

    username: Annotated[
        str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=USERNAME_MAX_LENGTH)
    ]
    plan: Plan
    months: Annotated[int, Field(ge=1, le=MAX_MONTHS)] = 1
    transfer_ref: Annotated[
        str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=TRANSFER_REF_MAX_LENGTH)
    ]


class CodeRevoke(EncodableText):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=REASON_MAX_LENGTH)]


class CodeRevocation(CodeRevoke):
    """One revocation, as the operation id remembers it."""

    code_id: uuid.UUID


class CodeUse(EncodableText):
    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TYPED_MAX_LENGTH)]


class CodeRead(BaseModel):
    id: uuid.UUID
    tail: str
    """The last four signs. The whole code is shown once, when it is issued."""
    student_id: uuid.UUID
    username: str | None
    plan: Plan
    months: int
    transfer_ref: str
    state: CodeState
    issued_by: int
    issued_by_name: str | None
    issued_at: datetime
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None
    revoke_reason: str | None


class CodeIssued(CodeRead):
    code: str


class CodePage(BaseModel):
    codes: list[CodeRead]
    next_before: uuid.UUID | None


class CodeUsed(BaseModel):
    plan: Plan
    starts_at: datetime
    """Now, or when the plan the student already has ends."""
    ends_at: datetime
