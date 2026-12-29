"""Recording a proven fault of the platform (D130). Whoever proves it calls this: no agent decides it alone (D216).

A fault stops the clock of every attempt for its whole length and takes nothing from the student's allowance. While one
is open, no attempt runs out of time. An attempt that had been handed in already is not opened again: the report counts
those, for a person to look at.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from .constants import FAULT_RECORDED
from .exceptions import FaultError
from .ledger import LEDGER
from .models import Attempt, PlatformFault, Submission
from .service import IN_PROGRESS


@dataclass(frozen=True)
class FaultReport:
    fault_id: uuid.UUID
    running: int
    """Attempts whose clock it stops."""
    ran_out: int
    """Attempts whose time ended in it and were handed in. They are not opened again."""


async def open_fault(db: AsyncSession, started_at: datetime, reason: str, by: str, now: datetime) -> FaultReport:
    """The platform has failed since ``started_at`` and is not back yet.

    Raises:
        FaultError: One is open already, or it is to start in the future.
    """
    if started_at > now:
        raise FaultError("a fault cannot start in the future")
    await _one_at_a_time(db)
    if await _open(db) is not None:
        raise FaultError("a fault is open already: close it first")

    return await _record(db, PlatformFault(uuid.uuid4(), started_at, None, reason, by, now))


async def close_fault(db: AsyncSession, ended_at: datetime, now: datetime) -> FaultReport:
    """The open fault is over: every clock it stopped runs again from ``ended_at``.

    Raises:
        FaultError: None is open, or it is to end before it began or in the future.
    """
    await _one_at_a_time(db)
    fault = await _open(db)
    if fault is None:
        raise FaultError("no fault is open")
    if not fault.started_at < ended_at <= now:
        raise FaultError("a fault ends after it began, and not in the future")
    fault.ended_at = ended_at

    return await _record(db, fault, version=2)


async def record_fault(
    db: AsyncSession, started_at: datetime, ended_at: datetime, reason: str, by: str, now: datetime
) -> FaultReport:
    """A fault that is over already. Recording the same time twice makes it good once.

    Raises:
        FaultError: It is to end before it began or in the future.
    """
    if not started_at < ended_at <= now:
        raise FaultError("a fault ends after it began, and not in the future")

    return await _record(db, PlatformFault(uuid.uuid4(), started_at, ended_at, reason, by, now))


async def _one_at_a_time(db: AsyncSession) -> None:
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("s09_exams.faults"))))


async def _open(db: AsyncSession) -> PlatformFault | None:
    found: PlatformFault | None = await db.scalar(
        select(PlatformFault).where(PlatformFault.ended_at.is_(None)).execution_options(populate_existing=True)
    )
    return found


async def _record(db: AsyncSession, fault: PlatformFault, version: int = 1) -> FaultReport:
    db.add(fault)
    await db.flush()
    await record_event(db, LEDGER, FAULT_RECORDED, record_id=fault.id, record_version=version)
    until = fault.ended_at or fault.recorded_at
    running = await db.scalar(
        select(func.count()).select_from(Attempt).where(Attempt.state == IN_PROGRESS, Attempt.started_at < until)
    )
    ran_out = await db.scalar(
        select(func.count())
        .select_from(Submission)
        .where(Submission.submitted_by == "time", Submission.submitted_at > fault.started_at, Submission.submitted_at <= until)
    )
    await db.commit()

    return FaultReport(fault.id, running or 0, ran_out or 0)
