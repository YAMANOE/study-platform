import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ...infrastructure.config.settings import settings
from ..common.schemas import EncodableText
from ..s01_identity.user.constants import USERNAME_MAX_LENGTH
from ..s04_entitlements.catalogue import Plan
from .constants import (
    BATCH_DAYS,
    BATCH_MAX_DAYS,
    LABEL_MAX_LENGTH,
    MAX_MONTHS,
    REASON_MAX_LENGTH,
    TRANSFER_REF_MAX_LENGTH,
    TYPED_MAX_LENGTH,
    CodeState,
)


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
    student_id: uuid.UUID | None
    """Null for a code of a batch until it is used."""
    username: str | None
    """Null too for all but the owners (D277)."""
    plan: Plan
    months: int
    transfer_ref: str | None
    batch_id: uuid.UUID | None
    serial: int | None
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


class BatchMake(EncodableText):
    model_config = ConfigDict(extra="forbid")

    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LABEL_MAX_LENGTH)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=REASON_MAX_LENGTH)]
    plan: Plan
    months: Annotated[int, Field(ge=1, le=MAX_MONTHS)] = 1
    size: Annotated[int, Field(ge=1, le=settings.CODE_BATCH_MAX)]
    valid_days: Annotated[int, Field(ge=1, le=BATCH_MAX_DAYS)] = BATCH_DAYS


class BatchChange(BaseModel):
    """An activation or a stop, as the operation id remembers it."""

    batch_id: uuid.UUID
    reason: str | None = None


class BatchRead(BaseModel):
    id: uuid.UUID
    label: str
    reason: str
    plan: Plan
    months: int
    size: int
    used: int
    revoked: int
    issued_by: int
    issued_by_name: str | None
    issued_at: datetime
    expires_at: datetime
    activated_at: datetime | None
    stopped_at: datetime | None
    stop_reason: str | None


class CodeOnPaper(BaseModel):
    serial: int
    code: str


class BatchMade(BatchRead):
    codes: list[CodeOnPaper] | None
    """Every whole code, in the first answer only. Null when the same operation id is sent again."""


class BatchPage(BaseModel):
    batches: list[BatchRead]
    next_before: uuid.UUID | None
