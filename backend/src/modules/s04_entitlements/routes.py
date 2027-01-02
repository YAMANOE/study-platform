import uuid
from typing import Any

from fastapi import APIRouter, Response

from ...infrastructure.auth.authorization import require_permissions
from ...infrastructure.auth.deps import CurrentPrincipalDep
from ...infrastructure.dependencies import AsyncSessionDep
from ..common.operations import OperationIdDep
from ..s01_identity.student.routes import CurrentStudentDep
from . import service
from .my_plan import read_my_plan
from .permissions import EntitlementPermission
from .schemas import EntitlementGrant, EntitlementHistory, EntitlementRead, EntitlementRevoke, MyPlan, PlanCatalogue

UNAUTHENTICATED: dict[int | str, dict[str, Any]] = {401: {"description": "Not authenticated"}}
STAFF_ONLY: dict[int | str, dict[str, Any]] = {**UNAUTHENTICATED, 403: {"description": "Without the permission"}}
BAD_OPERATION: dict[int | str, dict[str, Any]] = {400: {"description": "Operation id missing or not a UUID"}}

router = APIRouter(tags=["Entitlements"])


@router.get("/plans", summary="List the plans and their features")
async def list_plans() -> PlanCatalogue:
    """Open to anyone. Without prices, because none is decided (D245)."""
    return service.read_catalogue()


@router.get("/me", summary="Read my plan and what it opens", responses=UNAUTHENTICATED)
async def read_mine(caller: CurrentStudentDep, db: AsyncSessionDep) -> MyPlan:
    return await read_my_plan(db, caller.student.id)


@router.post(
    "/grants",
    status_code=201,
    response_model=EntitlementRead,
    summary="Give a student a plan",
    responses={
        **STAFF_ONLY,
        **BAD_OPERATION,
        404: {"description": "No such student"},
        409: {"description": "The student has a plan in this period, or operation id reused with different content"},
    },
    dependencies=[require_permissions(EntitlementPermission.GRANT)],
)
async def grant(
    asked: EntitlementGrant, operation_id: OperationIdDep, principal: CurrentPrincipalDep, db: AsyncSessionDep
) -> Response:
    """An administrative grant. Nothing is sold and no price is involved (D245)."""
    return (await service.grant(db, principal.user_id, operation_id, asked)).as_response()


@router.post(
    "/grants/{entitlement_id}/revoke",
    response_model=EntitlementRead,
    summary="Revoke a plan",
    responses={
        **STAFF_ONLY,
        **BAD_OPERATION,
        404: {"description": "No such entitlement"},
        409: {"description": "Revoked before or ended, or operation id reused with different content"},
    },
    dependencies=[require_permissions(EntitlementPermission.REVOKE)],
)
async def revoke(
    entitlement_id: uuid.UUID,
    asked: EntitlementRevoke,
    operation_id: OperationIdDep,
    principal: CurrentPrincipalDep,
    db: AsyncSessionDep,
) -> Response:
    """It stops at once. The record stays, with who revoked it and why."""
    return (await service.revoke(db, principal.user_id, entitlement_id, operation_id, asked)).as_response()


@router.get(
    "/students/{student_id}",
    summary="Read a student's entitlements, past ones too",
    responses={**STAFF_ONLY, 404: {"description": "No such student"}},
    dependencies=[require_permissions(EntitlementPermission.READ)],
)
async def read_history(student_id: uuid.UUID, db: AsyncSessionDep) -> EntitlementHistory:
    return await service.read_history(db, student_id)
