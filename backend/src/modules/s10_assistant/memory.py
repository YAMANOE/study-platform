"""What the assistant remembers between sessions (D136): a few choices from closed lists, by subject, and nothing said."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s05_library.service import list_books
from ..s08_practice.lessons import list_places
from ..s12_agent_ops.service import JORDAN
from .constants import MEMORY_CHANGED
from .exceptions import SubjectNotFoundError
from .ledger import LEDGER
from .models import Preference
from .schemas import EVERY_SUBJECT, Done, MemoryRead, PreferenceForget, PreferenceRead, PreferenceWrite, RememberedPlace


def _end_of_day(now: datetime) -> datetime:
    local = now.astimezone(JORDAN)

    return (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


async def subjects_of(db: AsyncSession, grade: int) -> list[str]:
    return list(dict.fromkeys(book.title for book in (await list_books(db)).books if book.grade == grade))


async def keep(db: AsyncSession, student_id: uuid.UUID, asked: PreferenceWrite, source: str) -> None:
    """Remember one choice in the caller's transaction. A passing one lasts to the end of the day in Jordan."""
    now = datetime.now(UTC)
    written = insert(Preference).values(
        student_id=student_id,
        subject=asked.subject,
        key=asked.key,
        lasting=asked.lasting,
        value=asked.value,
        source=source,
        set_at=now,
        until=None if asked.lasting else _end_of_day(now),
    )
    await db.execute(
        written.on_conflict_do_update(
            index_elements=["student_id", "subject", "key", "lasting"],
            set_={name: written.excluded[name] for name in ("value", "source", "set_at", "until")},
        )
    )
    await record_event(db, LEDGER, MEMORY_CHANGED, record_id=student_id, record_version=1)


async def drop(
    db: AsyncSession, student_id: uuid.UUID, *, subject: str | None = None, key: str | None = None, value: str | None = None
) -> bool:
    """Delete what matches in the caller's transaction. Whether there was anything."""
    wanted = delete(Preference).where(Preference.student_id == student_id)
    for column, given in ((Preference.subject, subject), (Preference.key, key), (Preference.value, value)):
        if given is not None:
            wanted = wanted.where(column == given)
    found = (await db.execute(wanted.returning(Preference.key))).first() is not None
    if found:
        await record_event(db, LEDGER, MEMORY_CHANGED, record_id=student_id, record_version=1)

    return found


async def used_in(db: AsyncSession, student_id: uuid.UUID, subject: str) -> dict[str, str]:
    """The choices that hold for an answer now: a passing one before a lasting one, the subject's before everyone's."""
    now = datetime.now(UTC)
    found = await db.scalars(
        select(Preference).where(Preference.student_id == student_id, Preference.subject.in_([subject, EVERY_SUBJECT]))
    )
    standing = [row for row in found if row.until is None or row.until > now]
    standing.sort(key=lambda row: (row.lasting, row.subject == EVERY_SUBJECT))
    chosen: dict[str, str] = {}
    for row in standing:
        chosen.setdefault(row.key, row.value)

    return chosen


async def read(db: AsyncSession, student_id: uuid.UUID) -> MemoryRead:
    now = datetime.now(UTC)
    found = await db.scalars(
        select(Preference).where(Preference.student_id == student_id).order_by(Preference.subject, Preference.key)
    )

    return MemoryRead(
        preferences=[
            PreferenceRead.model_validate(row, from_attributes=True) for row in found if row.until is None or row.until > now
        ],
        places=[
            RememberedPlace.model_validate(place, from_attributes=True) for place in (await list_places(db, student_id)).places
        ],
    )


async def write(
    db: AsyncSession, student_id: uuid.UUID, grade: int, operation_id: uuid.UUID, asked: PreferenceWrite
) -> OperationResult:
    """
    Raises:
        SubjectNotFoundError: The student's grade has no such subject.
    """

    async def work() -> Done:
        if asked.subject != EVERY_SUBJECT and asked.subject not in await subjects_of(db, grade):
            raise SubjectNotFoundError("no such subject")
        await keep(db, student_id, asked, "settings")
        return Done(changed=True)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="assistant.memory.write",
        body=asked,
        status_code=200,
        work=work,
    )


async def forget(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: PreferenceForget) -> OperationResult:
    """Everything remembered, or what a subject and a key name. The student's work and marks are other modules'."""

    async def work() -> Done:
        return Done(changed=await drop(db, student_id, subject=asked.subject, key=asked.key))

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="assistant.memory.forget",
        body=asked,
        status_code=200,
        work=work,
    )


async def sweep(db: AsyncSession, student_id: uuid.UUID) -> None:
    """Delete the student's passing choices whose day is over, in the caller's transaction."""
    await db.execute(delete(Preference).where(Preference.student_id == student_id, Preference.until <= datetime.now(UTC)))
