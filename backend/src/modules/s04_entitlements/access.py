"""The question other modules ask: may this student use this feature now?

``require_feature`` guards a route, and ``check_feature`` asks from inside one. Neither shows S04's tables.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.dependencies import AsyncSessionDep
from ..common.exceptions import PermissionDeniedError
from ..s01_identity.consent.service import has_consent
from ..s01_identity.student.routes import CurrentStudentDep
from .catalogue import Feature, Plan, feature_of
from .exceptions import ConsentRequiredError, FeatureNotInPlanError, SubscriptionRequiredError
from .models import Entitlement
from .service import current_and_next, held_within

ENDED_LONG_AGO = timedelta(days=36_500)
"""For a student's own work: D196 keeps it when a plan ends, so any plan they ever had opens it for reading."""

LAST_SAVE = timedelta(days=1)
"""For what was on the screen when the plan ended: the save on its way must arrive, and a lost connection may return."""

_NOW = timedelta(0)


@dataclass(frozen=True)
class Standing:
    """What decides every answer about one student."""

    consented: bool
    plan: Plan | None


def refusal(standing: Standing, feature: Feature, *, trial_lesson: bool = False) -> PermissionDeniedError | None:
    """Why the feature is locked, or ``None`` when it is open.

    The trial lesson comes with what Basic has, whatever the student holds (D238, D246). Consent is asked for before a
    plan, in the order D246 gives them.
    """
    if trial_lesson and Plan.BASIC.includes(feature.plan):
        return None
    if not standing.consented:
        return ConsentRequiredError(feature)
    if standing.plan is None:
        return SubscriptionRequiredError(feature)

    return None if standing.plan.includes(feature.plan) else FeatureNotInPlanError(feature)


async def standing_of(db: AsyncSession, student_id: uuid.UUID) -> tuple[Standing, Entitlement | None, Entitlement | None]:
    """The student's standing, and the current and next entitlements it was read from. For S04's own use."""
    current, following = await current_and_next(db, student_id)
    plan = Plan(current.plan) if current else None

    return Standing(consented=await has_consent(db, student_id), plan=plan), current, following


async def check_feature(
    db: AsyncSession, student_id: uuid.UUID, key: str, *, trial_lesson: bool = False, after_end: timedelta = _NOW
) -> Standing:
    """Answer the student's standing when they may use the feature now, and raise when not. Writes nothing.

    ``trial_lesson`` says the request is about the trial lesson of a subject. The caller knows; S04 has no lessons.
    ``after_end`` keeps the feature open that long after a plan that had it. Consent has no such time: once it is
    withdrawn only the trial lesson is left (D246).

    Raises:
        ConsentRequiredError, SubscriptionRequiredError, FeatureNotInPlanError: Why not.
    """
    feature = feature_of(key)
    standing, _, _ = await standing_of(db, student_id)
    refused = refusal(standing, feature, trial_lesson=trial_lesson)
    if refused is None:
        return standing
    if after_end and standing.consented and await held_within(db, student_id, feature, after_end):
        return standing

    raise refused


def _never() -> bool:
    return False


def require_feature(key: str, *, trial_lesson: Callable[..., Any] = _never, after_end: timedelta = _NOW) -> Any:
    """A dependency that answers 403 with a code and an Arabic message unless the signed-in student has the feature.

    ``trial_lesson`` is a dependency of the route's own module that answers whether the request is about a trial
    lesson. ``after_end`` is as in ``check_feature``. An unknown key raises when the route is declared.

    Example:
        ```python
        @router.post("/review", dependencies=[require_feature("mathlab.review_steps")])
        async def review(...): ...
        ```
    """
    feature_of(key)

    async def dependency(
        caller: CurrentStudentDep, db: AsyncSessionDep, in_trial: Annotated[bool, Depends(trial_lesson)]
    ) -> None:
        await check_feature(db, caller.student.id, key, trial_lesson=in_trial, after_end=after_end)

    return Depends(dependency)


def require_consent(key: str) -> Any:
    """A dependency for what every student with consent has, whatever their plan or without one (D246).

    ``key`` is the feature the refusal names.
    """
    feature = feature_of(key)

    async def dependency(caller: CurrentStudentDep, db: AsyncSessionDep) -> None:
        if not await has_consent(db, caller.student.id):
            raise ConsentRequiredError(feature)

    return Depends(dependency)
