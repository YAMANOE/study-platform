"""The steps of signing up. An account is made in the last one, and until then there is only a ``Signup``."""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime

from crudauth import get_password_hash_async
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ....infrastructure.auth.password_policy import validate_first_password
from ....infrastructure.config.settings import settings
from ...common.collisions import refused_constraint
from ...common.events import record_event
from ...common.operations import ANONYMOUS, OperationResult, run_once
from ..consent.tokens import id_from, token_for
from ..contact import codes
from ..contact.addresses import jordanian_mobile, personal_email
from ..contact.constants import CONTACT_CONFIRMED, KEEP_CODES, Channel
from ..contact.exceptions import ContactConfirmedError, EmailInUseError
from ..contact.models import DevelopmentMessage, VerificationCode
from ..contact.schemas import CodeSent
from ..contact.senders import CodeMessage, deliver
from ..contact.service import refuse_a_full_phone, refuse_a_used_email
from ..ledger import LEDGER
from ..student.exceptions import UsernameTakenError
from ..student.service import add_student, read_registered
from ..user.models import User
from ..user.service import ADDRESS_INDEXES, USERNAME_INDEX
from .constants import SIGNUP, SIGNUP_CONTACT_CHANGED, SIGNUP_LIFETIME, SIGNUP_STARTED
from .exceptions import ContactNotConfirmedError, SignupNotFoundError
from .models import Signup
from .schemas import (
    SignupCodeAsk,
    SignupCodeConfirm,
    SignupContactChange,
    SignupFinish,
    SignupRead,
    SignupStart,
    SignupStarted,
    SignupState,
    SignupToken,
    UsernameState,
)

USERNAME_HELD = "uq_signup_username_held"


class _Finished(BaseModel):
    """What the operation remembers. The student is read again, so no name or address is kept with the operation."""

    student_id: uuid.UUID


async def _taken(db: AsyncSession, username: str) -> bool:
    if await db.scalar(select(User.id).where(User.username == username)) is not None:
        return True

    held = select(Signup.id).where(Signup.username == username, Signup.expires_at > datetime.now(UTC), _held())

    return await db.scalar(held.limit(1)) is not None


def _held() -> ColumnElement[bool]:
    """A code was confirmed, which is what holds the username."""
    return or_(Signup.family_phone_verified_at.is_not(None), Signup.email_verified_at.is_not(None))


async def username_state(db: AsyncSession, username: str) -> UsernameState:
    return UsernameState(available=not await _taken(db, username))


def _id_of(asked: SignupToken) -> uuid.UUID:
    signup_id = id_from(SIGNUP, asked.signup_token)
    if signup_id is None:
        raise SignupNotFoundError("a token that is not ours")

    return signup_id


async def _open(db: AsyncSession, signup_id: uuid.UUID, *, lock: bool = True) -> Signup:
    """
    Raises:
        SignupNotFoundError: It is finished, or its hour is over.
    """
    signup = await db.get(Signup, signup_id, with_for_update=lock or None, populate_existing=True)
    if signup is None or signup.expires_at <= datetime.now(UTC):
        raise SignupNotFoundError(f"sign-up {signup_id} is not open")

    return signup


def _ready(signup: Signup) -> bool:
    phone, email = signup.family_phone_verified_at is not None, signup.email_verified_at is not None

    return {"either": phone or email, "phone": phone, "both": phone and email}[settings.SIGNUP_CONFIRMATION]


def _state(signup: Signup) -> SignupState:
    return SignupState(
        family_phone_verified=signup.family_phone_verified_at is not None,
        email_verified=signup.email_verified_at is not None,
        ready_to_finish=_ready(signup),
        expires_at=signup.expires_at,
    )


def _unconfirmed(signup: Signup) -> dict[Channel, str | None]:
    return {
        Channel.WHATSAPP: signup.family_phone if signup.family_phone_verified_at is None else None,
        Channel.EMAIL: signup.email if signup.email_verified_at is None else None,
    }


async def _run(
    db: AsyncSession,
    operation_id: uuid.UUID,
    action: str,
    asked: BaseModel,
    work: Callable[[], Awaitable[BaseModel]],
    status_code: int = 200,
) -> OperationResult:
    return await run_once(
        db,
        LEDGER,
        actor=ANONYMOUS,
        operation_id=operation_id,
        action=action,
        body=asked,
        status_code=status_code,
        work=work,
    )


async def start(db: AsyncSession, operation_id: uuid.UUID, asked: SignupStart) -> OperationResult:
    """Step 1: keep what was typed for an hour, and send the first code.

    No account is looked up by the phone or the email here, so the answer cannot depend on whether one has them.

    Raises:
        PhoneInvalidError, EmailInvalidError, PasswordPolicyException: What was typed cannot be used.
        UsernameTakenError: An account has the name, or a sign-up that is further on.
        ChannelUnavailableError, TooManyCodesError: No code can be sent.
    """
    phone, email = jordanian_mobile(asked.family_phone), personal_email(asked.email)
    signup_id = uuid.uuid5(operation_id, SIGNUP)
    outgoing: list[CodeMessage] = []

    async def work() -> SignupStarted:
        await validate_first_password(asked.password, username=asked.username)
        if await _taken(db, asked.username):
            raise UsernameTakenError("username taken")

        signup = Signup(
            id=signup_id,
            username=asked.username,
            hashed_password=await get_password_hash_async(asked.password),
            family_phone=phone,
            email=email,
            expires_at=datetime.now(UTC) + SIGNUP_LIFETIME,
        )
        db.add(signup)
        await db.flush()
        await record_event(db, LEDGER, SIGNUP_STARTED, record_id=signup_id, record_version=1)
        destination = {Channel.WHATSAPP: phone, Channel.EMAIL: email}[asked.channel]
        sent, message = await codes.issue(db, signup_id, asked.channel, destination)
        outgoing.append(message)

        return SignupStarted(expires_at=signup.expires_at, code=sent)

    done = await _run(db, operation_id, "signup.start", asked, work, 201)
    if not done.replayed:
        deliver(*outgoing)

    return replace(done, body={**done.body, "signup_token": token_for(SIGNUP, signup_id)})


async def read(db: AsyncSession, asked: SignupToken) -> SignupRead:
    signup = await _open(db, _id_of(asked), lock=False)

    return SignupRead(
        **_state(signup).model_dump(), username=signup.username, family_phone=signup.family_phone, email=signup.email
    )


async def send_code(db: AsyncSession, operation_id: uuid.UUID, asked: SignupCodeAsk) -> OperationResult:
    """Send another code, over either channel. The one before stops working.

    Raises:
        SignupNotFoundError: The sign-up is not open.
        ContactConfirmedError: This address was confirmed before.
        ResendTooSoonError, TooManyCodesError, ChannelUnavailableError: No code can be sent.
    """
    signup_id = _id_of(asked)
    outgoing: list[CodeMessage] = []

    async def work() -> CodeSent:
        destination = _unconfirmed(await _open(db, signup_id))[asked.channel]
        if destination is None:
            raise ContactConfirmedError(f"sign-up {signup_id} confirmed it by {asked.channel.value}")
        sent, message = await codes.issue(db, signup_id, asked.channel, destination)
        outgoing.append(message)

        return sent

    done = await _run(db, operation_id, "signup.code", asked, work)
    if not done.replayed:
        deliver(*outgoing)

    return done


async def change_contact(db: AsyncSession, operation_id: uuid.UUID, asked: SignupContactChange) -> OperationResult:
    """Put another number or email in place of an unconfirmed one, and send a code. Codes from before stop working.

    Raises:
        PhoneInvalidError, EmailInvalidError: What was typed cannot be used.
        SignupNotFoundError: The sign-up is not open.
        ContactConfirmedError: It was confirmed before, and cannot be changed here.
        ResendTooSoonError, TooManyCodesError, ChannelUnavailableError: No code can be sent, and nothing changed.
    """
    signup_id = _id_of(asked)
    phone = jordanian_mobile(asked.family_phone) if asked.family_phone is not None else None
    email = personal_email(asked.email) if asked.email is not None else None
    channel = asked.channel or (Channel.WHATSAPP if phone is not None else Channel.EMAIL)
    outgoing: list[CodeMessage] = []

    async def work() -> CodeSent:
        signup = await _open(db, signup_id)
        confirmed = [
            name
            for name, new, at in (
                ("phone", phone, signup.family_phone_verified_at),
                ("email", email, signup.email_verified_at),
            )
            if new is not None and at is not None
        ]
        destination = {Channel.WHATSAPP: phone, Channel.EMAIL: email}[channel] or _unconfirmed(signup)[channel]
        if confirmed or destination is None:
            raise ContactConfirmedError(f"sign-up {signup_id} confirmed it before")

        signup.family_phone, signup.email = phone or signup.family_phone, email or signup.email
        signup.version += 1
        await db.flush()
        await record_event(db, LEDGER, SIGNUP_CONTACT_CHANGED, record_id=signup_id, record_version=signup.version)
        sent, message = await codes.issue(db, signup_id, channel, destination)
        outgoing.append(message)

        return sent

    done = await _run(db, operation_id, "signup.contact", asked, work)
    if not done.replayed:
        deliver(*outgoing)

    return done


async def confirm(db: AsyncSession, operation_id: uuid.UUID, asked: SignupCodeConfirm) -> OperationResult:
    """Step 2: confirm the address the last code went to, and hold the username until the hour is over.

    Raises:
        SignupNotFoundError: The sign-up is not open.
        CodeExpiredError, CodeUsedError, CodeAttemptsUsedError, CodeWrongError: The code is refused.
        PhoneLimitReachedError, EmailInUseError: The code is right and the address is taken. The student can change it.
        UsernameTakenError: Someone else got further with the same name meanwhile.
    """
    signup_id = _id_of(asked)
    counted = await codes.spend_attempt(db, signup_id)

    async def work() -> SignupState:
        signup = await _open(db, signup_id)
        destinations: dict[Channel, str | None] = {Channel.WHATSAPP: signup.family_phone, Channel.EMAIL: signup.email}
        channel = await codes.use(db, signup_id, counted, asked.code, destinations)
        now = datetime.now(UTC)
        if channel is Channel.WHATSAPP:
            await refuse_a_full_phone(db, signup.family_phone)
        else:
            await refuse_a_used_email(db, signup.email)
        if not signup.family_phone_verified_at and not signup.email_verified_at:
            await _hold_username(db, signup, now)
        if channel is Channel.WHATSAPP:
            signup.family_phone_verified_at = now
        else:
            signup.email_verified_at = now
        signup.version += 1
        try:
            await db.flush()
        except IntegrityError as collision:
            if refused_constraint(collision) == USERNAME_HELD:
                raise UsernameTakenError("username taken meanwhile") from collision
            raise
        await record_event(db, LEDGER, CONTACT_CONFIRMED, record_id=signup_id, record_version=signup.version)

        return _state(signup)

    return await _run(db, operation_id, "signup.confirm", asked, work)


async def _hold_username(db: AsyncSession, signup: Signup, now: datetime) -> None:
    if await _taken(db, signup.username):
        raise UsernameTakenError("username taken meanwhile")

    # One whose hour is over, and that the hourly sweep has not reached yet, holds nothing any more.
    await db.execute(
        delete(Signup)
        .where(Signup.username == signup.username, Signup.id != signup.id, Signup.expires_at <= now, _held())
        .execution_options(synchronize_session=False)
    )


async def finish(db: AsyncSession, operation_id: uuid.UUID, asked: SignupFinish) -> OperationResult:
    """Step 3: make the login row and the student, and forget the sign-up. Nobody is signed in by it.

    An email that was not confirmed stays on the student as unconfirmed, and is no way into the account.

    Raises:
        SignupNotFoundError: The sign-up is not open, or was finished by another operation.
        ContactNotConfirmedError: What ``SIGNUP_CONFIRMATION`` asks for is not confirmed.
        PhoneLimitReachedError, EmailInUseError, UsernameTakenError: Another account was faster.
    """
    signup_id = _id_of(asked)

    async def work() -> _Finished:
        signup = await _open(db, signup_id)
        if not _ready(signup):
            raise ContactNotConfirmedError(f"sign-up {signup_id} is not confirmed")
        if signup.family_phone_verified_at is not None:
            await refuse_a_full_phone(db, signup.family_phone)

        proven = signup.email_verified_at is not None
        account = User(
            name=asked.name,
            username=signup.username,
            email=signup.email if proven else None,
            hashed_password=signup.hashed_password,
            email_verified=proven,
        )
        db.add(account)
        try:
            await db.flush()
        except IntegrityError as collision:
            refused_by = refused_constraint(collision)
            if refused_by == USERNAME_INDEX:
                raise UsernameTakenError("username taken") from collision
            if refused_by in ADDRESS_INDEXES:
                raise EmailInUseError("an email was taken meanwhile") from collision
            raise

        student = await add_student(
            db,
            account_id=account.id,
            grade=asked.grade,
            track=asked.track,
            adult=asked.adult,
            family_phone=signup.family_phone,
            family_phone_verified_at=signup.family_phone_verified_at,
            unverified_email=None if proven else signup.email,
            email_verified_at=signup.email_verified_at,
        )
        await db.delete(signup)
        await db.flush()

        return _Finished(student_id=student.id)

    done = await _run(db, operation_id, "signup.finish", asked, work, 201)
    registered = await read_registered(db, uuid.UUID(done.body["student_id"]))

    return replace(done, body=registered.model_dump(mode="json"))


async def forget_the_old(sessions: async_sessionmaker[AsyncSession], now: datetime) -> int:
    """Delete the sign-ups whose hour is over, and the codes no limit looks back to. Answers how many sign-ups."""
    async with sessions() as db, db.begin():
        gone = await db.execute(delete(Signup).where(Signup.expires_at <= now).returning(Signup.id))
        await db.execute(delete(VerificationCode).where(VerificationCode.sent_at <= now - KEEP_CODES))
        await db.execute(delete(DevelopmentMessage).where(DevelopmentMessage.created_at <= now - KEEP_CODES))

        return len(gone.all())
