"""«مهام الأسبوع»: the plan's tasks by day, as the plan itself reads them."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..planner.constants import State
from ..planner.schemas import TaskRead
from ..planner.tasks import read_plan
from .days import Days
from .schemas import TaskCount, TaskDay, TaskDayDetail, TaskDetail, TasksOfDays


def _count(tasks: Sequence[TaskRead]) -> TaskCount:
    done = [task for task in tasks if task.state is State.DONE]

    return TaskCount(
        planned=len(tasks),
        done=len(done),
        planned_minutes=sum(task.minutes for task in tasks),
        done_minutes=sum(task.minutes for task in done),
    )


async def read_detail(db: AsyncSession, student_id: uuid.UUID, days: Days, moment: datetime) -> TaskDetail:
    plan = await read_plan(db, student_id, days.first, days.last, moment)
    by_day: dict[object, list[TaskRead]] = {}
    for task in plan.tasks:
        by_day.setdefault(task.day, []).append(task)

    return TaskDetail(
        today=plan.today,
        first=days.first,
        last=days.last,
        **_count(plan.tasks).model_dump(),
        days=[]
        if plan.empty
        else [TaskDayDetail(day=day, **_count(by_day.get(day, [])).model_dump(), tasks=by_day.get(day, [])) for day in days],
    )


def on_home(detail: TaskDetail) -> tuple[list[TaskRead], TasksOfDays | None]:
    """Today's tasks, and the days without their tasks."""
    if not detail.days:
        return [], None
    [today] = [one.tasks for one in detail.days if one.day == detail.today]
    counted = detail.model_dump(include=set(TasksOfDays.model_fields) - {"days"})
    days = [TaskDay(**one.model_dump(include=set(TaskDay.model_fields))) for one in detail.days]

    return today, TasksOfDays(**counted, days=days)
