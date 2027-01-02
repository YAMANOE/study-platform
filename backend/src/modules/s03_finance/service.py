"""Activation codes: an owner issues one for a transfer they matched, and its student opens the plan with it (D247)."""

import hashlib
import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.config.settings import settings
from ..common.collisions import refused_constraint
from ..common.events import record_event
from ..common.one_time_codes import as_read, draw_code
from ..common.operations import OperationResult, run_once
from ..s01_identity.consent.service import has_consent
from ..s01_identity.student.directory import names_of_accounts, student_named, usernames_of_students
from ..s04_entitlements.catalogue import Plan
from ..s04_entitlements.constants import Source
from ..s04_entitlements.service import add_months
from ..s16_admin.audit import TargetKind, record_action, staff
from .constants import CODE_ISSUED, CODE_REVOKED, CODE_USED, TAIL_LENGTH, CodeState
from .exceptions import (
    CodeAlreadyUsedError,
    CodeExpiredError,
    CodeNotFoundError,
    CodeOverError,
    CodeWrongError,
    ConsentBeforeCodeError,
    NoSuchAccountError,
    TransferUsedError,
)
from .ledger import LEDGER
from .models import ActivationCode, CodeBatch
from .schemas import CodeIssue, CodePage, CodeRead, CodeRevocation, CodeRevoke, CodeUse, CodeUsed

TRANSFER_KEY = "uq_activation_code_transfer"


def _code_of(account_id: int, operation_id: uuid.UUID) -> str:
    return draw_code(f"activation-code:{account_id}:{operation_id}")


def digest_of(typed: str) -> str:
    return hashlib.sha256(f"activation-code:{as_read(typed)}".encode()).hexdigest()


def _state(code: ActivationCode, now: datetime) -> CodeState:
    if code.revoked_at is not None:
        return CodeState.REVOKED
    if code.used_at is not None:
        return CodeState.USED

    return CodeState.UNUSED if now < code.expires_at else CodeState.EXPIRED


def _in_state(state: CodeState, now: datetime) -> list[ColumnElement[bool]]:
    """What ``_state`` says, for the database."""
    if state is CodeState.REVOKED:
        return [ActivationCode.revoked_at.is_not(None)]
    if state is CodeState.USED:
        return [ActivationCode.used_at.is_not(None)]

    open_still = [ActivationCode.revoked_at.is_(None), ActivationCode.used_at.is_(None)]

    return [*open_still, ActivationCode.expires_at > now if state is CodeState.UNUSED else ActivationCode.expires_at <= now]


async def _read(db: AsyncSession, codes: Sequence[ActivationCode], *, named: bool) -> list[CodeRead]:
    now = datetime.now(UTC)
    usernames = await usernames_of_students(db, {code.student_id for code in codes if code.student_id}) if named else {}
    names = await names_of_accounts(db, {code.issued_by for code in codes})

    return [
        CodeRead(
            id=code.id,
            tail=code.tail,
            student_id=code.student_id,
            username=usernames.get(code.student_id) if code.student_id else None,
            plan=Plan(code.plan),
            months=code.months,
            transfer_ref=code.transfer_ref,
            batch_id=code.batch_id,
            serial=code.serial,
            state=_state(code, now),
            issued_by=code.issued_by,
            issued_by_name=names.get(code.issued_by),
            issued_at=code.issued_at,
            expires_at=code.expires_at,
            used_at=code.used_at,
            revoked_at=code.revoked_at,
            revoke_reason=code.revoke_reason,
        )
        for code in codes
    ]


async def issue(
    db: AsyncSession, account_id: int, operation_id: uuid.UUID, asked: CodeIssue, *, named: bool
) -> OperationResult:
    """Issue the one code of a transfer. The answer is the only place the whole code is ever shown.

    Raises:
        NoSuchAccountError: No open student account has this username.
        TransferUsedError: The transfer has a code that was not revoked.
    """
    drawn = _code_of(account_id, operation_id)

    async def work() -> CodeRead:
        student_id = await student_named(db, asked.username)
        if student_id is None:
            raise NoSuchAccountError(f"no student {asked.username}")

        now = datetime.now(UTC)
        code = ActivationCode(
            id=uuid.uuid4(),
            code_digest=digest_of(drawn),
            tail=drawn[-TAIL_LENGTH:],
            student_id=student_id,
            plan=asked.plan.value,
            months=asked.months,
            transfer_ref=asked.transfer_ref,
            issued_by=account_id,
            issued_at=now,
            expires_at=now + timedelta(days=settings.ACTIVATION_CODE_DAYS),
        )
        try:
            async with db.begin_nested():
                db.add(code)
        except IntegrityError as collision:
            if refused_constraint(collision) != TRANSFER_KEY:
                raise
            holder = await db.scalar(
                select(ActivationCode.id).where(
                    ActivationCode.transfer_ref == asked.transfer_ref, ActivationCode.revoked_at.is_(None)
                )
            )
            raise TransferUsedError(holder) from collision
        await record_event(db, LEDGER, CODE_ISSUED, record_id=code.id, record_version=code.version)
        await record_action(
            db,
            staff(account_id),
            "activation_code.issue",
            on=(TargetKind.STUDENT, student_id),
            detail=asked.plan.value,
            reason=asked.transfer_ref,
        )

        return (await _read(db, [code], named=named))[0]

    done = await run_once(
        db,
        LEDGER,
        actor=f"account:{account_id}",
        operation_id=operation_id,
        action="activation_code.issue",
        body=asked,
        status_code=201,
        work=work,
    )

    # Added here, so the stored answer does not hold it.
    return replace(done, body={**done.body, "code": drawn})


async def revoke(
    db: AsyncSession, account_id: int, code_id: uuid.UUID, operation_id: uuid.UUID, asked: CodeRevoke, *, named: bool
) -> OperationResult:
    """Stop a code nobody used. Its transfer may then have another.

    Raises:
        CodeNotFoundError: No such code.
        CodeOverError: It was used or revoked before.
    """

    async def work() -> CodeRead:
        code = await db.scalar(
            select(ActivationCode)
            .where(ActivationCode.id == code_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if code is None:
            raise CodeNotFoundError(f"no activation code {code_id}")
        if code.used_at is not None or code.revoked_at is not None:
            raise CodeOverError(f"activation code {code_id} is over")

        code.revoked_at = datetime.now(UTC)
        code.revoked_by = account_id
        code.revoke_reason = asked.reason
        code.version += 1
        await db.flush()
        await record_event(db, LEDGER, CODE_REVOKED, record_id=code.id, record_version=code.version)
        await record_action(
            db,
            staff(account_id),
            "activation_code.revoke",
            on=(TargetKind.STUDENT, code.student_id) if code.student_id else (TargetKind.CODE_BATCH, str(code.batch_id)),
            detail=f"{code.plan} {code.serial}" if code.serial else code.plan,
            reason=asked.reason,
        )

        return (await _read(db, [code], named=named))[0]

    return await run_once(
        db,
        LEDGER,
        actor=f"account:{account_id}",
        operation_id=operation_id,
        action="activation_code.revoke",
        body=CodeRevocation(code_id=code_id, reason=asked.reason),
        status_code=200,
        work=work,
    )


async def _is_for(db: AsyncSession, code: ActivationCode, student_id: uuid.UUID) -> bool:
    """A code of a batch is anyone's until used, once its batch is activated."""
    if code.batch_id is None or code.student_id is not None:
        return code.student_id == student_id

    return await db.scalar(select(CodeBatch.activated_at).where(CodeBatch.id == code.batch_id)) is not None


async def use(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: CodeUse) -> OperationResult:
    """Open the plan a code stands for, once, in the transaction that marks the code used.

    Consent comes before payment (D246). Without it the month would run while only the trial lesson is open, so the code
    is left unused.

    Raises:
        ConsentBeforeCodeError: Nobody consented for this student yet.
        CodeWrongError: No such code, a revoked one, another account's, or one of a batch not activated.
        CodeAlreadyUsedError: This student used it before.
        CodeExpiredError: It waited too long.
    """

    async def work() -> CodeUsed:
        if not await has_consent(db, student_id):
            raise ConsentBeforeCodeError(f"no consent for student {student_id}")

        code = await db.scalar(
            select(ActivationCode)
            .where(ActivationCode.code_digest == digest_of(asked.code))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        now = datetime.now(UTC)
        state = _state(code, now) if code is not None and await _is_for(db, code, student_id) else None
        if code is None or state is None or state is CodeState.REVOKED:
            raise CodeWrongError("no such code for this account")
        if state is CodeState.USED:
            raise CodeAlreadyUsedError(f"activation code {code.id} was used")
        if state is CodeState.EXPIRED:
            raise CodeExpiredError(f"activation code {code.id} is too old")

        opened = await add_months(
            db,
            student_id,
            Plan(code.plan),
            code.months,
            source=Source.ACTIVATION_CODE,
            reason=f"activation code {code.tail}",
            granted_by=code.issued_by,
        )
        code.student_id, code.used_at, code.entitlement_id = student_id, now, opened.id
        code.version += 1
        await db.flush()
        await record_event(db, LEDGER, CODE_USED, record_id=code.id, record_version=code.version)

        return CodeUsed(plan=opened.plan, starts_at=opened.starts_at, ends_at=opened.ends_at)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="activation_code.use",
        body=asked,
        status_code=201,
        work=work,
    )


async def list_codes(
    db: AsyncSession,
    *,
    limit: int,
    named: bool,
    before: uuid.UUID | None = None,
    search: str | None = None,
    state: CodeState | None = None,
    batch_id: uuid.UUID | None = None,
) -> CodePage:
    """A page of codes, the newest first. ``search`` is a whole transfer reference or, with ``named``, a whole username."""
    wanted: list[ColumnElement[bool]] = _in_state(state, datetime.now(UTC)) if state else []
    if search and (sought := search.strip()):
        student_id = await student_named(db, sought.lower()) if named else None
        wanted.append(ActivationCode.student_id == student_id if student_id else ActivationCode.transfer_ref == sought.upper())
    if batch_id is not None:
        wanted.append(ActivationCode.batch_id == batch_id)
    if before is not None:
        last = select(ActivationCode.issued_at, ActivationCode.id).where(ActivationCode.id == before)
        wanted.append(tuple_(ActivationCode.issued_at, ActivationCode.id) < last.scalar_subquery())

    found = list(
        await db.scalars(
            select(ActivationCode)
            .where(*wanted)
            .order_by(ActivationCode.issued_at.desc(), ActivationCode.id.desc())
            .limit(limit + 1)
            .execution_options(populate_existing=True)
        )
    )

    return CodePage(
        codes=await _read(db, found[:limit], named=named), next_before=found[limit - 1].id if len(found) > limit else None
    )
