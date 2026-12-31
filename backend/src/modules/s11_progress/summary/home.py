"""«لوحتي» in one answer."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..planner.tasks import Now
from . import books, exams, practice, week
from .days import Days
from .schemas import StudentHome


async def read_home(db: AsyncSession, student_id: uuid.UUID, grade: int, moment: datetime) -> StudentHome:
    today = Now.at(moment).day
    shelf, stopped = await books.on_home(db, student_id, grade)
    today_tasks, tasks = week.on_home(await week.read_detail(db, student_id, Days.ending(today, 7), moment))
    handed_in, more = await exams.on_home(db, student_id)

    return StudentHome(
        today=today,
        stopped=stopped,
        today_tasks=today_tasks,
        tasks=tasks,
        practice=await practice.on_home(db, student_id, today),
        books=shelf,
        exams=handed_in,
        more_exams=more,
    )
