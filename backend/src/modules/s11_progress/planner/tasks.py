"""The student's tasks: read, add, move, pin, tick, remove, and take the last change back."""

import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import false, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from ...common.events import record_event
from ...common.exceptions import ValidationError
from ...common.operations import OperationResult, run_once
from ...s05_library.exceptions import ActivityNotFoundError
from ...s05_library.explanation import start_of_activity
from ...s05_library.schemas import BookRead
from ...s05_library.service import list_books, list_pages, name_pages, require_lesson, require_page
from ..ledger import LEDGER
from ..record import Lessons
from .constants import (
    FURTHEST,
    JORDAN,
    MAX_DAYS_READ,
    MAX_OPEN_TASKS,
    TASK_ADDED,
    TASK_CHANGED,
    TASK_DONE,
    TASK_REMOVED,
    DoneBy,
    Origin,
    Reason,
    State,
)
from .exceptions import (
    NothingToUndoError,
    TaskChangedError,
    TaskDoneError,
    TaskNotFoundError,
    TimePastError,
    TimeTakenError,
    TooManyTasksError,
)
from .models import PlanRound, PlanSetting, PlanTask
from .schedule import weekday
from .schemas import (
    Place,
    PlanRead,
    PlanSettings,
    ProtectedOn,
    Stood,
    TaskAdd,
    TaskChange,
    TaskMark,
    TaskRead,
    TaskRemoved,
    TaskVersion,
    When,
)

UNDONE = (
    "book_id",
    "page",
    "last_page",
    "lesson_first_page",
    "activity_id",
    "day",
    "start_minute",
    "minutes",
    "pinned",
    "moved_from_day",
    "moved_from_start",
    "done_at",
    "done_by",
    "removed_at",
)
"""What «تراجع» brings back. Not ``started_at``: what was done stays done, whatever the times do (D143)."""


class DaysError(ValidationError):
    public_detail = f"Ask for at most {MAX_DAYS_READ} days, the first one first."
    code = "plan_days"


class TooFarError(ValidationError):
    public_detail = "A task is planned within a year."
    code = "plan_too_far"


@dataclass(frozen=True)
class Now:
    """The moment on the student's wall."""

    day: date
    minute: int

    @classmethod
    def at(cls, moment: datetime) -> "Now":
        local = moment.astimezone(JORDAN)
        return cls(local.date(), local.hour * 60 + local.minute)


def state_of(task: PlanTask, now: Now) -> State:
    if task.done_at is not None:
        return State.DONE
    if task.day is not None:
        over = task.start_minute is not None and task.started_at is None and task.start_minute + task.minutes <= now.minute
        if task.day < now.day or (task.day == now.day and over):
            return State.MISSED

    return State.STARTED if task.started_at is not None else State.PLANNED


async def lock_plan(db: AsyncSession, student_id: uuid.UUID) -> None:
    """One change of a student's plan at a time, until the commit: two that arrive together never take one hour."""
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"s11_progress.plan:{student_id}", 0))))


async def change(
    db: AsyncSession,
    student_id: uuid.UUID,
    operation_id: uuid.UUID,
    action: str,
    body: BaseModel,
    work: Callable[[], Awaitable[BaseModel]],
    status_code: int = 200,
) -> OperationResult:
    async def locked() -> BaseModel:
        await lock_plan(db, student_id)
        return await work()

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action=action,
        body=body,
        status_code=status_code,
        work=locked,
    )


async def stored_settings(db: AsyncSession, student_id: uuid.UUID) -> tuple[int, PlanSettings | None]:
    row = await db.get(PlanSetting, student_id, populate_existing=True)

    return (row.version, PlanSettings.model_validate(row.content)) if row is not None else (0, None)


def protected_on(settings: PlanSettings | None, day: date) -> list[ProtectedOn]:
    return [
        ProtectedOn(day=day, start_minute=one.start_minute, end_minute=one.end_minute, label=one.label, subject=one.subject)
        for one in (settings.protected if settings else [])
        if one.day == day or one.weekday == weekday(day)
    ]


# --- reading ------------------------------------------------------------------------------------------------------


class Shown:
    """Tasks as the student reads them, with the names the library gives."""

    def __init__(self, db: AsyncSession, now: Now) -> None:
        self._db, self._now = db, now
        self.lessons = Lessons(db)
        self._books: dict[str, BookRead] | None = None

    async def books(self) -> dict[str, BookRead]:
        if self._books is None:
            self._books = {book.id: book for book in (await list_books(self._db)).books}
        return self._books

    async def read(self, tasks: Sequence[PlanTask]) -> list[TaskRead]:
        """A task whose book left the library is not shown: there is nothing to open."""
        if not tasks:
            return []
        books = await self.books()
        names = await name_pages(self._db, {(one.book_id, one.page) for one in tasks})

        return [
            TaskRead(
                id=task.id,
                version=task.version,
                subject=book.title,
                book_id=task.book_id,
                book_kind=book.kind,
                lesson=await self.lessons.starting_on(
                    task.book_id if task.lesson_first_page is not None else None, task.lesson_first_page
                ),
                page=task.page,
                printed_page_number=name.printed_page_number
                if (name := names.get((task.book_id, task.page))) is not None
                else None,
                last_page=task.last_page,
                activity_id=task.activity_id,
                day=task.day,
                start_minute=task.start_minute,
                minutes=task.minutes,
                pinned=task.pinned,
                origin=Origin(task.origin),
                reason=Reason(task.reason) if task.reason else None,
                state=state_of(task, self._now),
                done_by=DoneBy(task.done_by) if task.done_by else None,
                moved_from=Stood(day=task.moved_from_day, start_minute=task.moved_from_start)
                if task.moved_from_day is not None
                else None,
                can_undo=task.before is not None,
            )
            for task in tasks
            if (book := books.get(task.book_id)) is not None
        ]

    async def one(self, task: PlanTask) -> TaskRead:
        found = await self.read([task])
        if not found:
            raise TaskNotFoundError(f"the book of task {task.id} is gone")
        return found[0]


async def read_plan(db: AsyncSession, student_id: uuid.UUID, first: date, last: date, moment: datetime) -> PlanRead:
    """
    Raises:
        DaysError: The days are too many, or the wrong way round.
    """
    if not 0 <= (last - first).days < MAX_DAYS_READ:
        raise DaysError("days")
    now = Now.at(moment)
    mine = select(PlanTask).where(PlanTask.student_id == student_id, PlanTask.removed_at.is_(None))
    in_order = (PlanTask.day, PlanTask.start_minute.asc().nulls_last(), PlanTask.created_at, PlanTask.page, PlanTask.id)
    tasks = (await db.scalars(mine.where(PlanTask.day.between(first, last)).order_by(*in_order))).all()
    waiting = (
        await db.scalars(
            mine.where(
                PlanTask.done_at.is_(None),
                or_(PlanTask.day.is_(None), (PlanTask.day < now.day) & (PlanTask.day < first)),
            ).order_by(*in_order)
        )
    ).all()
    _, settings = await stored_settings(db, student_id)
    days = [first + timedelta(days=index) for index in range((last - first).days + 1)]
    shown = Shown(db, now)
    ever = await db.scalar(select(PlanTask.id).where(PlanTask.student_id == student_id).limit(1))

    return PlanRead(
        today=now.day,
        minute=now.minute,
        tasks=await shown.read(tasks),
        waiting=await shown.read(waiting),
        protected=[one for day in days for one in protected_on(settings, day)],
        exams=[one for one in (settings.exams if settings else []) if first <= one.day <= last],
        daily_limit_minutes=settings.daily_limit_minutes if settings else None,
        empty=ever is None,
        last_plan=await last_round(db, student_id),
    )


async def last_round(db: AsyncSession, student_id: uuid.UUID) -> uuid.UUID | None:
    """The newest plan of the planner, unless it was taken back."""
    newest = await db.scalar(
        select(PlanRound)
        .where(PlanRound.student_id == student_id)
        .order_by(PlanRound.applied_at.desc(), PlanRound.id)
        .limit(1)
        .execution_options(populate_existing=True)
    )

    return newest.id if newest is not None and newest.undone_at is None else None


async def _find(db: AsyncSession, student_id: uuid.UUID, task_id: uuid.UUID, *, removed: bool = False) -> PlanTask:
    task = await db.get(PlanTask, task_id, populate_existing=True)
    if task is None or task.student_id != student_id or (task.removed_at is not None and not removed):
        raise TaskNotFoundError(f"no task {task_id}")

    return task


async def read_task(db: AsyncSession, student_id: uuid.UUID, task_id: uuid.UUID, moment: datetime) -> TaskRead:
    """
    Raises:
        TaskNotFoundError: The student has no such task.
    """
    return await Shown(db, Now.at(moment)).one(await _find(db, student_id, task_id))


# --- the rules of a change ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Opened:
    page: int
    last_page: int
    lesson_first_page: int | None
    activity_id: str | None


async def _open(db: AsyncSession, place: Place) -> Opened:
    """The sheets the task opens at and ends on.

    Raises:
        BookNotFoundError, LessonNotFoundError, PageNotPreparedError, ActivityNotFoundError: Nothing is there.
    """
    lessons = Lessons(db)
    if place.activity_id is not None:
        activity_id = await start_of_activity(db, place.activity_id)
        book_id, sheet, _ = activity_id.split("/", 2)
        if book_id != place.book_id:
            raise ActivityNotFoundError(f"{activity_id} is not in {place.book_id}")
        page = int(sheet[1:])
        around = await lessons.around(book_id, page)
        return Opened(page, page, around.first_page if around else None, activity_id)
    if place.page is not None:
        await require_page(db, place.book_id, place.page)
        around = await lessons.around(place.book_id, place.page)
        return Opened(place.page, place.page, around.first_page if around else None, None)

    assert place.first_page is not None
    lesson = await require_lesson(db, place.book_id, place.first_page)
    prepared = [one.page for one in (await list_pages(db, place.book_id)).pages]
    pages = [page for page in prepared if lesson.first_page <= page <= lesson.last_page]

    return Opened(pages[0], pages[-1], lesson.first_page, None)


async def _require_free(
    db: AsyncSession, student_id: uuid.UUID, when: When, minutes: int, now: Now, *, but: uuid.UUID | None, moved: bool = True
) -> None:
    """
    Raises:
        TimePastError, TooFarError, TimeTakenError: Why nothing can be put there.
    """
    if when.day is None:
        return
    if moved and when.day - now.day > FURTHEST:
        raise TooFarError(f"{when.day}")
    start = when.start_minute
    if moved and (when.day < now.day or (when.day == now.day and start is not None and start < now.minute)):
        raise TimePastError
    if start is None:
        return
    if start + minutes > 24 * 60:
        raise OverMidnightError("over midnight")

    beside = await db.scalar(
        select(PlanTask)
        .where(
            PlanTask.student_id == student_id,
            PlanTask.removed_at.is_(None),
            PlanTask.day == when.day,
            PlanTask.start_minute < start + minutes,
            PlanTask.start_minute + PlanTask.minutes > start,
            or_(true() if but is None else false(), PlanTask.id != but),
        )
        .order_by(PlanTask.start_minute)
        .limit(1)
    )
    if beside is not None and beside.start_minute is not None:
        book = {one.id: one for one in (await list_books(db)).books}.get(beside.book_id)
        raise TimeTakenError(book.title if book else "مهمة أخرى", beside.start_minute + beside.minutes, beside.id)
    _, settings = await stored_settings(db, student_id)
    for one in protected_on(settings, when.day):
        if one.start_minute < start + minutes and start < one.end_minute:
            raise TimeTakenError(one.label, one.end_minute)


class OverMidnightError(ValidationError):
    public_detail = "A task ends on the day it begins."
    code = "plan_over_midnight"


def _json(value: Any) -> Any:
    return value.isoformat() if isinstance(value, date | datetime) else value


def _remember(task: PlanTask) -> None:
    task.before = {name: _json(getattr(task, name)) for name in UNDONE}


def _bring_back(task: PlanTask) -> None:
    assert task.before is not None
    for name, value in task.before.items():
        if value is not None and name in ("done_at", "removed_at"):
            value = datetime.fromisoformat(value)
        elif value is not None and name in ("day", "moved_from_day"):
            value = date.fromisoformat(value)
        setattr(task, name, value)
    task.before = None


async def _keep(db: AsyncSession, task: PlanTask, event: str) -> None:
    task.version += 1
    await db.flush()
    await record_event(db, LEDGER, event, record_id=task.id, record_version=task.version)


async def _at_version(
    db: AsyncSession, student_id: uuid.UUID, task_id: uuid.UUID, version: int, now: Now, *, removed: bool = False
) -> PlanTask:
    task = await _find(db, student_id, task_id, removed=removed)
    if task.version != version:
        raise TaskChangedError((await Shown(db, now).one(task)).model_dump(mode="json"))

    return task


# --- changing -----------------------------------------------------------------------------------------------------


class _Of(BaseModel):
    """What the operation id remembers: the task is part of what was asked."""

    task_id: uuid.UUID
    asked: dict[str, Any]


def _asked(task_id: uuid.UUID, asked: BaseModel) -> _Of:
    return _Of(task_id=task_id, asked=asked.model_dump(mode="json", exclude_unset=True))


async def add_task(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: TaskAdd, moment: datetime
) -> OperationResult:
    """«أضف مهمة بيدك».

    Raises:
        BookNotFoundError, LessonNotFoundError, PageNotPreparedError, ActivityNotFoundError: Nothing is there to open.
        TimePastError, TooFarError, OverMidnightError, TimeTakenError, TooManyTasksError: It cannot stand there.
    """
    now = Now.at(moment)

    async def work() -> TaskRead:
        count = await db.scalar(
            select(func.count()).where(
                PlanTask.student_id == student_id, PlanTask.removed_at.is_(None), PlanTask.done_at.is_(None)
            )
        )
        if (count or 0) >= MAX_OPEN_TASKS:
            raise TooManyTasksError
        opened = await _open(db, asked.place)
        await _require_free(db, student_id, asked, asked.minutes, now, but=None)
        task = PlanTask(
            id=uuid.uuid4(),
            student_id=student_id,
            origin=Origin.STUDENT.value,
            book_id=asked.place.book_id,
            **vars(opened),
            day=asked.day,
            start_minute=asked.start_minute,
            minutes=asked.minutes,
            created_at=moment,
        )
        db.add(task)
        await db.flush()
        await record_event(db, LEDGER, TASK_ADDED, record_id=task.id, record_version=task.version)

        return await Shown(db, now).one(task)

    return await change(db, student_id, operation_id, "plan.task.add", asked, work, 201)


async def change_task(
    db: AsyncSession,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    operation_id: uuid.UUID,
    asked: TaskChange,
    moment: datetime,
) -> OperationResult:
    """Another place, time or length, or pinned. A pinned one can be moved: the pin is against the planner (D143).

    Raises:
        TaskNotFoundError, TaskChangedError, TaskDoneError: Not this task, or not now.
        And what ``add_task`` raises.
    """
    now = Now.at(moment)

    async def work() -> TaskRead:
        task = await _at_version(db, student_id, task_id, asked.version, now)
        if task.done_at is not None:
            raise TaskDoneError
        when = asked.when or When(day=task.day, start_minute=task.start_minute)
        minutes = asked.minutes or task.minutes
        moved = (when.day, when.start_minute) != (task.day, task.start_minute)
        if moved or minutes != task.minutes:
            await _require_free(db, student_id, when, minutes, now, but=task.id, moved=moved)
        opened = await _open(db, asked.place) if asked.place is not None else None

        _remember(task)
        if moved:
            task.moved_from_day, task.moved_from_start = task.day, task.start_minute
            task.day, task.start_minute = when.day, when.start_minute
        if opened is not None and asked.place is not None:
            task.book_id = asked.place.book_id
            for name, value in vars(opened).items():
                setattr(task, name, value)
        task.minutes = minutes
        # A task without an hour has nothing to pin.
        task.pinned = (task.pinned if asked.pinned is None else asked.pinned) and task.start_minute is not None
        await _keep(db, task, TASK_CHANGED)

        return await Shown(db, now).one(task)

    return await change(db, student_id, operation_id, "plan.task.change", _asked(task_id, asked), work)


async def start_task(
    db: AsyncSession, student_id: uuid.UUID, task_id: uuid.UUID, operation_id: uuid.UUID, moment: datetime
) -> OperationResult:
    """The student opened it from the plan. Begun, and nothing more (D144).

    Raises:
        TaskNotFoundError: The student has no such task.
    """
    now = Now.at(moment)

    async def work() -> TaskRead:
        task = await _find(db, student_id, task_id)
        if task.started_at is None and task.done_at is None:
            task.started_at = moment
            await _keep(db, task, TASK_CHANGED)

        return await Shown(db, now).one(task)

    return await change(db, student_id, operation_id, "plan.task.start", _Of(task_id=task_id, asked={}), work)


async def mark_task(
    db: AsyncSession,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    operation_id: uuid.UUID,
    asked: TaskMark,
    moment: datetime,
) -> OperationResult:
    """The student's own tick, or its taking back. What an exam proved stays.

    Raises:
        TaskNotFoundError, TaskChangedError: Not this task, or not now.
    """
    now = Now.at(moment)

    async def work() -> TaskRead:
        task = await _at_version(db, student_id, task_id, asked.version, now)
        if asked.done == (task.done_at is not None) or task.done_by == DoneBy.EVIDENCE.value:
            return await Shown(db, now).one(task)
        _remember(task)
        task.done_at = moment if asked.done else None
        task.done_by = DoneBy.STUDENT.value if asked.done else None
        await _keep(db, task, TASK_DONE if asked.done else TASK_CHANGED)

        return await Shown(db, now).one(task)

    return await change(db, student_id, operation_id, "plan.task.mark", _asked(task_id, asked), work)


async def remove_task(
    db: AsyncSession,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    operation_id: uuid.UUID,
    asked: TaskVersion,
    moment: datetime,
) -> OperationResult:
    """
    Raises:
        TaskNotFoundError, TaskChangedError: Not this task, or not now.
    """

    async def work() -> TaskRemoved:
        task = await _at_version(db, student_id, task_id, asked.version, Now.at(moment))
        _remember(task)
        task.removed_at = moment
        await _keep(db, task, TASK_REMOVED)

        return TaskRemoved(id=task.id, version=task.version)

    return await change(db, student_id, operation_id, "plan.task.remove", _asked(task_id, asked), work)


async def undo_task(
    db: AsyncSession,
    student_id: uuid.UUID,
    task_id: uuid.UUID,
    operation_id: uuid.UUID,
    asked: TaskVersion,
    moment: datetime,
) -> OperationResult:
    """«تراجع»: the task as it was before the student's last change, also at an hour that has passed since.

    Raises:
        TaskNotFoundError, TaskChangedError, NothingToUndoError: Not this task, or not now.
        TimeTakenError: Something else stands there by now.
    """
    now = Now.at(moment)

    async def work() -> TaskRead:
        task = await _at_version(db, student_id, task_id, asked.version, now, removed=True)
        if task.before is None:
            raise NothingToUndoError
        _bring_back(task)
        await db.flush()
        stands = When(day=task.day, start_minute=task.start_minute)
        await _require_free(db, student_id, stands, task.minutes, now, but=task.id, moved=False)
        await _keep(db, task, TASK_CHANGED)

        return await Shown(db, now).one(task)

    return await change(db, student_id, operation_id, "plan.task.undo", _asked(task_id, asked), work)
