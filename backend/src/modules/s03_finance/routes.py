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
from ..s01_identity.student.identity import NamedDep
from ..s01_identity.student.permissions import StudentPermission
from ..s01_identity.student.routes import CurrentStudentDep
from . import batches, service
from .constants import TRANSFER_REF_MAX_LENGTH, CodeState
from .permissions import ActivationCodePermission
from .schemas import (
    BatchMade,
    BatchMake,
    BatchPage,
    BatchRead,
    CodeIssue,
    CodeIssued,
    CodePage,
    CodeRead,
    CodeRevoke,
    CodeUse,
    CodeUsed,
)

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
    dependencies=[require_permissions(ActivationCodePermission.ISSUE, StudentPermission.IDENTITY)],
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
    named: NamedDep,
    search: Annotated[
        str | None,
        Query(
            max_length=TRANSFER_REF_MAX_LENGTH,
            description="A whole transfer reference or, for those who may see it, a whole username",
        ),
    ] = None,
    state: Annotated[CodeState | None, Query()] = None,
    batch: Annotated[uuid.UUID | None, Query(description="The codes of one batch")] = None,
    before: Annotated[uuid.UUID | None, Query(description="`next_before` of the page before")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_ITEMS_PER_PAGE, description="Rows in the page")] = 25,
) -> CodePage:
    return await service.list_codes(db, limit=limit, named=named, before=before, search=search, state=state, batch_id=batch)


@router.post(
    "/use",
    status_code=201,
    response_model=CodeUsed,
    summary="Open my plan with a code",
    responses={
        **BAD_OPERATION,
        403: {"description": "No consent yet: the code stays unused"},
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
    named: NamedDep,
    db: AsyncSessionDep,
) -> Response:
    return (await service.revoke(db, principal.user_id, code_id, operation_id, asked, named=named)).as_response()


@router.post(
    "/batches",
    status_code=201,
    response_model=BatchMade,
    summary="Make a batch of codes for paper",
    responses={**BAD_OPERATION, 409: {"description": "Too many today, or operation id reused with different content"}},
    dependencies=[require_permissions(ActivationCodePermission.BATCH)],
)
async def make_batch(
    asked: BatchMake, operation_id: OperationIdDep, principal: CurrentPrincipalDep, db: AsyncSessionDep
) -> Response:
    """The whole codes are in this answer and nowhere else. If it is lost, stop the batch and make another."""
    return (await batches.make(db, principal.user_id, operation_id, asked)).as_response()


@router.get(
    "/batches",
    summary="List batches, the newest first",
    dependencies=[require_permissions(ActivationCodePermission.READ)],
)
async def list_batches(
    db: AsyncSessionDep,
    before: Annotated[uuid.UUID | None, Query(description="`next_before` of the page before")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_ITEMS_PER_PAGE, description="Rows in the page")] = 25,
) -> BatchPage:
    return await batches.list_batches(db, limit=limit, before=before)


@router.post(
    "/batches/{batch_id}/activate",
    response_model=BatchRead,
    summary="Put a batch to use",
    responses={**BAD_OPERATION, 404: {"description": "No such batch"}, 409: {"description": "Activated or stopped before"}},
    dependencies=[require_permissions(ActivationCodePermission.BATCH)],
)
async def activate_batch(
    batch_id: uuid.UUID, operation_id: OperationIdDep, principal: CurrentPrincipalDep, db: AsyncSessionDep
) -> Response:
    """Before this its codes open nothing, so paper lost on the way is worth nothing."""
    return (await batches.activate(db, principal.user_id, batch_id, operation_id)).as_response()


@router.post(
    "/batches/{batch_id}/stop",
    response_model=BatchRead,
    summary="Stop every unused code of a batch",
    responses={**BAD_OPERATION, 404: {"description": "No such batch"}, 409: {"description": "Stopped before"}},
    dependencies=[require_permissions(ActivationCodePermission.BATCH)],
)
async def stop_batch(
    batch_id: uuid.UUID,
    asked: CodeRevoke,
    operation_id: OperationIdDep,
    principal: CurrentPrincipalDep,
    db: AsyncSessionDep,
) -> Response:
    return (await batches.stop(db, principal.user_id, batch_id, operation_id, asked)).as_response()
