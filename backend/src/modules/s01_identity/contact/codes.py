"""Issuing and checking codes, in the caller's transaction."""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ....infrastructure.config.settings import settings
from ...common.events import record_event
from ..ledger import LEDGER
from .constants import (
    CODE_ISSUED,
    CODE_LENGTH,
    CODES_PER_DESTINATION_DAY,
    CODES_PER_DESTINATION_HOUR,
    CODES_PER_SUBJECT,
    DAY,
    HOUR,
    MAX_ATTEMPTS,
    Channel,
)
from .exceptions import (
    CodeAttemptsUsedError,
    CodeExpiredError,
    CodeUsedError,
    CodeWrongError,
    ResendTooSoonError,
    TooManyCodesError,
)
from .models import VerificationCode
from .schemas import CodeSent
from .senders import CodeMessage, sender_for


def _keyed(purpose: str, content: str) -> bytes:
    return hmac.new(settings.SECRET_KEY.encode(), f"{purpose}:{content}".encode(), hashlib.sha256).digest()


def destination_digest(channel: Channel, destination: str) -> str:
    return _keyed("contact-destination", f"{channel.value}:{destination}").hex()


def code_digest(code_id: uuid.UUID, code: str) -> str:
    """Keyed, because a plain digest of six digits is undone by trying them all."""
    return _keyed("contact-code", f"{code_id}:{code}").hex()


async def lock_destination(db: AsyncSession, channel: Channel, destination: str) -> None:
    """Whoever counts what one number or address has waits here, until the transaction ends."""
    key = int.from_bytes(bytes.fromhex(destination_digest(channel, destination))[:8], signed=True)
    await db.execute(select(func.pg_advisory_xact_lock(key)))


def _wait(until: datetime, now: datetime) -> int:
    return max(1, -int((now - until).total_seconds() // 1))


async def _refuse_too_many(db: AsyncSession, subject_id: uuid.UUID, digest: str, now: datetime) -> int:
    """Check every limit, and answer how many more codes the subject may ask for after this one."""
    to_it = VerificationCode.destination_digest == digest
    for_it = VerificationCode.subject_id == subject_id

    last = await db.scalar(select(func.max(VerificationCode.sent_at)).where(to_it, for_it))
    if last is not None:
        ready = last + timedelta(seconds=settings.SIGNUP_RESEND_SECONDS)
        if ready > now:
            raise ResendTooSoonError(_wait(ready, now))

    left = 0
    for which, window, most in (
        (to_it, DAY, CODES_PER_DESTINATION_DAY),
        (to_it, HOUR, CODES_PER_DESTINATION_HOUR),
        (for_it, HOUR, CODES_PER_SUBJECT),
    ):
        recent = await db.scalars(
            select(VerificationCode.sent_at)
            .where(which, VerificationCode.sent_at > now - window)
            .order_by(VerificationCode.sent_at.desc())
            .limit(most)
        )
        sent = recent.all()
        if len(sent) == most:
            raise TooManyCodesError(_wait(sent[-1] + window, now))
        left = most - len(sent) - 1

    return left


async def issue(db: AsyncSession, subject_id: uuid.UUID, channel: Channel, destination: str) -> tuple[CodeSent, CodeMessage]:
    """Store a new code, which is the only one in force for the subject from now on.

    The message goes to ``senders.deliver`` once the transaction committed, and never before. The subject is locked.

    Raises:
        ChannelUnavailableError: Nothing can be sent this way.
        ResendTooSoonError: One went to the same address a moment ago.
        TooManyCodesError: The subject, or the address, had as many as it may.
    """
    sender_for(channel)
    await lock_destination(db, channel, destination)
    now = datetime.now(UTC)
    digest = destination_digest(channel, destination)
    left = await _refuse_too_many(db, subject_id, digest, now)

    code_id = uuid.uuid4()
    code = f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"
    expires_at = now + timedelta(seconds=settings.SIGNUP_CODE_LIFETIME_SECONDS)
    db.add(VerificationCode(code_id, subject_id, channel.value, digest, code_digest(code_id, code), now, expires_at))
    await db.flush()
    await record_event(db, LEDGER, CODE_ISSUED, record_id=code_id, record_version=1)

    sent = CodeSent(
        channel=channel,
        expires_at=expires_at,
        resend_at=now + timedelta(seconds=settings.SIGNUP_RESEND_SECONDS),
        codes_left=left,
    )

    return sent, CodeMessage(channel, destination, code)


async def _last(db: AsyncSession, subject_id: uuid.UUID) -> VerificationCode | None:
    found: VerificationCode | None = await db.scalar(
        select(VerificationCode)
        .where(VerificationCode.subject_id == subject_id)
        .order_by(VerificationCode.sent_at.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )

    return found


async def spend_attempt(db: AsyncSession, subject_id: uuid.UUID) -> uuid.UUID | None:
    """Count one guess at the code in force, and commit, so that a refusal afterwards cannot give it back.

    Counted before the code is compared, in one statement: guesses sent at once cannot share an attempt. Answers which
    code it was counted on, or ``None`` when there is none left to guess at.
    """
    last = await _last(db, subject_id)
    counted: uuid.UUID | None = None
    if last is not None:
        counted = await db.scalar(
            update(VerificationCode)
            .where(
                VerificationCode.id == last.id,
                VerificationCode.consumed_at.is_(None),
                VerificationCode.expires_at > datetime.now(UTC),
                VerificationCode.attempts < MAX_ATTEMPTS,
            )
            .values(attempts=VerificationCode.attempts + 1)
            .returning(VerificationCode.id)
            .execution_options(synchronize_session=False)
        )
    await db.commit()

    return counted


async def use(
    db: AsyncSession,
    subject_id: uuid.UUID,
    counted: uuid.UUID | None,
    typed: str,
    destinations: dict[Channel, str | None],
) -> Channel:
    """Use up the code in force, and answer which address it proves. The subject is locked.

    ``counted`` is what ``spend_attempt`` answered. ``destinations`` are the subject's addresses now: a code sent to
    the number before it was changed proves nothing about the new one.

    Raises:
        CodeExpiredError, CodeUsedError, CodeAttemptsUsedError, CodeWrongError: Why it is refused.
    """
    last = await _last(db, subject_id)
    if last is None:
        raise CodeExpiredError("no code was sent")
    if last.consumed_at is not None:
        raise CodeUsedError(f"code {last.id} was used")
    channel = Channel(last.channel)
    now_at = destinations[channel]
    if last.expires_at <= datetime.now(UTC) or now_at is None or destination_digest(channel, now_at) != last.destination_digest:
        raise CodeExpiredError(f"code {last.id} is out of force")
    if counted != last.id:
        if last.attempts >= MAX_ATTEMPTS:
            raise CodeAttemptsUsedError(f"code {last.id} was guessed at too often")
        raise CodeExpiredError("another code was sent meanwhile")
    if not hmac.compare_digest(last.code_digest, code_digest(last.id, typed)):
        raise CodeWrongError(MAX_ATTEMPTS - last.attempts)

    last.consumed_at = datetime.now(UTC)
    await db.flush()

    return channel
