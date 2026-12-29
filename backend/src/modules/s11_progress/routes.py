import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response

from ...infrastructure.dependencies import AsyncSessionDep
from ..common.operations import OperationIdDep
from ..common.pagination import MAX_INTEGER_ID
from ..s01_identity.student.routes import CurrentStudentDep
from ..s01_identity.study.access import require_study_device
from ..s04_entitlements.access import ENDED_LONG_AGO, require_feature
from ..s09_exams.access import no_exam_running
from ..s09_exams.clock import NowDep
from . import mistakes, readiness, record
from .schemas import CardState, MistakeDetail, MistakeList, MistakeRead, NoteWrite, ProgressRecord, ReadinessBoard

LOCKED: dict[int | str, dict[str, Any]] = {403: {"description": "Not in the student's plan, or no consent yet"}}
NOTEBOOK: dict[int | str, dict[str, Any]] = {
    **LOCKED,
    404: {"description": "No such mistake of mine"},
    409: {"description": "An exam is under way, or operation id reused with different content"},
}
CHANGES: dict[int | str, dict[str, Any]] = {**NOTEBOOK, 400: {"description": "Operation id missing or not a UUID"}}

router = APIRouter(tags=["Progress"], responses={401: {"description": "Not authenticated"}})

# What the student did stays theirs to read when a plan ends (D196).
OWN_RECORD = require_feature("progress.record", after_end=ENDED_LONG_AGO)
OWN_MASTERY = require_feature("progress.mastery", after_end=ENDED_LONG_AGO)
MASTERY = require_feature("progress.mastery")


async def _one_lesson(
    book_id: Annotated[str | None, Query(alias="book", max_length=40)] = None,
    first_page: Annotated[int | None, Query(ge=1, le=MAX_INTEGER_ID)] = None,
) -> tuple[str, int] | None:
    return (book_id, first_page) if book_id is not None and first_page is not None else None


LessonDep = Annotated[tuple[str, int] | None, Depends(_one_lesson)]
SubjectQuery = Annotated[str, Query(max_length=200)]


@router.get("/record", summary="Read what I answered right and wrong", dependencies=[OWN_RECORD], responses=LOCKED)
async def read_record(caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> ProgressRecord:
    """By subject, exam, idea and lesson. Counts of what happened, and no judgement of mastery."""
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await record.read_record(db, caller.student.id)


@router.get("/readiness", summary="Read how I stand in each idea", dependencies=[OWN_MASTERY], responses=LOCKED)
async def read_readiness(
    subject: SubjectQuery, lesson: LessonDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep
) -> ReadinessBoard:
    """«جاهزيتي للامتحان». Without categories until the owner chooses how mastery is judged."""
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await readiness.read_board(db, caller.student.id, subject, caller.student.grade, lesson)


@router.get("/mistakes", summary="List my mistakes", dependencies=[OWN_MASTERY, no_exam_running], responses=NOTEBOOK)
async def list_mistakes(
    lesson: LessonDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
    subject: Annotated[str | None, Query(max_length=200)] = None,
    unit: Annotated[str | None, Query(max_length=40)] = None,
    state: CardState | None = None,
) -> MistakeList:
    """«دفتر أخطائي». Closed while an exam runs (D141)."""
    await record.catch_up(db, caller.student.id, caller.student.grade, now)

    return await mistakes.list_mistakes(db, caller.student.id, subject=subject, unit=unit, lesson=lesson, state=state)


@router.get("/mistakes/{card_id}", summary="Open a mistake", dependencies=[OWN_MASTERY, no_exam_running], responses=NOTEBOOK)
async def read_mistake(card_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> MistakeDetail:
    """The question as it was, my answer, the right one and the solution. Reading them moves no card."""
    return await mistakes.read_mistake(db, caller.student.id, card_id, now)


@router.put(
    "/mistakes/{card_id}/note",
    response_model=MistakeRead,
    summary="Write my note on a mistake",
    dependencies=[MASTERY, no_exam_running, require_study_device()],
    responses=CHANGES,
)
async def save_note(
    card_id: uuid.UUID, asked: NoteWrite, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    return (await mistakes.save_note(db, caller.student.id, card_id, operation_id, asked)).as_response()


@router.post(
    "/mistakes/{card_id}/restore",
    response_model=MistakeRead,
    summary="Take a mistake back for review",
    dependencies=[MASTERY, no_exam_running, require_study_device()],
    responses=CHANGES,
)
async def restore_mistake(
    card_id: uuid.UUID, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep
) -> Response:
    """From «راجعتها». Its note and dates stay."""
    return (await mistakes.restore(db, caller.student.id, card_id, operation_id, now)).as_response()
