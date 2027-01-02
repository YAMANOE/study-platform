"""Student accounts: the student's row, reading one's own account, and registered devices."""

import secrets
import uuid
from collections.abc import Collection
from datetime import UTC, datetime

from crudauth import verify_password_async
from sqlalchemy import ARRAY, ColumnElement, Uuid, any_, func, literal, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ....infrastructure.auth.browser import end_browser_sessions, end_sessions, open_sessions
from ...common.collisions import refused_constraint
from ...common.events import record_event
from ...common.operations import OperationResult, run_once
from ..ledger import LEDGER
from ..study.models import ActiveStudy
from ..study_field.plan import GRADE_WITH_FIELDS
from ..user.models import User
from .constants import (
    ACCOUNT_MARKED,
    ACTIVITY_PRECISION,
    DEVICE_REGISTERED,
    DEVICE_REMOVED,
    FIELD_CHANGED,
    MAX_DEVICES,
    SESSIONS_ENDED,
    STUDENT_REGISTERED,
    WATERMARK_CODE_DIGITS,
    WATERMARK_CODE_PREFIX,
    AccountKind,
)
from .exceptions import (
    DeviceAlreadyRegisteredError,
    DeviceLimitReachedError,
    DeviceNotFoundError,
    DeviceUnknownError,
    NoFieldInGradeError,
    PasswordIncorrectError,
    SessionNotFoundError,
    StudentNotFoundError,
)
from .models import Student, StudentDevice
from .schemas import (
    DeviceList,
    DeviceRead,
    DeviceRegister,
    DeviceRemoval,
    DeviceRemove,
    DeviceRemoved,
    FieldChoice,
    SessionEnding,
    SessionList,
    SessionRead,
    SessionsEnd,
    SessionsEnded,
    StudentRead,
)

WATERMARK_CODE_KEY = "uq_student_watermark_code"
WATERMARK_CODE_ATTEMPTS = 10


def new_watermark_code() -> str:
    """A random code: nothing about the account goes into it, so nothing about the account can be read from it."""
    return f"{WATERMARK_CODE_PREFIX}{secrets.randbelow(10**WATERMARK_CODE_DIGITS):0{WATERMARK_CODE_DIGITS}d}"


async def add_student(
    db: AsyncSession,
    *,
    account_id: int,
    grade: int,
    track: str | None,
    adult: bool,
    family_phone: str,
    family_phone_verified_at: datetime | None,
    unverified_email: str | None,
    email_verified_at: datetime | None,
) -> Student:
    """Insert the student of a new login row and record the event, in the caller's transaction.

    Another watermark code is drawn while the one drawn is taken.
    """
    for attempt in range(1, WATERMARK_CODE_ATTEMPTS + 1):
        student = Student(
            account_id=account_id,
            grade=grade,
            watermark_code=new_watermark_code(),
            track=track,
            family_phone=family_phone,
            family_phone_verified_at=family_phone_verified_at,
            unverified_email=unverified_email,
            email_verified_at=email_verified_at,
            says_adult=adult,
        )
        try:
            async with db.begin_nested():
                db.add(student)
        except IntegrityError as collision:
            if refused_constraint(collision) != WATERMARK_CODE_KEY or attempt == WATERMARK_CODE_ATTEMPTS:
                raise
        else:
            await record_event(db, LEDGER, STUDENT_REGISTERED, record_id=student.id, record_version=student.version)

            return student

    raise AssertionError("unreachable")


async def _read_where(db: AsyncSession, condition: ColumnElement[bool]) -> StudentRead | None:
    found = await db.execute(
        select(Student, User.username, User.name, User.email, User.email_verified)
        .join(User, User.id == Student.account_id)
        .where(condition)
        .execution_options(populate_existing=True)
    )
    row = found.one_or_none()
    if row is None:
        return None

    student = row.Student
    return StudentRead(
        id=student.id,
        username=row.username,
        name=row.name,
        grade=student.grade,
        track=student.track,
        family_phone=student.family_phone,
        family_phone_verified=student.family_phone_verified_at is not None,
        email=row.email or student.unverified_email,
        email_verified=row.email is not None and row.email_verified,
        adult=student.says_adult,
        watermark_code=student.watermark_code,
        created_at=student.created_at,
    )


async def read_student(db: AsyncSession, account_id: int) -> StudentRead:
    """The student behind a signed-in account.

    Raises:
        StudentNotFoundError: The account is not a student's.
    """
    student = await _read_where(db, Student.account_id == account_id)
    if student is None:
        raise StudentNotFoundError(f"account {account_id} is not a student")

    return student


async def read_registered(db: AsyncSession, student_id: uuid.UUID) -> StudentRead:
    """The student a sign-up made.

    Raises:
        StudentNotFoundError: No such student.
    """
    student = await _read_where(db, Student.id == student_id)
    if student is None:
        raise StudentNotFoundError(f"no student {student_id}")

    return student


async def choose_field(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: FieldChoice) -> OperationResult:
    """Set the student's field. Choosing the one they have changes nothing and is no event.

    Raises:
        NoFieldInGradeError: The student is not in grade 12.
    """

    async def work() -> FieldChoice:
        student = (await db.scalars(select(Student).where(Student.id == student_id).with_for_update())).one()
        if student.grade != GRADE_WITH_FIELDS:
            raise NoFieldInGradeError(f"student {student_id} is in grade {student.grade}")
        if student.track != asked.track:
            student.track = asked.track
            student.version += 1
            await db.flush()
            await record_event(db, LEDGER, FIELD_CHANGED, record_id=student_id, record_version=student.version)

        return asked

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="student.field",
        body=asked,
        status_code=200,
        work=work,
    )


async def mark_account(db: AsyncSession, student_id: uuid.UUID, kind: AccountKind) -> None:
    """Say whether a real student is behind the account, in the caller's transaction. For scripts: no route calls it.

    Raises:
        StudentNotFoundError: No such student.
    """
    student = await db.scalar(select(Student).where(Student.id == student_id).with_for_update())
    if student is None:
        raise StudentNotFoundError(f"no student {student_id}")
    if student.account_kind == kind:
        return

    student.account_kind = kind
    student.version += 1
    await db.flush()
    await record_event(db, LEDGER, ACCOUNT_MARKED, record_id=student_id, record_version=student.version)


async def grades_of_real(db: AsyncSession, student_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
    """The grades of those of them that are real students. The others are left out."""
    found = await db.execute(
        select(Student.id, Student.grade).where(
            Student.id == any_(literal(list(student_ids), ARRAY(Uuid))), Student.account_kind == AccountKind.REAL
        )
    )

    return dict(found.tuples().all())


async def count_new_students(db: AsyncSession, since: datetime, until: datetime) -> dict[int, int]:
    """How many real students each grade got, from ``since`` up to, not including, ``until``."""
    found = await db.execute(
        select(Student.grade, func.count())
        .where(Student.created_at >= since, Student.created_at < until, Student.account_kind == AccountKind.REAL)
        .group_by(Student.grade)
    )

    return dict(found.tuples().all())


async def is_student_account(db: AsyncSession, account_id: int) -> bool:
    return await db.scalar(select(Student.id).where(Student.account_id == account_id)) is not None


async def lock_student(db: AsyncSession, student_id: uuid.UUID) -> None:
    """Everything that changes a student's devices, or which one studies, waits here and goes one after the other."""
    await db.execute(select(Student.id).where(Student.id == student_id).with_for_update())


async def check_password(db: AsyncSession, account_id: int, password: str) -> None:
    """
    Raises:
        PasswordIncorrectError: It is not the account's.
    """
    stored = await db.scalar(select(User.hashed_password).where(User.id == account_id))
    if stored is None or not await verify_password_async(password, stored):
        raise PasswordIncorrectError(f"the password of account {account_id} was mistyped")


async def student_exists(db: AsyncSession, student_id: uuid.UUID) -> bool:
    """Whether a student has this id, for a module that is about to keep a record under it."""
    return await db.scalar(select(Student.id).where(Student.id == student_id)) is not None


async def touch_device(db: AsyncSession, student_id: uuid.UUID, browser_key: str) -> None:
    """Record that this device is in use, if it is a registered one."""
    now = datetime.now(UTC)
    await db.execute(
        update(StudentDevice)
        .where(
            StudentDevice.student_id == student_id,
            StudentDevice.browser_key == browser_key,
            StudentDevice.last_activity_at < now - ACTIVITY_PRECISION,
        )
        .values(last_activity_at=now)
    )
    await db.commit()


def _read_device(device: StudentDevice, browser_key: str | None) -> DeviceRead:
    return DeviceRead(
        id=device.id,
        name=device.name,
        created_at=device.created_at,
        last_activity_at=device.last_activity_at,
        current=device.browser_key == browser_key,
    )


async def list_devices(db: AsyncSession, student_id: uuid.UUID, browser_key: str | None) -> DeviceList:
    """The student's registered devices, oldest first. ``browser_key`` is the caller's."""
    found = await db.execute(
        select(StudentDevice)
        .where(StudentDevice.student_id == student_id)
        .order_by(StudentDevice.created_at)
        .execution_options(populate_existing=True)
    )

    return DeviceList(limit=MAX_DEVICES, devices=[_read_device(device, browser_key) for device in found.scalars()])


async def add_device(db: AsyncSession, student_id: uuid.UUID, browser_key: str, name: str) -> StudentDevice:
    """Register a browser as a device, up to ``MAX_DEVICES``, in the caller's transaction.

    The student's row is locked while the devices are counted, so two requests at once cannot
    both take the last place.

    Raises:
        DeviceAlreadyRegisteredError: This browser is one of the student's devices.
        DeviceLimitReachedError: The student has ``MAX_DEVICES`` and has to remove one.
    """
    await lock_student(db, student_id)
    registered = (await db.scalars(select(StudentDevice.browser_key).where(StudentDevice.student_id == student_id))).all()
    if browser_key in registered:
        raise DeviceAlreadyRegisteredError(f"student {student_id} registered this device before")
    if len(registered) >= MAX_DEVICES:
        raise DeviceLimitReachedError(f"student {student_id} has {len(registered)} devices")

    device = StudentDevice(student_id=student_id, name=name, browser_key=browser_key)
    db.add(device)
    await db.flush()
    await record_event(db, LEDGER, DEVICE_REGISTERED, record_id=device.id, record_version=device.version)

    return device


async def register_device(
    db: AsyncSession, student_id: uuid.UUID, browser_key: str | None, operation_id: uuid.UUID, asked: DeviceRegister
) -> OperationResult:
    """Register the caller's browser as a device, up to ``MAX_DEVICES``.

    Raises:
        DeviceUnknownError: The session does not say which browser it is in.
        DeviceAlreadyRegisteredError: This browser is one of the student's devices.
        DeviceLimitReachedError: The student has ``MAX_DEVICES`` and has to remove one.
    """
    if browser_key is None:
        raise DeviceUnknownError(f"a session of student {student_id} has no browser")

    async def work() -> DeviceRead:
        return _read_device(await add_device(db, student_id, browser_key, asked.name), browser_key)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="student.device.register",
        body=asked,
        status_code=201,
        work=work,
    )


async def remove_device(
    db: AsyncSession,
    student_id: uuid.UUID,
    account_id: int,
    browser_key: str | None,
    device_id: uuid.UUID,
    operation_id: uuid.UUID,
    asked: DeviceRemove,
) -> OperationResult:
    """Remove a device and end the sessions open on it, once the password is verified (D160).

    The sessions end before the transaction commits. If the commit then fails, the device is
    still listed and has to sign in again; the other order could leave a removed device signed in.

    Raises:
        PasswordIncorrectError: The password is not the student's.
        DeviceNotFoundError: The student has no such device.
    """
    await check_password(db, account_id, asked.password)

    async def work() -> DeviceRemoved:
        await lock_student(db, student_id)
        device = await db.scalar(
            select(StudentDevice).where(StudentDevice.id == device_id, StudentDevice.student_id == student_id).with_for_update()
        )
        if device is None:
            raise DeviceNotFoundError(f"student {student_id} has no device {device_id}")

        # Waits for a save under way on it. After that the next device to study takes the place.
        await db.execute(
            update(ActiveStudy)
            .where(ActiveStudy.student_id == student_id, ActiveStudy.device_id == device_id)
            .values(device_id=None, confirmed=False, version=ActiveStudy.version + 1)
        )
        await db.delete(device)
        await db.flush()
        await record_event(db, LEDGER, DEVICE_REMOVED, record_id=device_id, record_version=device.version + 1)

        return DeviceRemoved(
            id=device_id,
            sessions_ended=await end_browser_sessions(account_id, device.browser_key),
            current=device.browser_key == browser_key,
        )

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="student.device.remove",
        body=DeviceRemoval(device_id=device_id, password=asked.password),
        status_code=200,
        work=work,
    )


async def list_sessions(db: AsyncSession, student_id: uuid.UUID, account_id: int, current: str | None) -> SessionList:
    """Where the student is signed in, the last one used first. ``current`` is the caller's session handle."""
    devices = {
        row.browser_key: row
        for row in await db.execute(
            select(
                StudentDevice.browser_key,
                StudentDevice.id,
                StudentDevice.name,
                (func.coalesce(ActiveStudy.device_id == StudentDevice.id, False)).label("studying"),
            )
            .outerjoin(ActiveStudy, ActiveStudy.student_id == StudentDevice.student_id)
            .where(StudentDevice.student_id == student_id)
        )
    }
    sessions = []
    for session in await open_sessions(account_id):
        device = devices.get(session.browser_key)
        sessions.append(
            SessionRead(
                id=session.handle,
                device_id=device.id if device else None,
                device_name=device.name if device else session.browser_name,
                signed_in_at=session.signed_in_at,
                last_activity_at=session.last_activity_at,
                current=session.handle == current,
                studying=device is not None and device.studying,
            )
        )

    return SessionList(sessions=sessions)


async def end_my_sessions(
    db: AsyncSession,
    student_id: uuid.UUID,
    account_id: int,
    current: str | None,
    operation_id: uuid.UUID,
    asked: SessionsEnd,
    session_id: str | None = None,
) -> OperationResult:
    """End one session, or every other one when none is named, once the password is verified (D160).

    The device stays registered, and stays the study device if it was: this ends a sign-in and nothing else.

    Raises:
        PasswordIncorrectError: The password is not the student's.
        SessionNotFoundError: The student has no such session.
    """
    await check_password(db, account_id, asked.password)

    async def work() -> SessionsEnded:
        handles = [session.handle for session in await open_sessions(account_id)]
        going = [handle for handle in handles if (handle == session_id if session_id else handle != current)]
        if session_id and not going:
            raise SessionNotFoundError(f"student {student_id} has no such session")

        await record_event(db, LEDGER, SESSIONS_ENDED, record_id=student_id, record_version=1)

        return SessionsEnded(sessions_ended=await end_sessions(account_id, going), current=current in going)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="student.sessions.end",
        body=SessionEnding(password=asked.password, session_id=session_id),
        status_code=200,
        work=work,
    )
