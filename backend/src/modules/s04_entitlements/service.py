"""What a student holds: activating a plan, revoking it, and reading it back."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s01_identity.student.exceptions import StudentNotFoundError
from ..s01_identity.student.service import student_exists
from .catalogue import FEATURES, Feature, Plan, features_in
from .constants import ENTITLEMENT_ACTIVATED, ENTITLEMENT_REVOKED, EntitlementState, Source
from .exceptions import EntitlementNotFoundError, EntitlementOverError, EntitlementOverlapError, PeriodInThePastError
from .ledger import LEDGER
from .models import Entitlement
from .schemas import (
    EntitlementGrant,
    EntitlementHistory,
    EntitlementRead,
    EntitlementRevocation,
    EntitlementRevoke,
    FeatureRead,
    FixedLimitRead,
    PlanCatalogue,
    PlanRead,
)


def read_feature(feature: Feature) -> FeatureRead:
    return FeatureRead(
        key=feature.key,
        section=feature.section,
        title=feature.title,
        plans=[plan for plan in Plan if plan.includes(feature.plan)],
        fixed_limits=[FixedLimitRead(maximum=limit.maximum, per=limit.per) for limit in feature.fixed_limits],
    )


def read_catalogue() -> PlanCatalogue:
    """The three plans and every feature, in the plan file's order."""
    return PlanCatalogue(
        plans=[
            PlanRead(
                key=plan,
                title=plan.label,
                feature_count=len(features_in(plan)),
                added_count=sum(feature.plan is plan for feature in FEATURES.values()),
            )
            for plan in Plan
        ],
        features=[read_feature(feature) for feature in FEATURES.values()],
    )


def _state(entitlement: Entitlement, now: datetime) -> EntitlementState:
    if entitlement.revoked_at is not None:
        return EntitlementState.REVOKED
    if now < entitlement.starts_at:
        return EntitlementState.SCHEDULED

    return EntitlementState.ACTIVE if now < entitlement.ends_at else EntitlementState.ENDED


def _read(entitlement: Entitlement, now: datetime) -> EntitlementRead:
    return EntitlementRead(
        id=entitlement.id,
        student_id=entitlement.student_id,
        plan=Plan(entitlement.plan),
        source=Source(entitlement.source),
        state=_state(entitlement, now),
        starts_at=entitlement.starts_at,
        ends_at=entitlement.ends_at,
        reason=entitlement.reason,
        granted_by=entitlement.granted_by,
        granted_at=entitlement.granted_at,
        revoked_at=entitlement.revoked_at,
        revoked_by=entitlement.revoked_by,
        revoke_reason=entitlement.revoke_reason,
    )


async def current_and_next(db: AsyncSession, student_id: uuid.UUID) -> tuple[Entitlement | None, Entitlement | None]:
    """The entitlement that covers the student now, and the first one still to start."""
    now = datetime.now(UTC)
    found = await db.scalars(
        select(Entitlement)
        .where(Entitlement.student_id == student_id, Entitlement.revoked_at.is_(None), Entitlement.ends_at > now)
        .order_by(Entitlement.starts_at)
        .limit(2)
        .execution_options(populate_existing=True)
    )
    ahead = list(found)
    current = ahead.pop(0) if ahead and ahead[0].starts_at <= now else None

    return current, ahead[0] if ahead else None


async def held_within(db: AsyncSession, student_id: uuid.UUID, feature: Feature, time: timedelta) -> bool:
    """Whether a plan with this feature covers the student, or stopped doing so no longer ago than ``time``."""
    now = datetime.now(UTC)
    stopped = func.coalesce(Entitlement.revoked_at, Entitlement.ends_at)
    found = await db.scalar(
        select(Entitlement.id)
        .where(
            Entitlement.student_id == student_id,
            Entitlement.plan.in_([plan.value for plan in Plan if plan.includes(feature.plan)]),
            Entitlement.starts_at <= now,
            # One that was revoked before it began never covered anyone.
            stopped > Entitlement.starts_at,
            stopped > now - time,
        )
        .limit(1)
    )

    return found is not None


async def grant(db: AsyncSession, account_id: int, operation_id: uuid.UUID, asked: EntitlementGrant) -> OperationResult:
    """Activate a plan for a period, once per operation id.

    Repeating the operation answers with the first result and opens nothing, also after the entitlement was revoked
    (D207, case 4). Two different grants at once cannot both take the period: they wait for each other.

    Raises:
        StudentNotFoundError: No such student.
        PeriodInThePastError: The period is over.
        EntitlementOverlapError: The student has a plan in part of the period.
    """

    async def work() -> EntitlementRead:
        now = datetime.now(UTC)
        starts_at = asked.starts_at or now
        if asked.ends_at <= now:
            raise PeriodInThePastError(f"ends at {asked.ends_at}")
        if not await student_exists(db, asked.student_id):
            raise StudentNotFoundError(f"no student {asked.student_id}")

        await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(asked.student_id), 0))))
        taken = await db.scalar(
            select(Entitlement.id)
            .where(
                Entitlement.student_id == asked.student_id,
                Entitlement.revoked_at.is_(None),
                Entitlement.starts_at < asked.ends_at,
                Entitlement.ends_at > starts_at,
            )
            .limit(1)
        )
        if taken is not None:
            raise EntitlementOverlapError(taken)

        entitlement = Entitlement(
            student_id=asked.student_id,
            plan=asked.plan.value,
            source=Source.ADMINISTRATIVE.value,
            starts_at=starts_at,
            ends_at=asked.ends_at,
            reason=asked.reason,
            granted_by=account_id,
        )
        db.add(entitlement)
        await db.flush()
        await record_event(db, LEDGER, ENTITLEMENT_ACTIVATED, record_id=entitlement.id, record_version=entitlement.version)

        return _read(entitlement, now)

    return await run_once(
        db,
        LEDGER,
        actor=f"account:{account_id}",
        operation_id=operation_id,
        action="entitlement.grant",
        body=asked,
        status_code=201,
        work=work,
    )


async def revoke(
    db: AsyncSession, account_id: int, entitlement_id: uuid.UUID, operation_id: uuid.UUID, asked: EntitlementRevoke
) -> OperationResult:
    """End an entitlement now, or before it starts. The row stays, with who did it and why.

    Raises:
        EntitlementNotFoundError: No such entitlement.
        EntitlementOverError: It was revoked before, or has ended.
    """

    async def work() -> EntitlementRead:
        entitlement = await db.scalar(
            select(Entitlement)
            .where(Entitlement.id == entitlement_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if entitlement is None:
            raise EntitlementNotFoundError(f"no entitlement {entitlement_id}")

        now = datetime.now(UTC)
        if _state(entitlement, now) in (EntitlementState.REVOKED, EntitlementState.ENDED):
            raise EntitlementOverError(f"entitlement {entitlement_id} is over")

        entitlement.revoked_at = now
        entitlement.revoked_by = account_id
        entitlement.revoke_reason = asked.reason
        entitlement.version += 1
        await db.flush()
        await record_event(db, LEDGER, ENTITLEMENT_REVOKED, record_id=entitlement.id, record_version=entitlement.version)

        return _read(entitlement, now)

    return await run_once(
        db,
        LEDGER,
        actor=f"account:{account_id}",
        operation_id=operation_id,
        action="entitlement.revoke",
        body=EntitlementRevocation(entitlement_id=entitlement_id, reason=asked.reason),
        status_code=200,
        work=work,
    )


async def read_history(db: AsyncSession, student_id: uuid.UUID) -> EntitlementHistory:
    """Everything the student was ever given, the latest period first.

    Raises:
        StudentNotFoundError: No such student.
    """
    if not await student_exists(db, student_id):
        raise StudentNotFoundError(f"no student {student_id}")

    now = datetime.now(UTC)
    found = await db.scalars(
        select(Entitlement)
        .where(Entitlement.student_id == student_id)
        .order_by(Entitlement.starts_at.desc(), Entitlement.granted_at.desc())
        .execution_options(populate_existing=True)
    )

    return EntitlementHistory(student_id=student_id, entitlements=[_read(one, now) for one in found])
