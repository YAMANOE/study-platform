"""Recovering a student's account without any message being sent.

Three ways exist (D158). The student's own code, here. A link to a verified personal address, which is the base's
password reset. And a person who checks whose account it is, on the evidence D165 lists, here too. A code sent to the
family's phone is none of them.
"""

import hmac
import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime

from crudauth import get_password_hash_async
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ....infrastructure.auth.browser import end_sessions, open_sessions
from ....infrastructure.auth.password_policy import validate_first_password
from ...common.events import record_event
from ...common.operations import ANONYMOUS, OperationResult, run_once
from ...s16_admin.audit import TargetKind, record_action, staff
from ..consent.tokens import id_from, link_for
from ..ledger import LEDGER
from ..student.models import Student
from ..student.service import check_password, lock_student
from ..user.models import User
from .codes import code_for, digest_of
from .constants import (
    ACCOUNT_RECOVERED,
    APPROVAL_LIFETIME,
    CODE_ISSUED,
    RECOVERY_ASKED,
    RECOVERY_DECIDED,
    Basis,
    Decision,
    Evidence,
    RequestState,
    missing_evidence,
)
from .exceptions import (
    AnotherRequestApprovedError,
    EvidenceMissingError,
    OwnerOnlyError,
    RecoveryRefusedError,
    RequestDecidedError,
    RequestNotApprovedError,
    RequestNotFoundError,
)
from .models import RecoveryCode, RecoveryDecision, RecoveryRequest
from .schemas import (
    CodeReplace,
    CodeStatus,
    CodeUse,
    DecisionRead,
    RequestAsk,
    RequestComplete,
    RequestDecide,
    RequestDecision,
    RequestList,
    RequestRead,
    RequestStatus,
    RequestToken,
)

FOLLOW = "recover/request"
"""What a request's token is good for, and the path of the page that reads it."""

NOBODY = uuid.UUID(int=0)


class _Issued(BaseModel):
    """What the operation remembers. The code is worked out again, and never stored."""

    student_id: uuid.UUID
    issued_at: datetime


class _Recovered(BaseModel):
    student_id: uuid.UUID
    username: str


class _Asked(BaseModel):
    reference: str


def _reference(request_id: uuid.UUID) -> str:
    """What a person can read out. It opens nothing: the link does."""
    return request_id.hex[:8].upper()


# --- the student's own code -------------------------------------------------------------------------------------------


async def read_code_status(db: AsyncSession, student_id: uuid.UUID) -> CodeStatus:
    return CodeStatus(issued_at=await db.scalar(select(RecoveryCode.issued_at).where(RecoveryCode.student_id == student_id)))


async def _issue(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID) -> datetime:
    """Put a new code in the old one's place. The student is locked."""
    now = datetime.now(UTC)
    digest = digest_of(student_id, code_for(student_id, operation_id))
    code = await db.get(RecoveryCode, student_id, populate_existing=True)
    if code is None:
        code = RecoveryCode(student_id=student_id, code_digest=digest, issued_at=now)
        db.add(code)
    else:
        code.code_digest, code.issued_at = digest, now
        code.version += 1
    await db.flush()
    await record_event(db, LEDGER, CODE_ISSUED, record_id=student_id, record_version=code.version)

    return now


async def replace_code(
    db: AsyncSession, student_id: uuid.UUID, account_id: int, operation_id: uuid.UUID, asked: CodeReplace
) -> OperationResult:
    """Issue the first code or the next one, once the password is verified. An open session is not enough (D159).

    Raises:
        PasswordIncorrectError: The password is not the student's.
    """
    await check_password(db, account_id, asked.password)

    async def work() -> _Issued:
        await lock_student(db, student_id)

        return _Issued(student_id=student_id, issued_at=await _issue(db, student_id, operation_id))

    done = await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="recovery.code.issue",
        body=asked,
        status_code=201,
        work=work,
    )

    return replace(done, body={"recovery_code": code_for(student_id, operation_id), "issued_at": done.body["issued_at"]})


async def _set_password(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, password: str) -> _Recovered:
    """The end of every recovery: a new password, a new code, and every session of this account over.

    Nobody is signed in by it. The plan, the work and the devices stay as they are. The student is locked.
    """
    account = await db.scalar(
        select(User).join(Student, Student.account_id == User.id).where(Student.id == student_id, User.is_deleted.is_(False))
    )
    if account is None:
        raise RecoveryRefusedError(f"the account of student {student_id} is closed")
    await validate_first_password(password, username=account.username)

    # A session or a sign-in from before this version is refused, also one the storage did not let go of.
    await db.execute(
        update(User)
        .where(User.id == account.id)
        .values(
            hashed_password=await get_password_hash_async(password),
            token_version=User.token_version + 1,
            updated_at=datetime.now(UTC),
        )
        .execution_options(synchronize_session=False)
    )
    await _issue(db, student_id, operation_id)
    await record_event(db, LEDGER, ACCOUNT_RECOVERED, record_id=student_id, record_version=1)
    await end_sessions(account.id, [session.handle for session in await open_sessions(account.id)])

    return _Recovered(student_id=student_id, username=account.username)


def _with_the_new_code(done: OperationResult, operation_id: uuid.UUID) -> OperationResult:
    code = code_for(uuid.UUID(done.body["student_id"]), operation_id)

    return replace(done, body={"username": done.body["username"], "recovery_code": code})


async def recover_with_code(db: AsyncSession, operation_id: uuid.UUID, asked: CodeUse) -> OperationResult:
    """Set a new password with the student's own code, and use the code up (D158).

    Raises:
        RecoveryRefusedError: The two do not belong together. The answer does not say which is wrong.
        PasswordPolicyException: The new password breaks a rule.
    """
    await validate_first_password(asked.new_password, username=asked.username)

    async def work() -> _Recovered:
        student_id = await db.scalar(
            select(Student.id).join(User, User.id == Student.account_id).where(User.username == asked.username)
        )
        # The same steps for a name nobody has, so the time taken does not tell the two apart.
        known = student_id or NOBODY
        await lock_student(db, known)
        stored = await db.scalar(select(RecoveryCode.code_digest).where(RecoveryCode.student_id == known))
        right = hmac.compare_digest(stored or "", digest_of(known, asked.recovery_code))
        if student_id is None or not right:
            raise RecoveryRefusedError("no such username and code")

        return await _set_password(db, student_id, operation_id, asked.new_password)

    done = await run_once(
        db,
        LEDGER,
        actor=ANONYMOUS,
        operation_id=operation_id,
        action="recovery.code.use",
        body=asked,
        status_code=200,
        work=work,
    )

    return _with_the_new_code(done, operation_id)


# --- a request that a person decides ----------------------------------------------------------------------------------


async def ask(db: AsyncSession, operation_id: uuid.UUID, asked: RequestAsk) -> OperationResult:
    """Keep a request for a person to look at. It changes nothing on any account, and says nothing about one."""
    request_id = uuid.uuid5(operation_id, FOLLOW)

    async def work() -> _Asked:
        db.add(RecoveryRequest(request_id, asked.username, asked.statement, RequestState.OPEN.value))
        await db.flush()
        await record_event(db, LEDGER, RECOVERY_ASKED, record_id=request_id, record_version=1)

        return _Asked(reference=_reference(request_id))

    done = await run_once(
        db,
        LEDGER,
        actor=ANONYMOUS,
        operation_id=operation_id,
        action="recovery.request",
        body=asked,
        status_code=201,
        work=work,
    )

    return replace(done, body={**done.body, "link": link_for(FOLLOW, request_id)})


async def _request(db: AsyncSession, request_id: uuid.UUID | None, *, lock: bool = False) -> RecoveryRequest:
    """
    Raises:
        RequestNotFoundError: There is none, or the token was never ours.
    """
    found = (
        await db.get(RecoveryRequest, request_id, with_for_update=lock or None, populate_existing=True) if request_id else None
    )
    if found is None:
        raise RequestNotFoundError("no such request")

    return found


def _usable(request: RecoveryRequest) -> bool:
    return (
        request.state == RequestState.APPROVED
        and request.approved_until is not None
        and request.approved_until > datetime.now(UTC)
    )


async def follow(db: AsyncSession, asked: RequestToken) -> RequestStatus:
    """What the person who asked may know: where it stands, and never why or whose account."""
    request = await _request(db, id_from(FOLLOW, asked.token))

    return RequestStatus(
        reference=_reference(request.id),
        state=RequestState(request.state),
        asked_at=request.asked_at,
        approved_until=request.approved_until,
        usable=_usable(request),
    )


async def complete(db: AsyncSession, operation_id: uuid.UUID, asked: RequestComplete) -> OperationResult:
    """Set a new password with an approved request, once.

    Raises:
        RequestNotFoundError: The token is not ours.
        RequestNotApprovedError: It is not approved, was used, or was approved too long ago.
        PasswordPolicyException: The new password breaks a rule.
    """
    request_id = id_from(FOLLOW, asked.token)

    async def work() -> _Recovered:
        request = await _request(db, request_id, lock=True)
        if not _usable(request) or request.student_id is None:
            raise RequestNotApprovedError(f"request {request.id} is {request.state}")

        await lock_student(db, request.student_id)
        recovered = await _set_password(db, request.student_id, operation_id, asked.new_password)
        request.state, request.completed_at = RequestState.COMPLETED.value, datetime.now(UTC)
        request.version += 1
        await db.flush()

        return recovered

    done = await run_once(
        db,
        LEDGER,
        actor=ANONYMOUS,
        operation_id=operation_id,
        action="recovery.request.complete",
        body=asked,
        status_code=200,
        work=work,
    )

    return _with_the_new_code(done, operation_id)


async def _read(db: AsyncSession, requests: Sequence[RecoveryRequest], *, named: bool) -> list[RequestRead]:
    taken = await db.scalars(
        select(RecoveryDecision)
        .where(RecoveryDecision.request_id.in_([request.id for request in requests]))
        .order_by(RecoveryDecision.decided_at)
    )
    decisions = list(taken)

    return [
        RequestRead(
            id=request.id,
            reference=_reference(request.id),
            username=request.username if named else None,
            statement=request.statement if named else None,
            state=RequestState(request.state),
            asked_at=request.asked_at,
            student_id=request.student_id,
            approved_until=request.approved_until,
            completed_at=request.completed_at,
            decisions=[
                DecisionRead(
                    decision=Decision(one.decision),
                    basis=Basis(one.basis) if one.basis else None,
                    evidence=[Evidence(seen) for seen in one.evidence],
                    reason=one.reason if named else None,
                    decided_by=one.decided_by,
                    decided_at=one.decided_at,
                )
                for one in decisions
                if one.request_id == request.id
            ],
        )
        for request in requests
    ]


async def list_requests(db: AsyncSession, state: RequestState, limit: int, offset: int, *, named: bool) -> RequestList:
    """The one that has waited longest comes first."""
    found = await db.scalars(
        select(RecoveryRequest)
        .where(RecoveryRequest.state == state.value)
        .order_by(RecoveryRequest.asked_at, RecoveryRequest.id)
        .limit(limit)
        .offset(offset)
        .execution_options(populate_existing=True)
    )

    return RequestList(requests=await _read(db, found.all(), named=named))


async def decide(
    db: AsyncSession,
    staff_id: int,
    is_owner: bool,
    request_id: uuid.UUID,
    operation_id: uuid.UUID,
    asked: RequestDecide,
) -> OperationResult:
    """Record a person's decision. Approving changes nothing on the account yet: the person who asked sets the password.

    Raises:
        RequestNotFoundError: No such request, or to approve, no such student account.
        RequestDecidedError: It was approved, refused or completed before.
        OwnerOnlyError: The caller is no owner, and approves (D282) or decides a request that was referred (D165).
        EvidenceMissingError: What was seen is not enough for this kind of account.
        AnotherRequestApprovedError: Another request holds an approval for the account.
    """

    async def work() -> RequestRead:
        request = await _request(db, request_id, lock=True)
        referred = request.state == RequestState.REFERRED
        if referred and not is_owner:
            raise OwnerOnlyError(f"request {request_id} waits for an owner")
        if not (referred or request.state == RequestState.OPEN) or (referred and asked.decision is Decision.REFER):
            raise RequestDecidedError(f"request {request_id} is {request.state}")
        if asked.decision is Decision.APPROVE and not is_owner:
            raise OwnerOnlyError(f"request {request_id} is approved by an owner alone")

        if asked.decision is Decision.APPROVE:
            request.student_id = await _approved_account(db, asked)
            request.approved_until = datetime.now(UTC) + APPROVAL_LIFETIME
        request.state = {
            Decision.APPROVE: RequestState.APPROVED,
            Decision.REFUSE: RequestState.REFUSED,
            Decision.REFER: RequestState.REFERRED,
        }[asked.decision].value
        request.version += 1
        db.add(
            RecoveryDecision(
                request_id=request_id,
                decision=asked.decision.value,
                basis=asked.basis.value if asked.basis else None,
                evidence=sorted({one.value for one in asked.evidence}),
                reason=asked.reason,
                decided_by=staff_id,
            )
        )
        await db.flush()
        await record_event(db, LEDGER, RECOVERY_DECIDED, record_id=request_id, record_version=request.version)
        await record_action(
            db,
            staff(staff_id),
            "recovery.decide",
            on=(TargetKind.RECOVERY_REQUEST, request_id),
            detail=asked.decision.value,
            reason=asked.reason,
        )

        return (await _read(db, [request], named=is_owner))[0]

    return await run_once(
        db,
        LEDGER,
        actor=f"staff:{staff_id}",
        operation_id=operation_id,
        action="recovery.request.decide",
        body=RequestDecision(**asked.model_dump(), request_id=request_id),
        status_code=200,
        work=work,
    )


async def _approved_account(db: AsyncSession, asked: RequestDecide) -> uuid.UUID:
    assert asked.basis is not None
    missing = missing_evidence(asked.basis, frozenset(asked.evidence))
    if missing:
        raise EvidenceMissingError(missing)

    student_id: uuid.UUID | None = await db.scalar(
        select(Student.id)
        .join(User, User.id == Student.account_id)
        .where(User.username == asked.username, User.is_deleted.is_(False))
    )
    if student_id is None:
        raise RequestNotFoundError("no such student account")

    await lock_student(db, student_id)
    other = await db.scalar(
        select(RecoveryRequest.id).where(
            RecoveryRequest.student_id == student_id,
            RecoveryRequest.state == RequestState.APPROVED.value,
            RecoveryRequest.approved_until > datetime.now(UTC),
        )
    )
    if other is not None:
        raise AnotherRequestApprovedError(f"request {other} is approved for student {student_id}")

    return student_id
