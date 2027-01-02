"""Consent: the student's link, the guardian's answer, a student's own from 18, and withdrawal (D246)."""

import uuid
from collections.abc import Collection
from dataclasses import replace
from datetime import UTC, date, datetime

from pydantic import BaseModel
from sqlalchemy import ARRAY, Uuid, any_, func, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...common.events import record_event
from ...common.operations import ANONYMOUS, OperationResult, run_once
from ..ledger import LEDGER
from ..student.models import Student
from ..user.models import User
from .constants import (
    ADULT_AGE,
    CONSENT_GIVEN,
    CONSENT_LINK_CREATED,
    CONSENT_TEXTS,
    CONSENT_WITHDRAWN,
    JORDAN_TIME,
    LINK_LIFETIME,
    TEXT_VERSION,
    ConsentKind,
    Withdrawer,
)
from .exceptions import (
    ConsentAlreadyGivenError,
    ConsentLinkExpiredError,
    ConsentLinkInvalidError,
    ConsentLinkUsedError,
    ConsentTextChangedError,
    GuardianConsentRequiredError,
    NoConsentError,
)
from .models import Consent, ConsentLink
from .schemas import (
    ConsentLinkCreated,
    ConsentRead,
    ConsentStatus,
    ConsentWithdrawn,
    GuardianConsent,
    GuardianPage,
    LinkRequest,
    SelfConsent,
    TokenOnly,
)
from .tokens import GIVE, WITHDRAW, id_from, link_for


async def has_consent(db: AsyncSession, student_id: uuid.UUID) -> bool:
    """Whether a consent is in force. Without one, only the trial lesson is open and no conversation is kept."""
    return await _in_force(db, student_id) is not None


async def withdrawn_among(db: AsyncSession, student_ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    """Those of them who had a consent and have none in force now."""
    found = await db.scalars(
        select(Consent.student_id)
        .where(Consent.student_id == any_(literal(list(student_ids), ARRAY(Uuid))))
        .group_by(Consent.student_id)
        .having(func.bool_and(Consent.withdrawn_at.is_not(None)))
    )

    return set(found)


async def _in_force(db: AsyncSession, student_id: uuid.UUID) -> Consent | None:
    found: Consent | None = await db.scalar(
        select(Consent)
        .where(Consent.student_id == student_id, Consent.withdrawn_at.is_(None))
        .execution_options(populate_existing=True)
    )

    return found


async def kinds_in_force(db: AsyncSession, student_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, ConsentKind]:
    """Who consented, for those of these students with a consent in force."""
    found = await db.execute(
        select(Consent.student_id, Consent.kind).where(Consent.student_id.in_(student_ids), Consent.withdrawn_at.is_(None))
    )

    return {student_id: ConsentKind(kind) for student_id, kind in found}


async def _lock_student(db: AsyncSession, student_id: uuid.UUID) -> None:
    """Everything that changes a student's consent waits here, so two answers at once become one after the other."""
    await db.execute(select(Student.id).where(Student.id == student_id).with_for_update())


async def read_status(db: AsyncSession, student_id: uuid.UUID) -> ConsentStatus:
    last = await db.scalar(
        select(Consent)
        .where(Consent.student_id == student_id)
        .order_by(Consent.given_at.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )

    return ConsentStatus(
        in_force=last is not None and last.withdrawn_at is None,
        consent=ConsentRead.model_validate(last, from_attributes=True) if last else None,
        adult_text=CONSENT_TEXTS[ConsentKind.SELF],
        text_version=TEXT_VERSION,
    )


async def create_link(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID) -> OperationResult:
    """A link that works once, for ``LINK_LIFETIME``. A retry gets the same link.

    Raises:
        ConsentAlreadyGivenError: There is nothing to ask for.
    """
    link_id = uuid.uuid5(operation_id, str(student_id))

    async def work() -> ConsentLinkCreated:
        await _lock_student(db, student_id)
        if await _in_force(db, student_id) is not None:
            raise ConsentAlreadyGivenError(f"student {student_id} has consent")

        link = ConsentLink(id=link_id, student_id=student_id, expires_at=datetime.now(UTC) + LINK_LIFETIME)
        db.add(link)
        await db.flush()
        await record_event(db, LEDGER, CONSENT_LINK_CREATED, record_id=link_id, record_version=1)

        return ConsentLinkCreated(expires_at=link.expires_at)

    done = await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="consent.link",
        body=LinkRequest(),
        status_code=201,
        work=work,
    )

    return replace(done, body={**done.body, "link": link_for(GIVE, link_id)})


async def _usable_link(db: AsyncSession, token: str) -> ConsentLink:
    """The link a token names.

    Raises:
        ConsentLinkInvalidError, ConsentLinkUsedError, ConsentLinkExpiredError: Why it cannot be used.
    """
    link_id = id_from(GIVE, token)
    link = await db.get(ConsentLink, link_id, populate_existing=True) if link_id else None
    if link is None:
        raise ConsentLinkInvalidError("no such link")
    if link.used_at is not None:
        raise ConsentLinkUsedError(f"link {link.id} was used")
    if link.expires_at <= datetime.now(UTC):
        raise ConsentLinkExpiredError(f"link {link.id} has expired")

    return link


async def open_link(db: AsyncSession, asked: TokenOnly) -> GuardianPage:
    """What the guardian reads before agreeing. Opening the link does not use it up."""
    link = await _usable_link(db, asked.token)
    name = await db.scalar(select(User.name).join(Student, Student.account_id == User.id).where(Student.id == link.student_id))

    return GuardianPage(
        student_name=name or "",
        text=CONSENT_TEXTS[ConsentKind.GUARDIAN],
        text_version=TEXT_VERSION,
        expires_at=link.expires_at,
    )


async def _give(db: AsyncSession, consent: Consent) -> None:
    """Store a consent and close every link still open: a link from before a withdrawal must not undo it."""
    if await _in_force(db, consent.student_id) is not None:
        raise ConsentAlreadyGivenError(f"student {consent.student_id} has consent")

    db.add(consent)
    await db.execute(
        update(ConsentLink)
        .where(
            ConsentLink.student_id == consent.student_id,
            ConsentLink.used_at.is_(None),
            ConsentLink.expires_at > consent.given_at,
        )
        .values(expires_at=consent.given_at)
    )
    await db.flush()
    await record_event(db, LEDGER, CONSENT_GIVEN, record_id=consent.id, record_version=consent.version)


class _Given(BaseModel):
    """What the operation remembers. The withdrawal link is signed again from the id."""

    consent_id: uuid.UUID
    given_at: datetime


async def give_as_guardian(db: AsyncSession, operation_id: uuid.UUID, asked: GuardianConsent) -> OperationResult:
    """Record a guardian's consent with its time and text, and use the link up.

    Raises:
        ConsentTextChangedError: Another wording is in use now.
        ConsentAlreadyGivenError: Someone else consented first.
        ConsentLinkInvalidError, ConsentLinkUsedError, ConsentLinkExpiredError: The link cannot be used.
    """

    async def work() -> _Given:
        await _lock_student(db, (await _usable_link(db, asked.token)).student_id)
        link = await _usable_link(db, asked.token)
        _refuse_another_text(asked.text_version)

        now = datetime.now(UTC)
        link.used_at = now
        consent = Consent(
            student_id=link.student_id,
            kind=ConsentKind.GUARDIAN.value,
            text_version=TEXT_VERSION,
            text=CONSENT_TEXTS[ConsentKind.GUARDIAN],
            given_at=now,
            link_id=link.id,
        )
        await _give(db, consent)

        return _Given(consent_id=consent.id, given_at=now)

    done = await run_once(
        db,
        LEDGER,
        actor=ANONYMOUS,
        operation_id=operation_id,
        action="consent.give",
        body=asked,
        status_code=201,
        work=work,
    )
    withdrawal = link_for(WITHDRAW, uuid.UUID(done.body["consent_id"]))

    return replace(done, body={"given_at": done.body["given_at"], "withdrawal_link": withdrawal})


def _refuse_another_text(version: str) -> None:
    if version != TEXT_VERSION:
        raise ConsentTextChangedError(f"read {version}, now {TEXT_VERSION}")


def age_on(day: date, birth_date: date) -> int:
    return day.year - birth_date.year - ((day.month, day.day) < (birth_date.month, birth_date.day))


async def give_as_student(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: SelfConsent
) -> OperationResult:
    """Record the consent of a student who is 18 or more. The birth date is the student's word.

    Raises:
        GuardianConsentRequiredError: The birth date makes them younger. It is not kept.
        ConsentTextChangedError: Another wording is in use now.
        ConsentAlreadyGivenError: There is a consent already.
    """

    async def work() -> ConsentRead:
        now = datetime.now(UTC)
        if age_on(now.astimezone(JORDAN_TIME).date(), asked.birth_date) < ADULT_AGE:
            raise GuardianConsentRequiredError(f"student {student_id} is under {ADULT_AGE}")
        _refuse_another_text(asked.text_version)

        await _lock_student(db, student_id)
        consent = Consent(
            student_id=student_id,
            kind=ConsentKind.SELF.value,
            text_version=TEXT_VERSION,
            text=CONSENT_TEXTS[ConsentKind.SELF],
            given_at=now,
            birth_date=asked.birth_date,
        )
        await _give(db, consent)

        return ConsentRead.model_validate(consent, from_attributes=True)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="consent.self",
        body=asked,
        status_code=201,
        work=work,
    )


async def _withdraw(db: AsyncSession, consent: Consent | None, by: Withdrawer) -> ConsentWithdrawn:
    if consent is None or consent.withdrawn_at is not None:
        raise NoConsentError("nothing to withdraw")

    now = datetime.now(UTC)
    consent.withdrawn_at = now
    consent.withdrawn_by = by.value
    consent.version += 1
    await db.flush()
    await record_event(db, LEDGER, CONSENT_WITHDRAWN, record_id=consent.id, record_version=consent.version)

    return ConsentWithdrawn(withdrawn_at=now)


async def withdraw_as_guardian(db: AsyncSession, operation_id: uuid.UUID, asked: TokenOnly) -> OperationResult:
    """Withdraw the one consent the link belongs to. A later consent has a link of its own.

    Raises:
        ConsentLinkInvalidError: Not a withdrawal link.
        NoConsentError: It was withdrawn before.
    """
    consent_id = id_from(WITHDRAW, asked.token)

    async def work() -> ConsentWithdrawn:
        consent = await db.get(Consent, consent_id) if consent_id else None
        if consent is None:
            raise ConsentLinkInvalidError("no such consent")

        await _lock_student(db, consent.student_id)
        await db.refresh(consent)

        return await _withdraw(db, consent, Withdrawer.GUARDIAN)

    return await run_once(
        db,
        LEDGER,
        actor=ANONYMOUS,
        operation_id=operation_id,
        action="consent.withdraw",
        body=asked,
        status_code=200,
        work=work,
    )


async def withdraw_as_student(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID) -> OperationResult:
    """Withdraw whichever consent is in force. It is the way left when a guardian lost the withdrawal link.

    Raises:
        NoConsentError: None is in force.
    """

    async def work() -> ConsentWithdrawn:
        await _lock_student(db, student_id)

        return await _withdraw(db, await _in_force(db, student_id), Withdrawer.STUDENT)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="consent.withdraw",
        body=LinkRequest(),
        status_code=200,
        work=work,
    )
