import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Response

from ...infrastructure.dependencies import AsyncSessionDep
from ..common.operations import OperationIdDep
from ..common.pagination import MAX_INTEGER_ID
from ..s01_identity.student.routes import CurrentStudentDep
from ..s04_entitlements.access import ENDED_LONG_AGO, require_feature
from ..s05_library.trial import is_trial_lesson
from . import results, service
from .clock import NowDep
from .schemas import (
    AnswerWrite,
    AttemptRead,
    AttemptStatus,
    ExamId,
    ExamList,
    ExamRead,
    LessonRef,
    MarkWrite,
    PresenceWrite,
    Receipt,
    ResultRead,
    StoredAnswer,
)

LOCKED: dict[int | str, dict[str, Any]] = {403: {"description": "Not in the student's plan, or no consent yet"}}
CHANGES: dict[int | str, dict[str, Any]] = {
    **LOCKED,
    400: {"description": "Operation id missing or not a UUID"},
    404: {"description": "No such attempt of mine, or nothing like this on its paper"},
    409: {"description": "Submitted, on another device, or operation id reused with different content"},
}

router = APIRouter(tags=["Exams"], responses={401: {"description": "Not authenticated"}})

ExamPath = Annotated[ExamId, Path()]


async def _one_lesson(
    book_id: Annotated[str | None, Query(alias="book", max_length=40)] = None,
    first_page: Annotated[int | None, Query(ge=1, le=MAX_INTEGER_ID)] = None,
) -> LessonRef | None:
    return LessonRef(book_id=book_id, first_page=first_page) if book_id is not None and first_page is not None else None


LessonDep = Annotated[LessonRef | None, Depends(_one_lesson)]


async def _in_trial(db: AsyncSessionDep, lesson: LessonRef | None) -> bool:
    return lesson is not None and await is_trial_lesson(db, lesson.book_id, lesson.first_page)


async def _trial_list(lesson: LessonDep, db: AsyncSessionDep) -> bool:
    return await _in_trial(db, lesson)


async def _trial_exam(exam_id: ExamPath, db: AsyncSessionDep) -> bool:
    """The lesson exam of the trial lesson comes with it (D238)."""
    return await _in_trial(db, await service.lesson_of_exam(db, exam_id))


async def _trial_attempt(attempt_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep) -> bool:
    exam_id = await service.exam_of_attempt(db, caller.student.id, attempt_id)

    return await _in_trial(db, await service.lesson_of_exam(db, exam_id))


# An attempt can only be there because the plan was, so it outlives the plan's end (D199, D200). Not consent (D246).
RUNNING = require_feature("exam.session", trial_lesson=_trial_attempt, after_end=ENDED_LONG_AGO)


@router.get(
    "",
    summary="List my exams",
    dependencies=[require_feature("exam.scopes", trial_lesson=_trial_list, after_end=ENDED_LONG_AGO)],
    responses=LOCKED,
)
async def list_exams(lesson: LessonDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> ExamList:
    """Of my grade, each with my attempt at it. With ``book`` and ``first_page``, those of one lesson."""
    return await service.list_exams(db, caller.student.id, caller.student.grade, now, lesson)


@router.get(
    "/{exam_id}",
    summary="Read about an exam before starting it",
    dependencies=[require_feature("exam.scopes", trial_lesson=_trial_exam, after_end=ENDED_LONG_AGO)],
    responses={**LOCKED, 404: {"description": "No such exam"}},
)
async def read_exam(exam_id: ExamPath, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> ExamRead:
    """Its scope, length and number of questions (D131). Reading it starts nothing."""
    return await service.read_exam(db, caller.student.id, exam_id, now)


@router.post(
    "/{exam_id}/attempts",
    status_code=201,
    summary="Start my one attempt at an exam",
    dependencies=[require_feature("exam.session", trial_lesson=_trial_exam)],
    responses={**CHANGES, 404: {"description": "No such exam"}},
)
async def start_attempt(
    exam_id: ExamPath,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> AttemptRead:
    """«ابدأ الامتحان». The answer is the paper, and the clock starts with it (D130)."""
    started = await service.start(db, caller, exam_id, operation_id, now)
    attempt_id = uuid.UUID(started.body["attempt_id"])

    return await service.read_attempt(db, caller, attempt_id, now)


@router.get(
    "/attempts/{attempt_id}",
    summary="Go on with my attempt",
    dependencies=[RUNNING],
    responses={**LOCKED, 404: {"description": "No such attempt of mine"}, 409: {"description": "On another device"}},
)
async def read_attempt(attempt_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> AttemptRead:
    """The same paper, my last confirmed answers and the time left. After submission, the receipt."""
    return await service.read_attempt(db, caller, attempt_id, now)


@router.post("/attempts/{attempt_id}/presence", summary="Say that the paper is open", dependencies=[RUNNING], responses=CHANGES)
async def be_present(
    attempt_id: uuid.UUID,
    asked: PresenceWrite,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> AttemptStatus:
    """How the server knows a lost connection from its silence, and the page its clock."""
    return await service.be_present(db, caller, attempt_id, operation_id, now, asked)


@router.put(
    "/attempts/{attempt_id}/answers",
    response_model=StoredAnswer,
    summary="Save my choice under a question",
    dependencies=[RUNNING],
    responses=CHANGES,
)
async def save_answer(
    attempt_id: uuid.UUID,
    asked: AnswerWrite,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> Response:
    """The last one saved is the answer (D133)."""
    done = await service.save_answer(db, caller, attempt_id, operation_id, now, asked)

    return done.as_response()


@router.put(
    "/attempts/{attempt_id}/marks",
    response_model=StoredAnswer,
    summary="Mark a question to come back to",
    dependencies=[RUNNING],
    responses=CHANGES,
)
async def mark_question(
    attempt_id: uuid.UUID,
    asked: MarkWrite,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> Response:
    """It says nothing about the answer (D132)."""
    done = await service.mark_question(db, caller, attempt_id, operation_id, now, asked)

    return done.as_response()


@router.post(
    "/attempts/{attempt_id}/move",
    summary="Go on with my attempt on this device",
    dependencies=[RUNNING],
    responses={**CHANGES, 403: {"description": "Study came here without the password, or not in the plan, or no consent"}},
)
async def move_attempt(
    attempt_id: uuid.UUID,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> AttemptRead:
    """The same attempt, without a second more. The other device may answer no longer (D160).

    Study has to be on this device already, moved with the password at ``POST /students/me/study-device``.
    """
    await service.move_here(db, caller, attempt_id, operation_id, now)

    return await service.read_attempt(db, caller, attempt_id, now)


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=Receipt,
    summary="Submit my attempt",
    dependencies=[RUNNING],
    responses=CHANGES,
)
async def submit_attempt(
    attempt_id: uuid.UUID,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    now: NowDep,
) -> Response:
    """«تسليم». Sent twice, or after the time ran out, it answers with the one receipt there is (D130)."""
    return (await service.submit(db, caller, attempt_id, operation_id, now)).as_response()


@router.get(
    "/attempts/{attempt_id}/result",
    summary="Read my result and the review of my answers",
    dependencies=[require_feature("exam.results", trial_lesson=_trial_attempt, after_end=ENDED_LONG_AGO)],
    responses={
        **LOCKED,
        404: {"description": "No such attempt of mine"},
        409: {"description": "Not submitted yet, or another exam is under way"},
    },
)
async def read_result(attempt_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> ResultRead:
    """Open from the submission on, and on any device (D134)."""
    return await results.read_result(db, caller.student.id, attempt_id, now)
