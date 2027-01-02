"""What an exam or a practised question does to the plan. Opening a task completes nothing (D144, D146)."""

import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...common.events import record_event
from ..ledger import LEDGER
from .constants import JORDAN, TASK_CHANGED, TASK_DONE, DoneBy
from .models import PlanTask


async def _open_tasks(db: AsyncSession, student_id: uuid.UUID, book_id: str, first_page: int, at: datetime) -> list[PlanTask]:
    """On this lesson, there before ``at``, and not on a later day."""
    found = await db.scalars(
        select(PlanTask)
        .where(
            PlanTask.student_id == student_id,
            PlanTask.book_id == book_id,
            PlanTask.lesson_first_page == first_page,
            PlanTask.done_at.is_(None),
            PlanTask.removed_at.is_(None),
            PlanTask.created_at <= at,
            or_(PlanTask.day.is_(None), PlanTask.day <= at.astimezone(JORDAN).date()),
        )
        .order_by(PlanTask.id)
        .with_for_update()
    )

    return list(found)


async def lesson_examined(
    db: AsyncSession, student_id: uuid.UUID, book_id: str | None, first_page: int | None, at: datetime
) -> None:
    """The exam of a lesson was handed in: the tasks to study that lesson are done. One on a single question is not."""
    if book_id is None or first_page is None:
        return
    for task in await _open_tasks(db, student_id, book_id, first_page, at):
        if task.activity_id is not None:
            continue
        task.done_at, task.done_by, task.before = at, DoneBy.EVIDENCE.value, None
        task.version += 1
        await record_event(db, LEDGER, TASK_DONE, record_id=task.id, record_version=task.version)


async def lesson_practised(db: AsyncSession, student_id: uuid.UUID, book_id: str, first_page: int, at: datetime) -> None:
    """A question of the bank was answered: today's task of its lesson has begun, and no more than that."""
    today = at.astimezone(JORDAN).date()
    for task in await _open_tasks(db, student_id, book_id, first_page, at):
        if task.started_at is None and task.day == today:
            task.started_at = at
            task.version += 1
            await record_event(db, LEDGER, TASK_CHANGED, record_id=task.id, record_version=task.version)
