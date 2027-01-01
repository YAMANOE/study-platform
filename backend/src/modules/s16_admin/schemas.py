import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

from ..s01_identity.consent.constants import ConsentKind
from ..s04_entitlements.catalogue import Plan
from ..s04_entitlements.schemas import EntitlementRead
from .constants import ActorKind, Outcome, TargetKind


class PlanFilter(StrEnum):
    BASIC = "basic"
    PLUS = "plus"
    PRO = "pro"
    NONE = "none"


class MeRead(BaseModel):
    """Who is at the panel, and what it may show them."""

    name: str
    username: str
    owner: bool
    permissions: list[str]


class SignedIn(BaseModel):
    """``csrf_token`` is null, with ``second_step``, while the password alone is not enough."""

    second_step: bool
    csrf_token: str | None = None
    ends_at: datetime | None = None


class ActionRead(BaseModel):
    position: int
    at: datetime
    actor_kind: ActorKind
    actor_id: str
    actor_name: str | None
    action: str
    detail: str | None
    outcome: Outcome
    target_kind: TargetKind | None
    target_id: str | None
    target_name: str | None
    """A student's username, for those who may see who students are. Nothing for the other kinds."""
    reason: str | None
    """What its author typed, which may name a student: null as well for those who may not see who students are."""
    device: str | None


class ActionPage(BaseModel):
    actions: list[ActionRead]
    next_before: int | None
    """Send it as ``before`` for the next page. Null on the last one."""


class StudentLine(BaseModel):
    """``username`` and ``name`` are null for all but the owners (D277)."""

    id: uuid.UUID
    username: str | None
    name: str | None
    grade: int
    track: str | None
    created_at: datetime
    plan: Plan | None
    plan_ends_at: datetime | None
    consent: ConsentKind | None
    device_count: int
    last_activity_at: datetime | None


class StudentPage(BaseModel):
    students: list[StudentLine]
    next_before: uuid.UUID | None


class StudentDeviceRead(BaseModel):
    name: str | None
    """The student typed it, so it may hold their own name."""
    created_at: datetime
    last_activity_at: datetime
    studying: bool


class StudentDetail(BaseModel):
    """One student as staff see them. No conversation, attempt or answer, and not the code drawn on their pages:
    only an owner may lead that back to an account, from a report and with a reason (D150, D161). The
    names, the phone and the email are null for all but the owners (D277)."""

    id: uuid.UUID
    username: str | None
    name: str | None
    grade: int
    track: str | None
    created_at: datetime
    family_phone: str | None
    """Its last four digits."""
    family_phone_verified: bool
    email: str | None
    """Its first letter and its last part."""
    email_verified: bool
    consent: ConsentKind | None
    devices: list[StudentDeviceRead]
    periods: list[EntitlementRead]
    staff_names: dict[int, str]
    """Of the accounts named in ``periods``."""
