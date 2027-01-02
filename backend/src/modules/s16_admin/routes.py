import uuid
from typing import Annotated, Any

from crudauth.exceptions import ForbiddenException
from crudauth.utils import is_cross_site
from fastapi import APIRouter, Query, Request, Response

from ...infrastructure.auth.admin_door import open_admin_session, wait_for_the_second_step
from ...infrastructure.auth.authorization import load_permissions, require_permissions
from ...infrastructure.auth.browser import check_password
from ...infrastructure.auth.deps import CurrentPermissionsDep, CurrentPrincipalDep, CurrentUserDep, OAuth2FormDep
from ...infrastructure.auth.setup import auth
from ...infrastructure.config.settings import settings
from ...infrastructure.dependencies import AsyncSessionDep
from ..common.exceptions import PermissionDeniedError
from ..common.pagination import MAX_INTEGER_ID, MAX_ITEMS_PER_PAGE
from ..s01_identity.student.identity import NamedDep
from ..s01_identity.student.permissions import StudentPermission
from ..s01_identity.user.constants import USERNAME_MAX_LENGTH
from . import service
from .audit import record_action, staff
from .constants import Outcome
from .exceptions import NotStaffError
from .permissions import AdminActionPermission
from .schemas import ActionPage, MeRead, PlanFilter, SignedIn, StudentDetail, StudentPage

STAFF_ONLY: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not authenticated"},
    403: {"description": "Without the permission"},
}
LimitDep = Annotated[int, Query(ge=1, le=MAX_ITEMS_PER_PAGE, description="Rows in the page")]

ActionNames = Annotated[list[str], Query(alias="action", max_length=20, description="Permission names, any of them")]

router = APIRouter(tags=["Administration"], responses=STAFF_ONLY)


@router.post(
    "/session",
    summary="Sign in to the administration",
    responses={401: {"description": "Username or password wrong"}, 429: {"description": "Too many tries"}},
)
async def sign_in(request: Request, response: Response, form_data: OAuth2FormDep, db: AsyncSessionDep) -> SignedIn:
    """Apart from the students' sign-in, which opens nothing here. A student's right password answers 403 ``not_staff``."""
    if is_cross_site(request):
        raise ForbiddenException("Cross-site login requests are not allowed.")

    user = await check_password(db, form_data.username, form_data.password, request)
    account_id = auth.repo.user_id(user)
    if not await load_permissions(db, account_id, is_superuser=user.is_superuser):
        raise NotStaffError(account_id)
    if settings.ADMIN_SECOND_STEP:
        wait_for_the_second_step(response, account_id)
        return SignedIn(second_step=True)

    opened = await open_admin_session(request, response, user)
    await record_action(db, staff(account_id), "admin.sign_in")
    await db.commit()

    return SignedIn(second_step=False, csrf_token=opened["csrf_token"], ends_at=opened["ends_at"])


@router.get("/me", summary="Open the panel: who I am, and what I may see")
async def read_me(user: CurrentUserDep, principal: CurrentPrincipalDep, permissions: CurrentPermissionsDep) -> MeRead:
    """403 ``not_staff`` for a student, and for an account that holds no permission."""
    if not permissions:
        raise NotStaffError(principal.user_id)

    return MeRead(name=user["name"], username=user["username"], owner=principal.is_superuser, permissions=sorted(permissions))


@router.get(
    "/students",
    summary="List students, the newest first",
    dependencies=[require_permissions(StudentPermission.READ)],
)
async def list_students(
    db: AsyncSessionDep,
    named: NamedDep,
    username: Annotated[str | None, Query(max_length=USERNAME_MAX_LENGTH, description="How the username starts")] = None,
    grade: Annotated[int | None, Query(ge=11, le=12)] = None,
    plan: Annotated[PlanFilter | None, Query(description="The plan in force now, or `none`")] = None,
    before: Annotated[uuid.UUID | None, Query(description="`next_before` of the page before")] = None,
    limit: LimitDep = 25,
) -> StudentPage:
    """There is no search by phone: a family may share one (D157). By username, only for those who may see it."""
    if username and not named:
        raise PermissionDeniedError("a search by username asks who a student is")

    return await service.list_students(db, limit=limit, before=before, username=username, grade=grade, plan=plan, named=named)


@router.get(
    "/students/{student_id}",
    summary="Read one student's account, plans and devices",
    responses={404: {"description": "No such student"}},
    dependencies=[require_permissions(StudentPermission.READ)],
)
async def open_student(
    student_id: uuid.UUID, principal: CurrentPrincipalDep, named: NamedDep, db: AsyncSessionDep
) -> StudentDetail:
    """Each opening is in the record, with who looked."""
    return await service.open_student(db, principal.user_id, student_id, named=named)


@router.get(
    "/actions",
    summary="Read what was done through the administration, the latest first",
    dependencies=[require_permissions(AdminActionPermission.READ)],
)
async def list_actions(
    db: AsyncSessionDep,
    named: NamedDep,
    actor: Annotated[int | None, Query(ge=1, le=MAX_INTEGER_ID, description="A staff account")] = None,
    student: Annotated[uuid.UUID | None, Query(description="What was done to this student's account")] = None,
    actions: ActionNames = [],  # noqa: B006
    outcome: Annotated[Outcome | None, Query()] = None,
    before: Annotated[int | None, Query(ge=1, description="`next_before` of the page before")] = None,
    limit: LimitDep = 25,
) -> ActionPage:
    return await service.list_actions(
        db,
        limit=limit,
        before=before,
        actor_id=actor,
        student_id=student,
        actions=actions,
        outcome=outcome,
        named=named,
    )
