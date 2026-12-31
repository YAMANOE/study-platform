"""Leave to call a model, and the record of each call: the least of D164 and D245 the assistant cannot run without."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.config.settings import settings
from ...infrastructure.logging.config import generate_correlation_id, get_correlation_id
from ..common.events import record_event
from .exceptions import ModelLimitError, ModelUnavailableError
from .ledger import LEDGER
from .model.port import Usage
from .models import ModelCall, TaskControl

ASSISTANT = "assistant.reply"
CALL_SETTLED = "ModelCallSettled"
TASK_STOPPED = "TaskStopped"
TASK_RESUMED = "TaskResumed"

JORDAN = ZoneInfo("Asia/Amman")
ABANDONED = timedelta(minutes=5)
"""A call still open after this belongs to a program that died. It counts as money and not as an answer."""
NEAR_LIMIT_PERCENT = 80

DAY_USED = "وصلت حدّ أسئلة المساعد لليوم. يرجع بكرا، والكتاب والفيديو والتدريب متاحة."
MONTH_USED = "انتهت حصتك من المساعد لهذا الشهر. بقية مزايا باقتك متاحة."
EVERYONE_USED = "المساعد متوقف لباقي اليوم. الكتاب والفيديو والتدريب متاحة."


@dataclass(frozen=True)
class Standing:
    replies_today: int
    replies_per_day: int
    month_micros: int
    month_limit_micros: int | None
    day_begins: datetime
    next_day: datetime
    next_month: datetime

    @property
    def near_limit(self) -> bool:
        by_count = self.replies_today * 100 >= self.replies_per_day * NEAR_LIMIT_PERCENT
        by_cost = (
            self.month_limit_micros is not None and self.month_micros * 100 >= self.month_limit_micros * NEAR_LIMIT_PERCENT
        )

        return by_count or by_cost


_COST = func.coalesce(func.sum(func.coalesce(ModelCall.cost_micros, ModelCall.estimated_micros)), 0)


async def _cost(db: AsyncSession, *where: ColumnElement[bool]) -> int:
    return int(await db.scalar(select(_COST).where(*where)) or 0)


async def standing_of(db: AsyncSession, student_id: uuid.UUID, now: datetime) -> Standing:
    """What the student used of the assistant today and this month, in Jordan's days."""
    local = now.astimezone(JORDAN)
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    theirs = (ModelCall.task == ASSISTANT, ModelCall.student_id == student_id)
    replies = await db.scalar(
        select(func.count(func.distinct(ModelCall.operation_id))).where(
            *theirs,
            ModelCall.started_at >= day,
            or_(
                ModelCall.state == "succeeded",
                # An answer our own check stopped was written and paid for: asking for one again and again is use too.
                ModelCall.error.startswith("refused_"),
                (ModelCall.state == "started") & (ModelCall.started_at > now - ABANDONED),
            ),
        )
    )
    limit = settings.ASSISTANT_USD_PER_STUDENT_MONTH

    return Standing(
        replies_today=replies or 0,
        replies_per_day=settings.ASSISTANT_REPLIES_PER_DAY,
        month_micros=await _cost(db, *theirs, ModelCall.started_at >= month),
        month_limit_micros=round(limit * 1_000_000) if limit > 0 else None,
        day_begins=day,
        next_day=day + timedelta(days=1),
        next_month=(month + timedelta(days=32)).replace(day=1),
    )


async def is_stopped(db: AsyncSession, task: str) -> bool:
    return bool(await db.scalar(select(TaskControl.stopped).where(TaskControl.task == task)))


async def open_call(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, *, adapter: str, model: str, estimated_micros: int
) -> uuid.UUID:
    """Leave for one call, written down before it is made, in the caller's transaction.

    Callers wait for each other until that transaction ends, so many at once cannot pass a ceiling together.

    Raises:
        ModelUnavailableError: The owners stopped the assistant.
        ModelLimitError: The student's day or month is used up, or everyone's day is.
    """
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"s12:{ASSISTANT}", 0))))
    if await is_stopped(db, ASSISTANT):
        raise ModelUnavailableError("the owners stopped the task")

    now = datetime.now(UTC)
    standing = await standing_of(db, student_id, now)
    if standing.replies_today >= standing.replies_per_day:
        raise ModelLimitError("student_day", DAY_USED, standing.next_day)
    if standing.month_limit_micros is not None and standing.month_micros + estimated_micros > standing.month_limit_micros:
        raise ModelLimitError("student_month", MONTH_USED, standing.next_month)
    spent = await _cost(db, ModelCall.task == ASSISTANT, ModelCall.started_at >= standing.day_begins)
    if spent + estimated_micros > settings.ASSISTANT_USD_PER_DAY * 1_000_000:
        raise ModelLimitError("everyone_day", EVERYONE_USED, standing.next_day)

    call = ModelCall(
        task=ASSISTANT,
        student_id=student_id,
        operation_id=operation_id,
        adapter=adapter,
        model=model,
        trace_id=get_correlation_id() or generate_correlation_id(),
        started_at=now,
        estimated_micros=estimated_micros,
    )
    db.add(call)
    await db.flush()

    return call.id


async def close_call(
    db: AsyncSession,
    call_id: uuid.UUID,
    *,
    usage: Usage | None,
    cost_micros: int | None,
    first_text_at: datetime | None = None,
    error: str | None = None,
) -> None:
    """Write down how the call ended, in the caller's transaction. A failed one may still have cost something."""
    call = await db.get_one(ModelCall, call_id, with_for_update=True, populate_existing=True)
    if call.state != "started":
        return
    call.state = "failed" if error else "succeeded"
    call.error = error
    call.first_text_at = first_text_at
    call.ended_at = datetime.now(UTC)
    if usage is not None:
        call.input_tokens, call.output_tokens = usage.input_tokens, usage.output_tokens
    call.cost_micros = cost_micros
    await db.flush()
    await record_event(db, LEDGER, CALL_SETTLED, record_id=call.id, record_version=1)


async def switch(db: AsyncSession, account_id: int, *, stopped: bool, reason: str) -> None:
    """Stop the assistant for everyone, or let it run again, and commit. Who may is the caller's check."""
    row = await db.get(TaskControl, ASSISTANT, with_for_update=True, populate_existing=True)
    now = datetime.now(UTC)
    if row is None:
        row = TaskControl(task=ASSISTANT, stopped=stopped, reason=reason, changed_by=account_id, changed_at=now)
        db.add(row)
    else:
        row.stopped, row.reason, row.changed_by, row.changed_at = stopped, reason, account_id, now
        row.version += 1
    await db.flush()
    await record_event(db, LEDGER, TASK_STOPPED if stopped else TASK_RESUMED, record_id=ASSISTANT, record_version=row.version)
    await db.commit()
