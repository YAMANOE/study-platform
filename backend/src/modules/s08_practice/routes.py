import uuid
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response

from ...infrastructure.dependencies import AsyncSessionDep
from ..common.bodies import route_with_body_limit
from ..common.operations import OperationIdDep
from ..s01_identity.student.routes import CurrentStudentDep
from ..s01_identity.study.access import require_study_device
from ..s04_entitlements.access import ENDED_LONG_AGO, LAST_SAVE
from ..s09_exams.access import no_exam_running, refuse_during_exam
from ..s09_exams.clock import NowDep
from ..s12_agent_ops.model.choose import chosen_model
from ..s12_agent_ops.model.port import Model
from . import correction, hints, lessons, service
from .constants import SHEET_MAX_BYTES
from .exceptions import SheetConflictError, SheetTooLargeError
from .guards import LOCKED, OWN_LESSON, ActivityQuery, BookQuery, FirstPageQuery, check_activities, check_place, own_work
from .schemas import (
    ArchivedSheetList,
    CorrectionRead,
    HintList,
    HintOpen,
    LessonWork,
    PlaceList,
    PlaceRead,
    PlaceWrite,
    PositionRead,
    PositionWrite,
    RejectedCopyRead,
    SheetClear,
    SheetCorrect,
    SheetRead,
    SheetReplaced,
    SheetRestore,
    SheetSaved,
    SheetWrite,
    SolutionsOpened,
    SolutionsRecorded,
)

UNAUTHENTICATED: dict[int | str, dict[str, Any]] = {401: {"description": "Not authenticated"}}
EXAM_RUNNING: dict[int | str, dict[str, Any]] = {409: {"description": "An exam is under way"}}
BAD_OPERATION: dict[int | str, dict[str, Any]] = {400: {"description": "Operation id missing or not a UUID"}}


def sheet_reader() -> Callable[[], Model]:
    """Asked only once there is a sheet to read. A test puts its own model in its place."""
    return chosen_model


router = APIRouter(
    tags=["Practice"], responses=UNAUTHENTICATED, route_class=route_with_body_limit(SHEET_MAX_BYTES, SheetTooLargeError)
)


@router.get(
    "/explanation-position",
    summary="Read where I stopped in an explanation",
    dependencies=[own_work("video.board_sync")],
    responses={**LOCKED, 404: {"description": "No such activity, or no position saved"}},
)
async def read_position(activity_id: ActivityQuery, caller: CurrentStudentDep, db: AsyncSessionDep) -> PositionRead:
    return await service.read_position(db, caller.student.id, activity_id)


@router.put(
    "/explanation-position",
    response_model=PositionRead,
    summary="Save where I stopped in an explanation",
    dependencies=[require_study_device()],
    responses={
        **BAD_OPERATION,
        **LOCKED,
        404: {"description": "No such activity"},
        409: {"description": "A later position is saved, or operation id reused with different content"},
    },
)
async def save_position(
    asked: PositionWrite, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """The place to return to (D228). It says nothing about what was watched or mastered."""
    standing = await check_activities(db, caller.student.id, "video.board_sync", [asked.activity_id])
    done = await service.save_position(db, caller.student.id, operation_id, asked, consented=standing.consented)
    return done.as_response()


@router.get(
    "/sheet",
    summary="Read my sheet on an activity",
    dependencies=[own_work("mathlab.draft"), no_exam_running],
    responses={**LOCKED, **EXAM_RUNNING, 404: {"description": "No such activity, or no sheet saved"}},
)
async def read_sheet(activity_id: ActivityQuery, caller: CurrentStudentDep, db: AsyncSessionDep) -> SheetRead:
    return await service.read_sheet(db, caller.student.id, activity_id)


@router.put(
    "/sheet",
    response_model=SheetSaved,
    summary="Save my sheet on an activity",
    dependencies=[require_study_device()],
    responses={
        **BAD_OPERATION,
        **LOCKED,
        404: {"description": "No such activity, or no sheet at the revision named"},
        409: {"description": "The sheet changed since it was read, or operation id reused with different content"},
        413: {"description": "Body too large"},
    },
)
async def save_sheet(
    asked: SheetWrite, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep
) -> Response:
    """Replace the whole sheet. On a conflict the refused work is kept too, and the answer says where (D109).

    While an exam runs work can still be saved, and a conflict shows nothing of the stored sheet (D278).

    When a plan ends, a sheet that was begun can still be saved, and so can the first save of one that was open.
    """
    after_end = ENDED_LONG_AGO if asked.base_revision else LAST_SAVE
    standing = await check_activities(db, caller.student.id, "mathlab.sheet", [asked.activity_id], after_end)
    try:
        done = await service.save_sheet(db, caller.student.id, operation_id, asked, consented=standing.consented)
    except SheetConflictError:
        await refuse_during_exam(db, caller.student.id, now)
        raise
    return done.as_response()


@router.post(
    "/sheet/new",
    response_model=SheetReplaced,
    summary="Archive my sheet on an activity and start a clean one",
    dependencies=[require_study_device()],
    responses={
        **BAD_OPERATION,
        **LOCKED,
        404: {"description": "No such activity"},
        409: {"description": "Operation id reused with different content"},
    },
)
async def start_new_sheet(
    asked: SheetClear, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """«حلّ لحالك» (D180). The last draft is kept apart, and nothing is deleted."""
    await check_activities(db, caller.student.id, "mathlab.sheet", [asked.activity_id])
    return (await service.start_new_sheet(db, caller.student.id, operation_id, asked)).as_response()


@router.get(
    "/sheet/archived",
    summary="List my archived sheets on an activity",
    dependencies=[own_work("mathlab.draft")],
    responses={**LOCKED, 404: {"description": "No such activity"}},
)
async def list_archived_sheets(activity_id: ActivityQuery, caller: CurrentStudentDep, db: AsyncSessionDep) -> ArchivedSheetList:
    """The last one put away comes first."""
    return await service.list_archived_sheets(db, caller.student.id, activity_id)


@router.post(
    "/sheet/restore",
    response_model=SheetReplaced,
    summary="Make an archived sheet the current one",
    dependencies=[require_study_device()],
    responses={
        **BAD_OPERATION,
        **LOCKED,
        404: {"description": "No such archived sheet of mine"},
        409: {"description": "Operation id reused with different content"},
    },
)
async def restore_sheet(
    asked: SheetRestore, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """The work now on the sheet is archived first."""
    activity_id = await service.activity_of_archived(db, caller.student.id, asked.archived_sheet_id)
    await check_activities(db, caller.student.id, "mathlab.draft", [activity_id])
    return (await service.restore_sheet(db, caller.student.id, operation_id, asked)).as_response()


@router.post(
    "/sheet/correction",
    summary="Have my saved sheet corrected",
    dependencies=[no_exam_running, require_study_device()],
    responses={
        **LOCKED,
        404: {"description": "No such activity, or no sheet saved"},
        409: {"description": "The saved sheet is at another revision, or an exam is under way"},
        422: {"description": "Nothing is written on it"},
        503: {"description": "No model that reads sheets is set up"},
    },
)
async def correct_sheet(
    asked: SheetCorrect,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    reader: Annotated[Callable[[], Model], Depends(sheet_reader)],
) -> CorrectionRead:
    """«صحّح حلّي», only when the student asks (D105, D268). Nothing is changed or recorded, so it needs no operation id."""
    await check_activities(db, caller.student.id, "mathlab.review_steps", [asked.activity_id])
    return await correction.correct_sheet(db, caller.student.id, asked, reader)


@router.get(
    "/sheet/rejected-copies/{copy_id}",
    summary="Read work a conflict refused",
    responses={**LOCKED, **EXAM_RUNNING, 404: {"description": "No such copy of mine"}},
    dependencies=[no_exam_running],
)
async def read_rejected_copy(copy_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep) -> RejectedCopyRead:
    copy = await service.read_rejected_copy(db, caller.student.id, copy_id)
    await check_activities(db, caller.student.id, "mathlab.draft", [copy.activity_id], ENDED_LONG_AGO)

    return copy


@router.get(
    "/hints",
    summary="Read the hints I opened on a question",
    dependencies=[own_work("practice.hints"), no_exam_running],
    responses={**LOCKED, 404: {"description": "No such activity"}, 409: {"description": "An exam is under way"}},
)
async def read_hints(activity_id: ActivityQuery, caller: CurrentStudentDep, db: AsyncSessionDep) -> HintList:
    """How many there are, and the text of the opened ones alone."""
    return await hints.read_hints(db, caller.student.id, activity_id)


@router.post(
    "/hints/open",
    response_model=HintList,
    summary="Open the next hint",
    dependencies=[no_exam_running, require_study_device()],
    responses={
        **BAD_OPERATION,
        **LOCKED,
        404: {"description": "No such activity, or no hints prepared for it"},
        409: {"description": "The second before the first, an exam under way, or operation id reused with different content"},
    },
)
async def open_hint(asked: HintOpen, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    """One at a time, two at most, and only when the student asks (D93, D96)."""
    await check_activities(db, caller.student.id, "practice.hints", [asked.activity_id])
    return (await hints.open_hint(db, caller.student.id, operation_id, asked)).as_response()


@router.post(
    "/solutions/opened",
    response_model=SolutionsRecorded,
    summary="Record that I had solutions shown",
    dependencies=[no_exam_running, require_study_device()],
    responses={
        **BAD_OPERATION,
        **LOCKED,
        404: {"description": "One of the questions has no solution"},
        409: {"description": "An exam under way, or operation id reused with different content"},
    },
)
async def record_solutions(
    asked: SolutionsOpened, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """Opening a solution is no proof of weakness (D100)."""
    await check_activities(db, caller.student.id, "mathlab.approved_answer", asked.activity_ids)
    return (await hints.record_solutions(db, caller.student.id, operation_id, asked)).as_response()


@router.get("/book-places", summary="List where I stopped in each book")
async def list_places(caller: CurrentStudentDep, db: AsyncSessionDep) -> PlaceList:
    """The last book read comes first. Open to every student: «موادي» is where the trial lesson is found."""
    return await lessons.list_places(db, caller.student.id)


@router.put(
    "/book-place",
    response_model=PlaceRead,
    summary="Save where I am in a book",
    dependencies=[require_study_device()],
    responses={
        **BAD_OPERATION,
        **LOCKED,
        404: {"description": "No such book, page or activity"},
        409: {"description": "Operation id reused with different content"},
    },
)
async def save_place(
    asked: PlaceWrite, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """Each book keeps its own (D54)."""
    standing = await check_place(db, caller.student.id, asked)
    done = await lessons.save_place(db, caller.student.id, operation_id, asked, consented=standing.consented)
    return done.as_response()


@router.get(
    "/lesson-work",
    summary="Read what I did in a lesson",
    dependencies=[OWN_LESSON],
    responses={**LOCKED, 404: {"description": "No such book, or no lesson that starts on this page"}},
)
async def read_lesson_work(
    book_id: BookQuery, first_page: FirstPageQuery, caller: CurrentStudentDep, db: AsyncSessionDep
) -> LessonWork:
    """For the page at the lesson's end (D120). It holds no mastery, which only corrected work can show."""
    return await lessons.read_lesson_work(db, caller.student.id, book_id, first_page)
