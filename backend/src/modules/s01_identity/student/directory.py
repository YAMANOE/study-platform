"""Students as staff look them up: pages of them, and the devices of one.

There is no search by phone: brothers and sisters share one, and it must not lead to their accounts (D157).
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, Select, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from ..study.models import ActiveStudy
from ..user.models import User
from .models import Student, StudentDevice


@dataclass(frozen=True)
class DirectoryLine:
    id: uuid.UUID
    username: str
    name: str
    grade: int
    track: str | None
    created_at: datetime
    device_count: int
    last_activity_at: datetime | None


@dataclass(frozen=True)
class DeviceLine:
    name: str
    created_at: datetime
    last_activity_at: datetime
    studying: bool
    """Whether study is on this device now (D160)."""


async def find_students(
    db: AsyncSession,
    *,
    limit: int,
    before: uuid.UUID | None = None,
    username: str | None = None,
    grade: int | None = None,
    among: Select[tuple[uuid.UUID]] | None = None,
    outside: Select[tuple[uuid.UUID]] | None = None,
) -> list[DirectoryLine]:
    """Students with an open account, the newest first, after ``before``, the last one of the page already read.

    ``username`` is how the name starts. ``among`` and ``outside`` are another module's answer to which students: a query
    for their ids, which runs inside this one.
    """
    wanted: list[ColumnElement[bool]] = [User.is_deleted.is_(False)]
    if username:
        wanted.append(User.username.startswith(username, autoescape=True))
    if grade is not None:
        wanted.append(Student.grade == grade)
    if among is not None:
        wanted.append(Student.id.in_(among))
    if outside is not None:
        wanted.append(Student.id.not_in(outside))
    if before is not None:
        last = select(Student.created_at, Student.id).where(Student.id == before)
        wanted.append(tuple_(Student.created_at, Student.id) < last.scalar_subquery())

    page = (
        await db.execute(
            select(Student.id, Student.grade, Student.track, Student.created_at, User.username, User.name)
            .join(User, User.id == Student.account_id)
            .where(*wanted)
            .order_by(Student.created_at.desc(), Student.id.desc())
            .limit(limit)
        )
    ).all()
    devices = {
        student_id: (count, last)
        for student_id, count, last in await db.execute(
            select(StudentDevice.student_id, func.count(), func.max(StudentDevice.last_activity_at))
            .where(StudentDevice.student_id.in_([row.id for row in page]))
            .group_by(StudentDevice.student_id)
        )
    }

    return [
        DirectoryLine(
            id=row.id,
            username=row.username,
            name=row.name,
            grade=row.grade,
            track=row.track,
            created_at=row.created_at,
            device_count=devices.get(row.id, (0, None))[0],
            last_activity_at=devices.get(row.id, (0, None))[1],
        )
        for row in page
    ]


async def devices_of(db: AsyncSession, student_id: uuid.UUID) -> list[DeviceLine]:
    """The student's registered devices, the one used last first. Only the student may remove one (D160)."""
    active = await db.scalar(select(ActiveStudy.device_id).where(ActiveStudy.student_id == student_id))
    found = await db.scalars(
        select(StudentDevice).where(StudentDevice.student_id == student_id).order_by(StudentDevice.last_activity_at.desc())
    )

    return [
        DeviceLine(
            name=device.name,
            created_at=device.created_at,
            last_activity_at=device.last_activity_at,
            studying=device.id == active,
        )
        for device in found
    ]


async def student_named(db: AsyncSession, username: str) -> uuid.UUID | None:
    """The student with an open account who signs in with this name."""
    found: uuid.UUID | None = await db.scalar(
        select(Student.id)
        .join(User, User.id == Student.account_id)
        .where(User.username == username, User.is_deleted.is_(False))
    )

    return found


async def usernames_of_students(db: AsyncSession, student_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
    found = await db.execute(
        select(Student.id, User.username).join(User, User.id == Student.account_id).where(Student.id.in_(student_ids))
    )

    return dict(found.tuples().all())


async def names_of_accounts(db: AsyncSession, account_ids: Collection[int]) -> dict[int, str]:
    """The names staff go by, closed accounts included: what they did stays theirs (D151)."""
    found = await db.execute(select(User.id, User.name).where(User.id.in_(account_ids)))

    return dict(found.tuples().all())
