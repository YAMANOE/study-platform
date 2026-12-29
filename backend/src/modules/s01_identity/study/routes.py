from typing import Any

from fastapi import APIRouter, Request, Response

from ....infrastructure.auth.deps import SessionPrincipalDep
from ....infrastructure.dependencies import AsyncSessionDep
from ...common.operations import OperationIdDep
from ..student.routes import CurrentStudentDep, count_password_attempt
from . import service
from .access import study_session
from .schemas import StudyMoveHere, StudyRead

UNAUTHENTICATED: dict[int | str, dict[str, Any]] = {401: {"description": "Not authenticated"}}

router = APIRouter(tags=["Study device"], responses=UNAUTHENTICATED)


@router.get("", summary="Read which device I study on")
async def read_study_device(caller: CurrentStudentDep, db: AsyncSessionDep) -> StudyRead:
    """Reading it takes no place."""
    return await service.read_state(db, study_session(caller))


@router.post(
    "",
    response_model=StudyRead,
    summary="Move my study to this device",
    responses={
        400: {"description": "Operation id missing or not a UUID"},
        403: {"description": "Password incorrect, or needed and not sent"},
        409: {"description": "Moved meanwhile, no place for this device, or operation id reused with different content"},
        429: {"description": "Too many attempts at the password"},
    },
)
async def move_study_here(
    asked: StudyMoveHere,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    principal: SessionPrincipalDep,
    request: Request,
    response: Response,
    db: AsyncSessionDep,
) -> Response:
    """The other device stops at once, and what it saved is here. What it had not saved stays on its screen."""
    if asked.password is not None:
        await count_password_attempt(request, response, principal)

    return (await service.move_here(db, study_session(caller), operation_id, asked)).as_response()
