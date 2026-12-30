from typing import Any

from fastapi import APIRouter, Depends, Response

from ....infrastructure.dependencies import AsyncSessionDep
from ...common.operations import OperationIdDep
from ..student.routes import CurrentStudentDep
from . import service
from .limits import count_a_code_sent, count_a_code_tried
from .schemas import CodeAsk, CodeConfirm, CodeSent, ContactState

REFUSED: dict[int | str, dict[str, Any]] = {
    400: {"description": "Operation id missing or not a UUID"},
    401: {"description": "Not authenticated"},
    429: {"description": "Too soon, or too many"},
}

student_router = APIRouter(tags=["Contact confirmation"], responses=REFUSED)


@student_router.post(
    "/code",
    response_model=CodeSent,
    summary="Send a code to my unconfirmed number or email",
    responses={409: {"description": "Confirmed before, or operation id reused"}, 503: {"description": "Channel unavailable"}},
    dependencies=[Depends(count_a_code_sent)],
)
async def send_code(asked: CodeAsk, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    return (await service.send_code(db, caller.student.id, operation_id, asked)).as_response()


@student_router.post(
    "/confirm",
    response_model=ContactState,
    summary="Confirm my number or email with the code",
    responses={
        403: {"description": "Wrong code"},
        409: {"description": "Code expired, used or guessed at too often, or the address is taken"},
    },
    dependencies=[Depends(count_a_code_tried)],
)
async def confirm(asked: CodeConfirm, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    return (await service.confirm(db, caller.student.id, operation_id, asked)).as_response()
