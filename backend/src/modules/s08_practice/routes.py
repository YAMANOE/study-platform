import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from ...infrastructure.dependencies import AsyncSessionDep
from ..common.bodies import route_with_body_limit
from ..common.operations import OperationIdDep
from ..s01_identity.student.routes import CurrentStudentDep
from . import service
from .constants import SHEET_MAX_BYTES
from .exceptions import SheetTooLargeError
from .schemas import (
    ActivityId,
    ArchivedSheetList,
    PositionRead,
    PositionWrite,
    RejectedCopyRead,
    SheetClear,
    SheetRead,
    SheetReplaced,
    SheetRestore,
    SheetSaved,
    SheetWrite,
)

UNAUTHENTICATED: dict[int | str, dict[str, Any]] = {401: {"description": "Not authenticated"}}
BAD_OPERATION: dict[int | str, dict[str, Any]] = {400: {"description": "Operation id missing or not a UUID"}}

router = APIRouter(
    tags=["Practice"], responses=UNAUTHENTICATED, route_class=route_with_body_limit(SHEET_MAX_BYTES, SheetTooLargeError)
)

ActivityQuery = Annotated[ActivityId, Query(alias="activity", description="Id of an example or a question on a page")]


@router.get(
    "/explanation-position",
    summary="Read where I stopped in an explanation",
    responses={404: {"description": "No such activity, or no position saved"}},
)
async def read_position(activity_id: ActivityQuery, caller: CurrentStudentDep, db: AsyncSessionDep) -> PositionRead:
    return await service.read_position(db, caller.student.id, activity_id)


@router.put(
    "/explanation-position",
    response_model=PositionRead,
    summary="Save where I stopped in an explanation",
    responses={
        **BAD_OPERATION,
        404: {"description": "No such activity"},
        409: {"description": "A later position is saved, or operation id reused with different content"},
    },
)
async def save_position(
    asked: PositionWrite, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """The place to return to (D228). It says nothing about what was watched or mastered."""
    return (await service.save_position(db, caller.student.id, operation_id, asked)).as_response()


@router.get(
    "/sheet",
    summary="Read my sheet on an activity",
    responses={404: {"description": "No such activity, or no sheet saved"}},
)
async def read_sheet(activity_id: ActivityQuery, caller: CurrentStudentDep, db: AsyncSessionDep) -> SheetRead:
    return await service.read_sheet(db, caller.student.id, activity_id)


@router.put(
    "/sheet",
    response_model=SheetSaved,
    summary="Save my sheet on an activity",
    responses={
        **BAD_OPERATION,
        404: {"description": "No such activity, or no sheet at the revision named"},
        409: {"description": "The sheet changed since it was read, or operation id reused with different content"},
        413: {"description": "Body too large"},
    },
)
async def save_sheet(
    asked: SheetWrite, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """Replace the whole sheet. On a conflict the refused work is kept too, and the answer says where (D109)."""
    return (await service.save_sheet(db, caller.student.id, operation_id, asked)).as_response()


@router.post(
    "/sheet/new",
    response_model=SheetReplaced,
    summary="Archive my sheet on an activity and start a clean one",
    responses={
        **BAD_OPERATION,
        404: {"description": "No such activity"},
        409: {"description": "Operation id reused with different content"},
    },
)
async def start_new_sheet(
    asked: SheetClear, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """«حلّ لحالك» (D180). The last draft is kept apart, and nothing is deleted."""
    return (await service.start_new_sheet(db, caller.student.id, operation_id, asked)).as_response()


@router.get(
    "/sheet/archived",
    summary="List my archived sheets on an activity",
    responses={404: {"description": "No such activity"}},
)
async def list_archived_sheets(activity_id: ActivityQuery, caller: CurrentStudentDep, db: AsyncSessionDep) -> ArchivedSheetList:
    """The last one put away comes first."""
    return await service.list_archived_sheets(db, caller.student.id, activity_id)


@router.post(
    "/sheet/restore",
    response_model=SheetReplaced,
    summary="Make an archived sheet the current one",
    responses={
        **BAD_OPERATION,
        404: {"description": "No such archived sheet of mine"},
        409: {"description": "Operation id reused with different content"},
    },
)
async def restore_sheet(
    asked: SheetRestore, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """The work now on the sheet is archived first."""
    return (await service.restore_sheet(db, caller.student.id, operation_id, asked)).as_response()


@router.get(
    "/sheet/rejected-copies/{copy_id}",
    summary="Read work a conflict refused",
    responses={404: {"description": "No such copy of mine"}},
)
async def read_rejected_copy(copy_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep) -> RejectedCopyRead:
    return await service.read_rejected_copy(db, caller.student.id, copy_id)
