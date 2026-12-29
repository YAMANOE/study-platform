import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..common.schemas import EncodableText, within_utc_range
from .catalogue import Plan, Unit
from .constants import REASON_MAX_LENGTH, EntitlementState, Source

Moment = Annotated[AwareDatetime, AfterValidator(within_utc_range)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=REASON_MAX_LENGTH)]


class PlanRead(BaseModel):
    key: Plan
    title: str
    feature_count: int
    added_count: int
    """How many of them the plan before it does not have."""


class FixedLimitRead(BaseModel):
    maximum: int
    per: Annotated[str, Field(examples=["question"])]


class FeatureRead(BaseModel):
    key: Annotated[str, Field(examples=["practice.hints"])]
    section: str
    title: str
    plans: list[Plan]
    fixed_limits: list[FixedLimitRead]


class PlanCatalogue(BaseModel):
    """The plans side by side. No prices: none is decided (D245)."""

    plans: list[PlanRead]
    features: list[FeatureRead]


class EntitlementGrant(EncodableText):
    model_config = ConfigDict(extra="forbid")

    student_id: uuid.UUID
    plan: Plan
    starts_at: Annotated[Moment | None, Field(description="Now, when left out.")] = None
    ends_at: Moment
    reason: Reason

    @model_validator(mode="after")
    def _ends_after_it_starts(self) -> "EntitlementGrant":
        if self.starts_at is not None and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")

        return self


class EntitlementRevoke(EncodableText):
    model_config = ConfigDict(extra="forbid")

    reason: Reason


class EntitlementRevocation(EntitlementRevoke):
    """One revocation, as the operation id remembers it."""

    entitlement_id: uuid.UUID


class EntitlementRead(BaseModel):
    """What staff see, history included."""

    id: uuid.UUID
    student_id: uuid.UUID
    plan: Plan
    source: Source
    state: EntitlementState
    starts_at: datetime
    ends_at: datetime
    reason: str
    granted_by: int
    granted_at: datetime
    revoked_at: datetime | None
    revoked_by: int | None
    revoke_reason: str | None


class EntitlementHistory(BaseModel):
    student_id: uuid.UUID
    entitlements: list[EntitlementRead]


class MyPeriod(BaseModel):
    plan: Plan
    title: str
    source: Source
    starts_at: datetime
    ends_at: datetime


class Allowance(BaseModel):
    unit: Unit
    limit: int | None
    """Null until the number is decided. Use is counted all the same."""
    used: int
    """Confirmed, and held for an action still running."""
    remaining: int | None
    near_limit: bool


class MyFeature(FeatureRead):
    open: bool
    locked_by: Annotated[str | None, Field(examples=["feature_not_in_plan"])]
    """The ``code`` a guarded endpoint would answer with."""
    allowance: Allowance | None
    """Only for an open feature whose use is counted."""


class MyPlan(BaseModel):
    current: MyPeriod | None
    next: MyPeriod | None
    consented: bool
    features: list[MyFeature]
