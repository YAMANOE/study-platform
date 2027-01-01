"""Batches of activation codes, for paper: up to 200 at once, under a label, seen whole once.

Whoever holds such a code may use it, so the codes are drawn at random and never worked out again, they open nothing
before the batch is activated, and a batch stops in one step.
"""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.config.settings import settings
from ..common.events import record_event
from ..common.one_time_codes import random_code
from ..common.operations import OperationResult, run_once
from ..s01_identity.student.directory import names_of_accounts
from ..s04_entitlements.catalogue import Plan
from ..s16_admin.audit import TargetKind, record_action, staff
from .constants import BATCH_ACTIVATED, BATCH_ISSUED, BATCH_STOPPED, TAIL_LENGTH
from .exceptions import BatchNotFoundError, BatchOverError, TooManyCodesError
from .ledger import LEDGER
from .models import ActivationCode, CodeBatch
from .permissions import ActivationCodePermission
from .schemas import BatchChange, BatchMake, BatchPage, BatchRead, CodeRevoke
from .service import digest_of

ONE_BATCH_AT_A_TIME = 3_2027
"""The advisory lock that makes two batches at once count each other."""


async def _read(db: AsyncSession, batches: Sequence[CodeBatch]) -> list[BatchRead]:
    counted = await db.execute(
        select(ActivationCode.batch_id, func.count(ActivationCode.used_at), func.count(ActivationCode.revoked_at))
        .where(ActivationCode.batch_id.in_([batch.id for batch in batches]))
        .group_by(ActivationCode.batch_id)
    )
    ended = {batch_id: (used, revoked) for batch_id, used, revoked in counted}
    names = await names_of_accounts(db, {batch.issued_by for batch in batches})

    return [
        BatchRead(
            id=batch.id,
            label=batch.label,
            reason=batch.reason,
            plan=Plan(batch.plan),
            months=batch.months,
            size=batch.size,
            used=ended[batch.id][0],
            revoked=ended[batch.id][1],
            issued_by=batch.issued_by,
            issued_by_name=names.get(batch.issued_by),
            issued_at=batch.issued_at,
            expires_at=batch.expires_at,
            activated_at=batch.activated_at,
            stopped_at=batch.stopped_at,
            stop_reason=batch.stop_reason,
        )
        for batch in batches
    ]


async def _keep(db: AsyncSession, batch: CodeBatch, account_id: int, event: str, detail: str, reason: str | None) -> BatchRead:
    """Write the event and the record of what was done, and read the batch back."""
    await db.flush()
    await record_event(db, LEDGER, event, record_id=batch.id, record_version=batch.version)
    await record_action(
        db,
        staff(account_id),
        ActivationCodePermission.BATCH,
        on=(TargetKind.CODE_BATCH, batch.id),
        detail=detail,
        reason=reason,
    )

    return (await _read(db, [batch]))[0]


async def make(db: AsyncSession, account_id: int, operation_id: uuid.UUID, asked: BatchMake) -> OperationResult:
    """Make all the codes of a batch, or none. The first answer is the only place they are ever whole.

    Raises:
        TooManyCodesError: The batches of the last 24 hours hold too many already.
    """
    drawn = [random_code() for _ in range(asked.size)]

    async def work() -> BatchRead:
        await db.execute(select(func.pg_advisory_xact_lock(ONE_BATCH_AT_A_TIME)))
        now = datetime.now(UTC)
        made = await db.scalar(select(func.sum(CodeBatch.size)).where(CodeBatch.issued_at > now - timedelta(days=1))) or 0
        if made + asked.size > settings.CODE_BATCH_MAX_A_DAY:
            raise TooManyCodesError(max(0, settings.CODE_BATCH_MAX_A_DAY - made))

        batch = CodeBatch(
            id=uuid.uuid4(),
            label=asked.label,
            reason=asked.reason,
            plan=asked.plan.value,
            months=asked.months,
            size=asked.size,
            issued_by=account_id,
            issued_at=now,
            expires_at=now + timedelta(days=asked.valid_days),
        )
        db.add(batch)
        await db.flush()
        db.add_all(
            ActivationCode(
                id=uuid.uuid4(),
                code_digest=digest_of(code),
                tail=code[-TAIL_LENGTH:],
                student_id=None,
                plan=batch.plan,
                months=batch.months,
                transfer_ref=None,
                issued_by=account_id,
                issued_at=now,
                expires_at=batch.expires_at,
                batch_id=batch.id,
                serial=serial,
            )
            for serial, code in enumerate(drawn, start=1)
        )

        return await _keep(db, batch, account_id, BATCH_ISSUED, f"made {asked.size} {asked.plan}", asked.reason)

    done = await run_once(
        db,
        LEDGER,
        actor=f"account:{account_id}",
        operation_id=operation_id,
        action="code_batch.make",
        body=asked,
        status_code=201,
        work=work,
    )
    # Added here, so the stored answer does not hold them. Nothing can say them again.
    codes = None if done.replayed else [{"serial": serial, "code": code} for serial, code in enumerate(drawn, start=1)]

    return replace(done, body={**done.body, "codes": codes})


async def _open_batch(db: AsyncSession, batch_id: uuid.UUID) -> CodeBatch:
    """The batch, held until the transaction ends."""
    batch: CodeBatch | None = await db.scalar(
        select(CodeBatch).where(CodeBatch.id == batch_id).with_for_update().execution_options(populate_existing=True)
    )
    if batch is None:
        raise BatchNotFoundError(f"no batch {batch_id}")
    if batch.stopped_at is not None:
        raise BatchOverError(f"batch {batch_id} was stopped")

    return batch


async def activate(db: AsyncSession, account_id: int, batch_id: uuid.UUID, operation_id: uuid.UUID) -> OperationResult:
    """Say the paper arrived: from now on its codes open plans.

    Raises:
        BatchNotFoundError: No such batch.
        BatchOverError: It was activated or stopped before.
    """

    async def work() -> BatchRead:
        batch = await _open_batch(db, batch_id)
        if batch.activated_at is not None:
            raise BatchOverError(f"batch {batch_id} was activated")

        batch.activated_at, batch.activated_by = datetime.now(UTC), account_id
        batch.version += 1

        return await _keep(db, batch, account_id, BATCH_ACTIVATED, "activated", None)

    return await run_once(
        db,
        LEDGER,
        actor=f"account:{account_id}",
        operation_id=operation_id,
        action="code_batch.activate",
        body=BatchChange(batch_id=batch_id),
        status_code=200,
        work=work,
    )


async def stop(
    db: AsyncSession, account_id: int, batch_id: uuid.UUID, operation_id: uuid.UUID, asked: CodeRevoke
) -> OperationResult:
    """Revoke every code of the batch nobody used. The plans already opened stay.

    Raises:
        BatchNotFoundError: No such batch.
        BatchOverError: It was stopped before.
    """

    async def work() -> BatchRead:
        batch = await _open_batch(db, batch_id)
        now = datetime.now(UTC)
        batch.stopped_at, batch.stopped_by, batch.stop_reason = now, account_id, asked.reason
        batch.version += 1
        await db.execute(
            update(ActivationCode)
            .where(ActivationCode.batch_id == batch_id, ActivationCode.used_at.is_(None), ActivationCode.revoked_at.is_(None))
            .values(revoked_at=now, revoked_by=account_id, revoke_reason=asked.reason, version=ActivationCode.version + 1)
            .execution_options(synchronize_session=False)
        )

        return await _keep(db, batch, account_id, BATCH_STOPPED, "stopped", asked.reason)

    return await run_once(
        db,
        LEDGER,
        actor=f"account:{account_id}",
        operation_id=operation_id,
        action="code_batch.stop",
        body=BatchChange(batch_id=batch_id, reason=asked.reason),
        status_code=200,
        work=work,
    )


async def list_batches(db: AsyncSession, *, limit: int, before: uuid.UUID | None) -> BatchPage:
    """A page of batches, the newest first. Three queries, however long it is."""
    page = select(CodeBatch).order_by(CodeBatch.issued_at.desc(), CodeBatch.id.desc()).limit(limit + 1)
    if before is not None:
        last = select(CodeBatch.issued_at, CodeBatch.id).where(CodeBatch.id == before)
        page = page.where(tuple_(CodeBatch.issued_at, CodeBatch.id) < last.scalar_subquery())
    found = list(await db.scalars(page.execution_options(populate_existing=True)))

    return BatchPage(batches=await _read(db, found[:limit]), next_before=found[limit - 1].id if len(found) > limit else None)
