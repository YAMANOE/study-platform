"""Which device studies now: taking the place when it is free, moving it, and refusing the others (D160).

Everything that changes the place waits on the student's row, as registering and removing a device do. A request that
writes work holds the place itself until it commits, so a move waits for it, and nothing written before the move lands
after it.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from crudauth.exceptions import UnauthorizedException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....infrastructure.auth.browser import session_browser
from ...common.events import record_event
from ...common.operations import OperationResult, run_once
from ..ledger import LEDGER
from ..student.exceptions import DeviceLimitReachedError, DeviceUnknownError
from ..student.models import Student, StudentDevice
from ..student.service import add_device, check_password, lock_student
from .confirmation import must_confirm
from .constants import STUDY_MOVED, STUDY_STARTED, UNUSUAL_MOVES, UNUSUAL_SWITCHING, UNUSUAL_WINDOW
from .exceptions import (
    DeviceNotRegisteredError,
    StudyConfirmationRequiredError,
    StudyDeviceChangedError,
    StudyElsewhereError,
)
from .models import ActiveStudy, StudyMove
from .schemas import ActiveDevice, StudyMoveHere, StudyMoveOperation, StudyRead


@dataclass(frozen=True)
class StudySession:
    """The session a request came in, as far as the study device is concerned."""

    student_id: uuid.UUID
    account_id: int
    browser_key: str | None
    session_id: str | None


@dataclass(frozen=True)
class StudyDevice:
    """The active study device, for a module that lets the request go on."""

    device_id: uuid.UUID
    since: datetime
    confirmed: bool
    """Whether the password was typed when study came here."""
    version: int


@dataclass(frozen=True)
class _Place:
    study: StudyDevice
    browser_key: str


async def _place(db: AsyncSession, student_id: uuid.UUID, *, hold: bool = False) -> _Place | None:
    wanted = (
        select(ActiveStudy.device_id, ActiveStudy.since, ActiveStudy.confirmed, ActiveStudy.version, StudentDevice.browser_key)
        .join(StudentDevice, StudentDevice.id == ActiveStudy.device_id)
        .where(ActiveStudy.student_id == student_id)
    )
    if hold:
        wanted = wanted.with_for_update(read=True, of=ActiveStudy)
    row = (await db.execute(wanted)).one_or_none()

    return _Place(StudyDevice(row.device_id, row.since, row.confirmed, row.version), row.browser_key) if row else None


async def read_state(db: AsyncSession, session: StudySession) -> StudyRead:
    row = (
        await db.execute(
            select(ActiveStudy, StudentDevice)
            .outerjoin(StudentDevice, StudentDevice.id == ActiveStudy.device_id)
            .where(ActiveStudy.student_id == session.student_id)
            .execution_options(populate_existing=True)
        )
    ).one_or_none()
    study, device = row.tuple() if row else (None, None)
    reason: Literal["running_exam", "unusual_moves"] | None = None
    if await must_confirm(db, session.student_id):
        reason = "running_exam"
    elif await _moves_lately(db, session.student_id) >= UNUSUAL_MOVES:
        reason = "unusual_moves"

    return StudyRead(
        active_device=ActiveDevice(id=device.id, name=device.name, last_activity_at=device.last_activity_at, since=study.since)
        if study and device
        else None,
        here=device is not None and device.browser_key == session.browser_key,
        registered=await _own_device(db, session) is not None,
        version=study.version if study else 0,
        password_needed=reason is not None,
        password_reason=reason,
    )


async def _own_device(db: AsyncSession, session: StudySession) -> StudentDevice | None:
    found: StudentDevice | None = await db.scalar(
        select(StudentDevice).where(
            StudentDevice.student_id == session.student_id, StudentDevice.browser_key == session.browser_key
        )
    )
    return found


async def _moves_lately(db: AsyncSession, student_id: uuid.UUID) -> int:
    """Moves inside the window, since the last one the password was typed for."""
    confirmed = (
        select(func.max(StudyMove.moved_at)).where(StudyMove.student_id == student_id, StudyMove.confirmed).scalar_subquery()
    )
    counted = await db.scalar(
        select(func.count())
        .select_from(StudyMove)
        .where(
            StudyMove.student_id == student_id,
            StudyMove.moved_at > datetime.now(UTC) - UNUSUAL_WINDOW,
            StudyMove.moved_at > func.coalesce(confirmed, datetime.min.replace(tzinfo=UTC)),
        )
    )
    return counted or 0


async def hold_place(db: AsyncSession, session: StudySession, *, writes: bool) -> tuple[StudyDevice, bool]:
    """The caller's device as the active one, and whether it became so just now. The caller commits.

    When no device studies, this one takes the place, and is registered first if there is room for it. Signing in alone
    never does: it takes a request to study.

    Raises:
        DeviceUnknownError: The session does not say which browser it is in.
        StudyElsewhereError: Another device is the active one.
        DeviceNotRegisteredError: Nothing is active, and this device has no place among the three.
    """
    if session.browser_key is None:
        raise DeviceUnknownError(f"a session of student {session.student_id} has no browser")

    taken = False
    place = await _place(db, session.student_id, hold=writes)
    if place is None:
        place, taken = await _take_free_place(db, session, session.browser_key)
    if place.browser_key != session.browser_key:
        raise StudyElsewhereError(await read_state(db, session))

    return place.study, taken


async def _take_free_place(db: AsyncSession, session: StudySession, browser_key: str) -> tuple[_Place, bool]:
    await lock_student(db, session.student_id)
    place = await _place(db, session.student_id)
    if place is not None:
        return place, False

    device = await _device_here(db, session, browser_key)
    if device is None:
        raise DeviceNotRegisteredError(f"student {session.student_id} has no place for another device")
    study = await _put(db, session.student_id, device.id, confirmed=False)
    await record_event(db, LEDGER, STUDY_STARTED, record_id=device.id, record_version=study.version)

    return _Place(study, browser_key), True


async def _device_here(db: AsyncSession, session: StudySession, browser_key: str) -> StudentDevice | None:
    """The caller's device, registered now if it was not. ``None`` when there is no room. The student is locked.

    A device removed a moment ago must not come back through a request that was already on its way, and its sessions
    end before the removal lets go of the lock: so the session is looked at again.
    """
    live = await session_browser(session.session_id)
    if live is None or live.key != browser_key:
        raise UnauthorizedException("Not authenticated")

    device = await _own_device(db, session)
    if device is not None:
        return device
    try:
        return await add_device(db, session.student_id, browser_key, live.name)
    except DeviceLimitReachedError:
        return None


async def _put(db: AsyncSession, student_id: uuid.UUID, device_id: uuid.UUID, *, confirmed: bool) -> StudyDevice:
    """Make this the active device. Waits for writes under way on the one before."""
    study = await db.get(ActiveStudy, student_id, with_for_update=True, populate_existing=True)
    now = datetime.now(UTC)
    if study is None:
        study = ActiveStudy(student_id=student_id, device_id=device_id, since=now, confirmed=confirmed)
        db.add(study)
    else:
        study.device_id, study.since, study.confirmed = device_id, now, confirmed
        study.version += 1
    await db.flush()

    return StudyDevice(device_id, now, confirmed, study.version)


async def move_here(db: AsyncSession, session: StudySession, operation_id: uuid.UUID, asked: StudyMoveHere) -> OperationResult:
    """Make the caller's device the active one, after the student confirmed it.

    Moving to the device that is active already changes nothing, and with the password it counts as confirmed.

    Raises:
        PasswordIncorrectError: A password was sent and is not the student's.
        DeviceUnknownError: The session does not say which browser it is in.
        DeviceNotRegisteredError: This device has no place among the three.
        StudyDeviceChangedError: Another device took the place since the student looked.
        StudyConfirmationRequiredError: Study moved unusually often or an exam is under way, and no password was sent.
    """
    browser_key = session.browser_key
    if browser_key is None:
        raise DeviceUnknownError(f"a session of student {session.student_id} has no browser")
    confirmed = asked.password is not None
    if asked.password is not None:
        await check_password(db, session.account_id, asked.password)

    async def work() -> StudyRead:
        await lock_student(db, session.student_id)
        device = await _device_here(db, session, browser_key)
        if device is None:
            raise DeviceNotRegisteredError(f"student {session.student_id} has no place for another device")

        study = await db.get(ActiveStudy, session.student_id, populate_existing=True)
        if study is not None and study.device_id == device.id:
            study.confirmed = study.confirmed or confirmed
            await db.flush()
            return await read_state(db, session)
        if asked.version != (study.version if study else 0):
            raise StudyDeviceChangedError(await read_state(db, session))

        lately = await _moves_lately(db, session.student_id)
        if lately >= UNUSUAL_MOVES and not confirmed:
            raise StudyConfirmationRequiredError(f"student {session.student_id} moved study {lately} times")

        left = study.device_id if study else None
        now_active = await _put(db, session.student_id, device.id, confirmed=confirmed)
        if left is None:
            await record_event(db, LEDGER, STUDY_STARTED, record_id=device.id, record_version=now_active.version)
            return await read_state(db, session)
        # Asked once the place is ours: an exam that was just starting on the other device is there by now.
        if not confirmed and await must_confirm(db, session.student_id):
            raise StudyConfirmationRequiredError(f"student {session.student_id} has an exam under way")

        move = StudyMove(session.student_id, from_device_id=left, to_device_id=device.id, confirmed=confirmed)
        db.add(move)
        await db.flush()
        await record_event(db, LEDGER, STUDY_MOVED, record_id=move.id, record_version=1)
        if not confirmed and lately + 1 == UNUSUAL_MOVES:
            await record_event(db, LEDGER, UNUSUAL_SWITCHING, record_id=move.id, record_version=1)

        return await read_state(db, session)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{session.student_id}",
        operation_id=operation_id,
        action="student.study.move",
        body=StudyMoveOperation(**asked.model_dump(), browser_key=browser_key),
        status_code=200,
        work=work,
    )


async def study_browser(db: AsyncSession, account_id: int) -> str | None:
    """The browser an account studies in, whose session a sign-in elsewhere must not push out (D160)."""
    found: str | None = await db.scalar(
        select(StudentDevice.browser_key)
        .join(ActiveStudy, ActiveStudy.device_id == StudentDevice.id)
        .join(Student, Student.id == ActiveStudy.student_id)
        .where(Student.account_id == account_id)
    )
    return found
