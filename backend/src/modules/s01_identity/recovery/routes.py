import uuid
from typing import Annotated, Any

from crudauth.ratelimit import KeyBy, RateLimit
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ....infrastructure.auth.authorization import require_permissions
from ....infrastructure.auth.browser import remember_after_new_password
from ....infrastructure.auth.deps import CurrentPrincipalDep
from ....infrastructure.auth.setup import auth
from ....infrastructure.dependencies import AsyncSessionDep
from ...common.operations import OperationIdDep, OperationResult
from ...common.pagination import ItemsPerPageDep, PageDep
from ..student.identity import NamedDep
from ..student.routes import CurrentStudentDep, count_password_attempt
from . import service
from .constants import RequestState
from .permissions import RecoveryPermission
from .schemas import (
    CodeIssued,
    CodeReplace,
    CodeStatus,
    CodeUse,
    Recovered,
    RequestAsk,
    RequestAsked,
    RequestComplete,
    RequestDecide,
    RequestList,
    RequestRead,
    RequestStatus,
    RequestToken,
)

Descriptions = dict[int | str, dict[str, Any]]
BAD_OPERATION: Descriptions = {400: {"description": "Operation id missing or not a UUID"}}
TOO_MANY: Descriptions = {429: {"description": "Too many attempts"}}
STAFF_ONLY: Descriptions = {
    401: {"description": "Not authenticated"},
    403: {"description": "Without the permission, or referred to an owner"},
}

student_router = APIRouter(tags=["Account recovery"], responses={401: {"description": "Not authenticated"}})
"""The signed-in student's own code."""

router = APIRouter(tags=["Account recovery"])
"""For someone who cannot sign in, and for the person who checks their request."""

# A school is one address with many students behind it. The code is 80 bits, so this only keeps the noise down.
_attempts = Depends(auth.rate_limit("account_recovery", RateLimit(30, 3600), key=KeyBy.IP))
_requests = Depends(auth.rate_limit("account_recovery_request", RateLimit(10, 3600), key=KeyBy.IP))


async def _recovered(db: AsyncSession, request: Request, done: OperationResult) -> Response:
    answer = done.as_response()
    if not done.replayed:
        await remember_after_new_password(db, request, answer, done.body["username"])

    return answer


@student_router.get("", summary="Read whether I have a recovery code")
async def read_code_status(caller: CurrentStudentDep, db: AsyncSessionDep) -> CodeStatus:
    return await service.read_code_status(db, caller.student.id)


@student_router.post(
    "",
    status_code=201,
    response_model=CodeIssued,
    summary="Take a recovery code, or replace mine",
    responses={
        **BAD_OPERATION,
        **TOO_MANY,
        403: {"description": "Password incorrect"},
        409: {"description": "Operation id reused with different content"},
    },
    dependencies=[Depends(count_password_attempt)],
)
async def replace_code(
    asked: CodeReplace, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """Shown once, here. The one before stops working at once (D159)."""
    return (await service.replace_code(db, caller.student.id, caller.account_id, operation_id, asked)).as_response()


@router.post(
    "/code",
    response_model=Recovered,
    summary="Set a new password with a recovery code",
    responses={
        **BAD_OPERATION,
        **TOO_MANY,
        403: {"description": "The username and the code do not belong together"},
        409: {"description": "Operation id reused with different content"},
    },
    dependencies=[_attempts],
)
async def recover_with_code(asked: CodeUse, operation_id: OperationIdDep, request: Request, db: AsyncSessionDep) -> Response:
    """Ends every session of this account, and signs nobody in."""
    return await _recovered(db, request, await service.recover_with_code(db, operation_id, asked))


@router.post(
    "/requests",
    status_code=201,
    response_model=RequestAsked,
    summary="Ask a person to check whose account it is",
    responses={**BAD_OPERATION, **TOO_MANY, 409: {"description": "Operation id reused with different content"}},
    dependencies=[_requests],
)
async def ask(asked: RequestAsk, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    """For someone who lost the password and the code, or forgot the username. It changes no account."""
    return (await service.ask(db, operation_id, asked)).as_response()


@router.post("/requests/open", summary="Read where my request stands", responses={404: {"description": "No such request"}})
async def follow(asked: RequestToken, db: AsyncSessionDep) -> RequestStatus:
    """A ``POST``, so the token stays out of addresses and logs. It changes nothing."""
    return await service.follow(db, asked)


@router.post(
    "/requests/complete",
    response_model=Recovered,
    summary="Set a new password with an approved request",
    responses={
        **BAD_OPERATION,
        **TOO_MANY,
        404: {"description": "No such request"},
        409: {"description": "Not approved, used, too late, or operation id reused with different content"},
    },
    dependencies=[_attempts],
)
async def complete(asked: RequestComplete, operation_id: OperationIdDep, request: Request, db: AsyncSessionDep) -> Response:
    """Ends every session of this account, and signs nobody in."""
    return await _recovered(db, request, await service.complete(db, operation_id, asked))


@router.get(
    "/requests",
    summary="List requests to recover an account",
    responses=STAFF_ONLY,
    dependencies=[require_permissions(RecoveryPermission.READ)],
)
async def list_requests(
    db: AsyncSessionDep,
    named: NamedDep,
    state: Annotated[RequestState, Query()] = RequestState.OPEN,
    page: PageDep = 1,
    items_per_page: ItemsPerPageDep = 10,
) -> RequestList:
    return await service.list_requests(db, state, items_per_page, (page - 1) * items_per_page, named=named)


@router.post(
    "/requests/{request_id}/decide",
    response_model=RequestRead,
    summary="Approve, refuse or refer a request",
    responses={
        **STAFF_ONLY,
        **BAD_OPERATION,
        404: {"description": "No such request, or no such student account"},
        409: {"description": "Decided before, another is approved, or operation id reused with different content"},
        422: {"description": "The evidence is not enough"},
    },
    dependencies=[require_permissions(RecoveryPermission.READ, RecoveryPermission.DECIDE)],
)
async def decide(
    request_id: uuid.UUID,
    asked: RequestDecide,
    operation_id: OperationIdDep,
    principal: CurrentPrincipalDep,
    db: AsyncSessionDep,
) -> Response:
    """Only the owners read the username and the texts people typed (D277).

    Never ask for a password, a recovery code or a whole card number (D165)."""
    done = await service.decide(db, principal.user_id, principal.is_superuser, request_id, operation_id, asked)

    return done.as_response()
