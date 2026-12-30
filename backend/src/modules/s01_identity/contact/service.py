"""A signed-in student confirms the number or the email that sign-up left unconfirmed."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ....infrastructure.config.settings import settings
from ...common.collisions import refused_constraint
from ...common.events import record_event
from ...common.operations import OperationResult, run_once
from ..ledger import LEDGER
from ..student.models import Student
from ..user.models import User
from ..user.service import ADDRESS_INDEXES
from . import codes
from .constants import CONTACT_CONFIRMED, Channel
from .exceptions import ContactConfirmedError, EmailInUseError, PhoneLimitReachedError
from .schemas import CodeAsk, CodeConfirm, CodeSent, ContactState
from .senders import CodeMessage, deliver


async def refuse_a_full_phone(db: AsyncSession, phone: str) -> None:
    """Hold the number until the transaction ends, and count the open accounts that confirmed it.

    Only for someone who has just proved that the number reaches them: to anyone else the answer would tell whether
    the number is known here. An account that only claims the number is not counted, or a stranger could fill it up.

    Raises:
        PhoneLimitReachedError: It has ``SIGNUP_ACCOUNTS_PER_PHONE`` already.
    """
    await codes.lock_destination(db, Channel.WHATSAPP, phone)
    held = await db.scalar(
        select(func.count())
        .select_from(Student)
        .join(User, User.id == Student.account_id)
        .where(Student.family_phone == phone, Student.family_phone_verified_at.is_not(None), User.is_deleted.is_(False))
    )
    if (held or 0) >= settings.SIGNUP_ACCOUNTS_PER_PHONE:
        raise PhoneLimitReachedError("a family number is full")


async def refuse_a_used_email(db: AsyncSession, email: str) -> None:
    """Only for someone who has just proved that the address reaches them, as above.

    Raises:
        EmailInUseError: An account confirmed it before.
    """
    if await db.scalar(select(User.id).where(User.email == email)) is not None:
        raise EmailInUseError("an email is another account's")


async def _locked(db: AsyncSession, student_id: uuid.UUID) -> tuple[Student, User]:
    row = (
        await db.execute(
            select(Student, User)
            .join(User, User.id == Student.account_id)
            .where(Student.id == student_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()

    return row.Student, row.User


def _unconfirmed(student: Student) -> dict[Channel, str | None]:
    return {
        Channel.WHATSAPP: student.family_phone if student.family_phone_verified_at is None else None,
        Channel.EMAIL: student.unverified_email,
    }


async def send_code(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: CodeAsk) -> OperationResult:
    """
    Raises:
        ContactConfirmedError: There is nothing left to confirm on this channel.
    """
    outgoing: list[CodeMessage] = []

    async def work() -> CodeSent:
        student, _ = await _locked(db, student_id)
        destination = _unconfirmed(student)[asked.channel]
        if destination is None:
            raise ContactConfirmedError(f"student {student_id} has nothing to confirm by {asked.channel.value}")
        sent, message = await codes.issue(db, student_id, asked.channel, destination)
        outgoing.append(message)

        return sent

    done = await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="contact.code",
        body=asked,
        status_code=200,
        work=work,
    )
    if not done.replayed:
        deliver(*outgoing)

    return done


async def confirm(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: CodeConfirm) -> OperationResult:
    """Confirm the address the last code went to. A confirmed email can be used to recover the account from then on.

    Raises:
        CodeExpiredError, CodeUsedError, CodeAttemptsUsedError, CodeWrongError: The code is refused.
        PhoneLimitReachedError, EmailInUseError: The code is right and the address is taken.
    """
    counted = await codes.spend_attempt(db, student_id)

    async def work() -> ContactState:
        student, account = await _locked(db, student_id)
        channel = await codes.use(db, student_id, counted, asked.code, _unconfirmed(student))
        now = datetime.now(UTC)
        if channel is Channel.WHATSAPP:
            assert student.family_phone is not None
            await refuse_a_full_phone(db, student.family_phone)
            student.family_phone_verified_at = now
        else:
            assert student.unverified_email is not None
            await refuse_a_used_email(db, student.unverified_email)
            account.email, account.email_verified = student.unverified_email, True
            student.unverified_email, student.email_verified_at = None, now
        student.version += 1
        try:
            await db.flush()
        except IntegrityError as collision:
            if refused_constraint(collision) in ADDRESS_INDEXES:
                raise EmailInUseError("an email was taken meanwhile") from collision
            raise
        await record_event(db, LEDGER, CONTACT_CONFIRMED, record_id=student_id, record_version=student.version)

        return ContactState(
            family_phone_verified=student.family_phone_verified_at is not None,
            email_verified=account.email is not None and account.email_verified,
        )

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="contact.confirm",
        body=asked,
        status_code=200,
        work=work,
    )
