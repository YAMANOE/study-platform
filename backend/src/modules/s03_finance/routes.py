import uuid
from typing import Annotated, Any

from crudauth.ratelimit import KeyBy, RateLimit
from fastapi import APIRouter, Depends, Query, Response

from ...infrastructure.auth.authorization import require_permissions
from ...infrastructure.auth.deps import CurrentPrincipalDep
from ...infrastructure.auth.setup import auth
from ...infrastructure.dependencies import AsyncSessionDep
from ..common.operations import OperationIdDep
from ..common.pagination import MAX_ITEMS_PER_PAGE
from ..s01_identity.student.routes import CurrentStudentDep
from . import service
from .constants import TRANSFER_REF_MAX_LENGTH, CodeState
from .permissions import ActivationCodePermission
from .schemas import CodeIssue, CodeIssued, CodePage, CodeRead, CodeRevoke, CodeUse, CodeUsed

BAD_OPERATION: dict[int | str, dict[str, Any]] = {400: {"description": "Operation id missing or not a UUID"}}

router = APIRouter(
    tags=["Activation codes"],
    responses={401: {"description": "Not authenticated"}, 403: {"description": "Without the permission"}},
)

CODES_TYPED = "activation_code_typed"
CODES_TYPED_PER_STUDENT = RateLimit(20, 3600)
"""80 bits are not guessed in any number of tries: this only keeps the noise down."""


@router.post(
    "",
    status_code=201,
    response_model=CodeIssued,
    summary="Issue the code of a matched transfer",
    responses={
        **BAD_OPERATION,
        404: {"description": "No student has this username"},
        409: {"description": "The transfer has a code, or operation id reused with different content"},
    },
    dependencies=[require_permissions(ActivationCodePermission.ISSUE)],
)
async def issue_code(
    asked: CodeIssue, operation_id: OperationIdDep, principal: CurrentPrincipalDep, db: AsyncSessionDep
) -> Response:
    """The whole code is in this answer and nowhere else. The same operation id gives the same code again."""
    return (await service.issue(db, principal.user_id, operation_id, asked)).as_response()


@router.get(
    "",
    summary="List activation codes, the newest first",
    dependencies=[require_permissions(ActivationCodePermission.READ)],
)
async def list_codes(
    db: AsyncSessionDep,
    search: Annotated[
        str | None, Query(max_length=TRANSFER_REF_MAX_LENGTH, description="A whole username or transfer reference")
    ] = None,
    state: Annotated[CodeState | None, Query()] = None,
    before: Annotated[uuid.UUID | None, Query(description="`next_before` of the page before")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_ITEMS_PER_PAGE, description="Rows in the page")] = 25,
) -> CodePage:
    return await service.list_codes(db, limit=limit, before=before, search=search, state=state)


@router.post(
    "/use",
    status_code=201,
    response_model=CodeUsed,
    summary="Open my plan with a code",
    responses={
        **BAD_OPERATION,
        404: {"description": "Not a code of this account"},
        409: {"description": "Used before, too old, or operation id reused with different content"},
        429: {"description": "Too many tries"},
    },
    dependencies=[Depends(auth.rate_limit(CODES_TYPED, CODES_TYPED_PER_STUDENT, key=KeyBy.USER))],
)
async def use_code(asked: CodeUse, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    """It starts now, or when the plan the student already has ends."""
    return (await service.use(db, caller.student.id, operation_id, asked)).as_response()


@router.post(
    "/{code_id}/revoke",
    response_model=CodeRead,
    summary="Stop a code nobody used",
    responses={
        **BAD_OPERATION,
        404: {"description": "No such code"},
        409: {"description": "Used or revoked before, or operation id reused with different content"},
    },
    dependencies=[require_permissions(ActivationCodePermission.REVOKE)],
)
async def revoke_code(
    code_id: uuid.UUID,
    asked: CodeRevoke,
    operation_id: OperationIdDep,
    principal: CurrentPrincipalDep,
    db: AsyncSessionDep,
) -> Response:
    return (await service.revoke(db, principal.user_id, code_id, operation_id, asked)).as_response()
