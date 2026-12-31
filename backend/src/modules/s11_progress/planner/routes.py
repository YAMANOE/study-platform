import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Response

from ....infrastructure.dependencies import AsyncSessionDep
from ...common.operations import OperationIdDep
from ...s01_identity.student.routes import CurrentStudentDep
from ...s01_identity.study.access import require_study_device
from ...s04_entitlements.access import ENDED_LONG_AGO, require_feature
from ...s09_exams.clock import NowDep
from .. import record
from . import rounds, tasks
from .schemas import (
    PlanApplied,
    PlanApply,
    PlanPreview,
    PlanRead,
    PlanSettings,
    PlanUndone,
    SettingsRead,
    SettingsWrite,
    Setup,
    TaskAdd,
    TaskChange,
    TaskMark,
    TaskRead,
    TaskRemoved,
    TaskVersion,
)

LOCKED: dict[int | str, dict[str, Any]] = {403: {"description": "Not in the student's plan, or no consent yet"}}
CHANGES: dict[int | str, dict[str, Any]] = {
    **LOCKED,
    400: {"description": "Operation id missing or not a UUID"},
    409: {"description": "The time is taken, it changed since, or operation id reused with different content"},
}
OF_A_TASK: dict[int | str, dict[str, Any]] = {**CHANGES, 404: {"description": "No such task of mine"}}

router = APIRouter(tags=["Plan"], responses={401: {"description": "Not authenticated"}})

# The week by hand is everybody's, and the planner begins with Plus (Student-Plans-AR.md). What the student planned stays
# theirs to read when a plan ends (D196).
OWN_WEEK = require_feature("plan.manual_week", after_end=ENDED_LONG_AGO)
BY_HAND = [require_feature("plan.manual_week"), require_study_device()]
SMART = require_feature("plan.smart")


@router.get("", summary="Read my plan of some days", dependencies=[OWN_WEEK], responses=LOCKED)
async def read_plan(first: date, last: date, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> PlanRead:
    """With what waits for a time, whatever the days."""
    # A submitted exam whose event is still on its way completes its lesson's task first.
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await tasks.read_plan(db, caller.student.id, first, last, now)


@router.post(
    "/tasks",
    response_model=TaskRead,
    status_code=201,
    summary="Add a task by hand",
    dependencies=BY_HAND,
    responses={**CHANGES, 404: {"description": "No such book, lesson, page or activity"}},
)
async def add_task(
    asked: TaskAdd, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep
) -> Response:
    """«أضف مهمة بيدك»."""
    return (await tasks.add_task(db, caller.student.id, operation_id, asked, now)).as_response()


@router.get("/tasks/{task_id}", summary="Open a task", dependencies=[OWN_WEEK], responses={**LOCKED, 404: OF_A_TASK[404]})
async def read_task(task_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> TaskRead:
    return await tasks.read_task(db, caller.student.id, task_id, now)


@router.patch(
    "/tasks/{task_id}",
    response_model=TaskRead,
    summary="Change, move or pin a task",
    dependencies=BY_HAND,
    responses=OF_A_TASK,
)
async def change_task(
    task_id: uuid.UUID,
    asked: TaskChange,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> Response:
    return (await tasks.change_task(db, caller.student.id, task_id, operation_id, asked, now)).as_response()


@router.post(
    "/tasks/{task_id}/start",
    response_model=TaskRead,
    summary="Begin a task",
    dependencies=BY_HAND,
    responses=OF_A_TASK,
)
async def start_task(
    task_id: uuid.UUID, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep
) -> Response:
    """Opened from the plan. It completes nothing."""
    return (await tasks.start_task(db, caller.student.id, task_id, operation_id, now)).as_response()


@router.post(
    "/tasks/{task_id}/done", response_model=TaskRead, summary="Tick a task, or not", dependencies=BY_HAND, responses=OF_A_TASK
)
async def mark_task(
    task_id: uuid.UUID,
    asked: TaskMark,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> Response:
    """The student's word. It says nothing about mastery."""
    return (await tasks.mark_task(db, caller.student.id, task_id, operation_id, asked, now)).as_response()


@router.post(
    "/tasks/{task_id}/remove", response_model=TaskRemoved, summary="Remove a task", dependencies=BY_HAND, responses=OF_A_TASK
)
async def remove_task(
    task_id: uuid.UUID,
    asked: TaskVersion,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> Response:
    return (await tasks.remove_task(db, caller.student.id, task_id, operation_id, asked, now)).as_response()


@router.post(
    "/tasks/{task_id}/undo",
    response_model=TaskRead,
    summary="Take my last change of a task back",
    dependencies=BY_HAND,
    responses=OF_A_TASK,
)
async def undo_task(
    task_id: uuid.UUID,
    asked: TaskVersion,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> Response:
    """Also of a task just removed."""
    return (await tasks.undo_task(db, caller.student.id, task_id, operation_id, asked, now)).as_response()


@router.get("/setup", summary="Read my times and what can be planned", dependencies=[OWN_WEEK], responses=LOCKED)
async def read_setup(caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> Setup:
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await rounds.read_setup(db, caller.student.id, caller.student.grade, now)


@router.put("/settings", response_model=SettingsRead, summary="Save my times", dependencies=BY_HAND, responses=CHANGES)
async def save_settings(
    asked: SettingsWrite, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep
) -> Response:
    """Free and protected hours, limits and exams. No task moves."""
    student = caller.student

    return (await rounds.save_settings(db, student.id, student.grade, operation_id, asked, now)).as_response()


@router.post("/preview", summary="Try a plan", dependencies=[SMART], responses=LOCKED)
async def preview_plan(asked: PlanSettings, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> PlanPreview:
    """«جرّب قبل ما تعتمد». Changes nothing."""
    return await rounds.preview(db, caller.student.id, caller.student.grade, asked, now)


@router.post(
    "/apply",
    response_model=PlanApplied,
    summary="Apply the plan I saw",
    dependencies=[SMART, require_study_device()],
    responses=CHANGES,
)
async def apply_plan(
    asked: PlanApply, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep
) -> Response:
    student = caller.student

    return (await rounds.apply(db, student.id, student.grade, operation_id, asked, now)).as_response()


@router.post(
    "/undo",
    response_model=PlanUndone,
    summary="Take the last plan back",
    dependencies=[SMART, require_study_device()],
    responses=CHANGES,
)
async def undo_plan(operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> Response:
    return (await rounds.undo(db, caller.student.id, operation_id, now)).as_response()
