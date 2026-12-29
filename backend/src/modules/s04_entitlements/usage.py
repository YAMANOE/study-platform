"""Counting use of a feature that has a quota: hold units, act, then confirm or release them (D200, ReserveUsage).

Each of the three commits, so call it with no work of your own open on ``db``. Each can be repeated safely.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationIdConflictError
from . import catalogue
from .access import refusal, standing_of
from .catalogue import Feature, Plan, feature_of
from .constants import NEAR_LIMIT_PERCENT, USAGE_CONFIRMED, USAGE_RELEASED, USAGE_RESERVED, UsageState
from .exceptions import QuotaExhaustedError, SubscriptionRequiredError, UsageSettledError
from .ledger import LEDGER
from .models import UsageReservation
from .schemas import Allowance


@dataclass(frozen=True)
class Reservation:
    """Units held for one action. ``state`` is ``confirmed`` when this very action was paid for before."""

    id: uuid.UUID
    state: UsageState


def allowance_of(plan: Plan | None, feature: Feature, used: int) -> Allowance | None:
    """What is left of a counted feature, or ``None`` for one that is not counted."""
    if plan is None or feature.unit is None:
        return None

    limit = catalogue.PERIOD_QUOTAS.get((plan, feature.key))

    return Allowance(
        unit=feature.unit,
        limit=limit,
        used=used,
        remaining=None if limit is None else max(limit - used, 0),
        near_limit=limit is not None and used * 100 >= limit * NEAR_LIMIT_PERCENT,
    )


async def used_in(db: AsyncSession, entitlement_id: uuid.UUID) -> Mapping[str, int]:
    """Units held or confirmed in one period, by feature."""
    found = await db.execute(
        select(UsageReservation.feature_key, func.sum(UsageReservation.amount))
        .where(UsageReservation.entitlement_id == entitlement_id, UsageReservation.state != UsageState.RELEASED.value)
        .group_by(UsageReservation.feature_key)
    )

    return {key: int(total) for key, total in found.tuples()}


async def _reserved(db: AsyncSession, student_id: uuid.UUID, key: str, operation_id: uuid.UUID) -> UsageReservation | None:
    found: UsageReservation | None = await db.scalar(
        select(UsageReservation)
        .where(
            UsageReservation.student_id == student_id,
            UsageReservation.feature_key == key,
            UsageReservation.operation_id == operation_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    return found


async def _hold(
    db: AsyncSession, student_id: uuid.UUID, feature: Feature, operation_id: uuid.UUID, amount: int
) -> UsageReservation:
    standing, current, _ = await standing_of(db, student_id)
    refused = refusal(standing, feature)
    if refused is not None:
        raise refused
    assert current is not None and standing.plan is not None  # what refusal() just established

    # The entitlement's row is the queue: two actions at once cannot both take the last unit, or one just revoked.
    await db.refresh(current, with_for_update=True)
    if current.revoked_at is not None:
        raise SubscriptionRequiredError(feature)

    earlier = await _reserved(db, student_id, feature.key, operation_id)
    if earlier is not None:
        if earlier.amount != amount:
            raise OperationIdConflictError("operation id reused with another amount")
        if earlier.state != UsageState.RELEASED:
            return earlier

    limit = catalogue.PERIOD_QUOTAS.get((standing.plan, feature.key))
    if limit is not None:
        remaining = max(limit - (await used_in(db, current.id)).get(feature.key, 0), 0)
        if amount > remaining:
            raise QuotaExhaustedError(feature, limit, remaining)

    if earlier is None:
        held = UsageReservation(
            student_id=student_id,
            entitlement_id=current.id,
            feature_key=feature.key,
            operation_id=operation_id,
            amount=amount,
        )
        db.add(held)
    else:
        # The action failed before and is tried again under its own id, as ``run_once`` allows.
        held = earlier
        held.entitlement_id = current.id
        held.state = UsageState.RESERVED.value
        held.reserved_at = datetime.now(UTC)
        held.settled_at = None
        held.version += 1
    await db.flush()
    await record_event(db, LEDGER, USAGE_RESERVED, record_id=held.id, record_version=held.version)

    return held


async def reserve_usage(
    db: AsyncSession, student_id: uuid.UUID, key: str, *, operation_id: uuid.UUID, amount: int = 1
) -> Reservation:
    """Hold ``amount`` units before an action that costs money. Checks the right to the feature too.

    ``operation_id`` is the action's. A second call with it gets the same reservation and takes nothing more.

    Raises:
        ConsentRequiredError, SubscriptionRequiredError, FeatureNotInPlanError: The feature is locked.
        QuotaExhaustedError: Fewer than ``amount`` are left. Only this feature stops.
        OperationIdConflictError: The id was used for another amount.
        ValueError: The feature is not counted, or ``amount`` is not positive.
    """
    feature = feature_of(key)
    if feature.unit is None or amount < 1:
        raise ValueError(f"cannot reserve {amount} of {key}")

    try:
        held = await _hold(db, student_id, feature, operation_id, amount)
        answer = Reservation(held.id, UsageState(held.state))
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    return answer


async def _settle(db: AsyncSession, reservation_id: uuid.UUID, state: UsageState, event: str) -> None:
    try:
        held = await db.get_one(UsageReservation, reservation_id, with_for_update=True, populate_existing=True)
        if held.state == UsageState.RESERVED:
            held.state = state.value
            held.settled_at = datetime.now(UTC)
            held.version += 1
            await db.flush()
            await record_event(db, LEDGER, event, record_id=held.id, record_version=held.version)
        elif held.state != state:
            raise UsageSettledError(f"reservation {reservation_id} is {held.state}")
        await db.commit()
    except BaseException:
        await db.rollback()
        raise


async def confirm_usage(db: AsyncSession, reservation_id: uuid.UUID) -> None:
    """Take the units for good, once the student has the result (D207). Works after the period ended too.

    Raises:
        UsageSettledError: They were released.
    """
    await _settle(db, reservation_id, UsageState.CONFIRMED, USAGE_CONFIRMED)


async def release_usage(db: AsyncSession, reservation_id: uuid.UUID) -> None:
    """Give the units back: the action failed, and a failure costs the student nothing.

    Raises:
        UsageSettledError: They were confirmed.
    """
    await _settle(db, reservation_id, UsageState.RELEASED, USAGE_RELEASED)
