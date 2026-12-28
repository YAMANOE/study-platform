"""Student accounts: registration, reading one's own account, and registered devices."""

import uuid

from crudauth import get_password_hash_async
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ....infrastructure.auth.setup import auth
from ...common.collisions import refused_constraint
from ...common.events import record_event
from ...common.operations import ANONYMOUS, OperationResult, run_once
from ..ledger import LEDGER
from ..user.constants import NAME_MAX_LENGTH
from ..user.models import User
from ..user.service import USERNAME_INDEX
from .constants import DEVICE_REGISTERED, MAX_DEVICES, STUDENT_REGISTERED
from .exceptions import DeviceLimitReachedError, StudentNotFoundError, UsernameTakenError
from .models import Student, StudentDevice
from .schemas import DeviceList, DeviceRead, DeviceRegister, StudentRead, StudentRegister


async def register_student(db: AsyncSession, operation_id: uuid.UUID, asked: StudentRegister) -> OperationResult:
    """Create the login row, the student and the event in one transaction."""

    async def work() -> StudentRead:
        await auth.validate_password(asked.password, source="register")
        account = User(
            # The student gives a name after registering (D157); until then the username stands in.
            name=asked.username[:NAME_MAX_LENGTH],
            username=asked.username,
            email=None,
            hashed_password=await get_password_hash_async(asked.password),
        )
        db.add(account)
        try:
            await db.flush()
        except IntegrityError as collision:
            if refused_constraint(collision) == USERNAME_INDEX:
                raise UsernameTakenError("username taken") from collision
            raise

        student = Student(account_id=account.id, family_phone=asked.family_phone)
        db.add(student)
        await db.flush()
        await record_event(db, LEDGER, STUDENT_REGISTERED, record_id=student.id, record_version=student.version)

        return _read(student, account.username)

    return await run_once(
        db,
        LEDGER,
        actor=ANONYMOUS,
        operation_id=operation_id,
        action="student.register",
        body=asked,
        status_code=201,
        work=work,
    )


def _read(student: Student, username: str) -> StudentRead:
    return StudentRead(id=student.id, username=username, family_phone=student.family_phone, created_at=student.created_at)


async def read_student(db: AsyncSession, account_id: int) -> StudentRead:
    """The student behind a signed-in account.

    Raises:
        StudentNotFoundError: The account is not a student's.
    """
    found = await db.execute(
        select(Student, User.username).join(User, User.id == Student.account_id).where(Student.account_id == account_id)
    )
    row = found.one_or_none()
    if row is None:
        raise StudentNotFoundError(f"account {account_id} is not a student")

    return _read(row.Student, row.username)


async def list_devices(db: AsyncSession, student_id: uuid.UUID) -> DeviceList:
    """The student's registered devices, oldest first."""
    found = await db.execute(
        select(StudentDevice).where(StudentDevice.student_id == student_id).order_by(StudentDevice.created_at)
    )

    return DeviceList(limit=MAX_DEVICES, devices=[DeviceRead.model_validate(device) for device in found.scalars()])


async def register_device(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: DeviceRegister
) -> OperationResult:
    """Register a device, up to ``MAX_DEVICES``.

    The student's row is locked while the devices are counted, so two requests at once cannot
    both take the last place.
    """

    async def work() -> DeviceRead:
        await db.execute(select(Student.id).where(Student.id == student_id).with_for_update())
        registered = await db.scalar(
            select(func.count()).select_from(StudentDevice).where(StudentDevice.student_id == student_id)
        )
        if (registered or 0) >= MAX_DEVICES:
            raise DeviceLimitReachedError(f"student {student_id} has {registered} devices")

        device = StudentDevice(student_id=student_id, name=asked.name)
        db.add(device)
        await db.flush()
        await record_event(db, LEDGER, DEVICE_REGISTERED, record_id=device.id, record_version=device.version)

        return DeviceRead.model_validate(device)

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
