"""The account routes this project mounts, and the OAuth router it mounts outside the API prefix.

``router`` carries crudauth's account router under ``/auth``, with ``set-password`` left out,
and its recovery router: email verification, password reset and the confirmed email change.
crudauth's session-management router comes with them: ``GET /sessions``,
``DELETE /sessions/{session_handle}``, ``POST /logout-all`` and ``POST /csrf/refresh``.
``root_routers`` carries crudauth's OAuth router when a provider is configured, and is empty
when none is.

The routes in ``SESSION_ONLY_PATHS`` are mounted behind ``get_session_principal``: changing a
password, moving an address and ending a session are things an account does while signed in,
not things another credential does on its behalf. The ones in ``PASSWORD_BUDGET_PATHS`` check a
password of their own, and are mounted behind the budget crudauth counts a password change
against, which is the account's rather than the caller's address.
"""

from contextvars import ContextVar
from typing import Annotated, Any, cast

from crudauth import Principal
from crudauth.account import build_account_router
from crudauth.email.router import build_email_router
from crudauth.exceptions import ForbiddenException
from crudauth.hooks import HookContext
from crudauth.ratelimit import KeyBy
from crudauth.transports.session.management import build_session_management_router
from crudauth.utils import is_cross_site
from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession

from ...modules.s01_identity.recovery.after_reset import void_the_recovery_code
from ...modules.s01_identity.student.exceptions import PasswordRequiredError
from ...modules.s01_identity.student.service import is_student_account
from ...modules.s01_identity.study.service import study_browser
from ...modules.s01_identity.user.crud import crud_users
from ..dependencies import AsyncSessionDep
from ..logging import get_logger
from .browser import (
    BROWSER_METADATA,
    browser_key,
    browser_token,
    check_password,
    make_room,
    remember_account,
    remember_after_new_password,
    remember_browser,
)
from .dependencies import get_optional_principal, get_session_principal
from .deps import OAuth2FormDep, a_redirect_a_link_can_carry, body_a_database_can_hold
from .setup import auth as crud_auth
from .setup import session_transport

logger = get_logger()

router = APIRouter(tags=["Authentication"])

SESSION_ONLY_PATHS = ("/change-password", "/email/change-request")
"""The crudauth routes this project reserves for a signed-in session."""

PASSWORD_BUDGET_PATHS = ("/email/change-request",)
"""The crudauth routes whose own password check counts against the account's budget."""

STAFF_SESSION_PATHS = ("/logout-all", "/sessions/{session_handle}")
"""The crudauth routes that end other sessions and ask for no password.

A student types it first (D160): the account may be open on the family's tablet. Theirs are under
``/students/me/sessions``.
"""

PASSWORD_ATTEMPT_ACTION = "change_password"
"""The action that budget is counted under, the one crudauth's password change uses."""

_password_budget = crud_auth.rate_limit(PASSWORD_ATTEMPT_ACTION, key=KeyBy.USER)


async def _a_student_types_the_password(
    principal: Annotated[Principal, Depends(get_session_principal)], db: AsyncSessionDep
) -> None:
    """Refuse a student account, whatever its session.

    Raises:
        PasswordRequiredError: The account is a student's.
    """
    if await is_student_account(db, principal.user_id):
        raise PasswordRequiredError(f"account {principal.user_id} is a student's")


_under_way: ContextVar[tuple[Request, Response]] = ContextVar("_under_way")


async def _hand_over_the_answer(request: Request, response: Response) -> None:
    """crudauth's routes for a new password leave no cookie themselves, and do not hand their answer to a hook."""
    _under_way.set((request, response))


async def _keep_this_browser_known(user: dict[str, Any], *, db: AsyncSession, context: HookContext) -> None:
    """After a new password, or a stranger could lock the student's own device until its next sign-in (D282)."""
    await remember_after_new_password(db, *_under_way.get(), user["username"])


async def _after_password_reset(user: dict[str, Any], *, db: AsyncSession, context: HookContext) -> None:
    await void_the_recovery_code(user, db=db, context=context)
    await _keep_this_browser_known(user, db=db, context=context)


crud_auth.hooks.on_after_password_changed = _keep_this_browser_known
crud_auth.hooks.on_after_password_reset = _after_password_reset


def _mount(source: APIRouter) -> None:
    """Mount ``source``'s routes under ``router``, each with the gates its path calls for."""
    open_router, session_only, counted, staff = APIRouter(), APIRouter(), APIRouter(), APIRouter()
    for route in source.routes:
        api_route = cast(APIRoute, route)
        api_route.tags = []
        if api_route.path in PASSWORD_BUDGET_PATHS:
            counted.routes.append(api_route)
        elif api_route.path in STAFF_SESSION_PATHS:
            staff.routes.append(api_route)
        else:
            target = session_only if api_route.path in SESSION_ONLY_PATHS else open_router
            target.routes.append(api_route)

    guards = [Depends(body_a_database_can_hold), Depends(a_redirect_a_link_can_carry), Depends(_hand_over_the_answer)]
    session = Depends(get_session_principal)
    router.include_router(open_router, dependencies=guards)
    router.include_router(session_only, dependencies=[*guards, session])
    router.include_router(counted, dependencies=[*guards, session, Depends(_password_budget)])
    router.include_router(staff, dependencies=[*guards, Depends(_a_student_types_the_password)])


_account_router = build_account_router(crud_auth, crud_auth.sessions)
_account_router.routes = [
    route for route in _account_router.routes if isinstance(route, APIRoute) and route.path != "/set-password"
]
_mount(_account_router)

_mount(build_session_management_router(crud_auth, crud_auth.sessions))

if crud_auth.emails is not None:
    _mount(build_email_router(auth=crud_auth, service=crud_auth.emails))


def _with_the_redirect_guard(source: APIRouter) -> APIRouter:
    """``source``'s routes, each behind the guard on where a flow may send the browser."""
    guarded = APIRouter()
    guarded.include_router(source, dependencies=[Depends(a_redirect_a_link_can_carry)])

    return guarded


root_routers: tuple[APIRouter, ...] = (_with_the_redirect_guard(crud_auth.oauth_router),) if crud_auth.oauth is not None else ()


@router.post(
    "/login",
    summary="User Login",
    description="""
            Authenticates a user and creates a new session.

            This endpoint accepts username/email and password credentials and verifies them.
            On successful authentication:
            - A new session is created
            - A session ID is set as an HTTP-only cookie
            - A CSRF token is generated for protection against CSRF attacks
            - A browser ID is set as an HTTP-only cookie, to recognise a registered device later

            With remember_me=true the session cookie persists across browser
            restarts; otherwise it ends with the browser session.

            The endpoint is protected by rate limiting to prevent brute force attacks.
            After three wrong passwords the device waits, and a device that signed in to the
            account before is not stopped by what others type (D282).
            A request the browser marks as sent from another site is refused, so a
            third-party page can't sign a visitor into an account it controls.
            """,
    responses={
        200: {"description": "Login successful, session created"},
        401: {"description": "Authentication failed"},
        403: {"description": "Cross-site login request"},
        429: {"description": "Too many login attempts, try again later"},
    },
    response_description="The signed-in user's id and username, and the CSRF token for subsequent requests",
)
async def login(
    request: Request,
    response: Response,
    form_data: OAuth2FormDep,
    db: AsyncSessionDep,
    remember_me: Annotated[bool, Form()] = False,
) -> dict[str, Any]:
    """Login endpoint to get session cookies.

    Credentials go through crudauth's ``authenticate_password`` (timing-equalized
    check, disabled-account guard, escalating lockout that answers 429 +
    Retry-After), and the session is completed by the session transport, which
    sets the cookies and fires the ``on_after_login`` hook.
    """
    if is_cross_site(request):
        raise ForbiddenException("Cross-site login requests are not allowed.")

    user = await check_password(db, form_data.username, form_data.password, request)
    browser = browser_token(request)
    account_id = crud_auth.repo.user_id(user)
    replaced = request.cookies.get(crud_auth.sessions.session_cookie_name)
    await make_room(account_id, await study_browser(db, account_id), replaced)
    signed_in = await session_transport.complete_login(
        request,
        response,
        user,
        {
            "remember_me": remember_me,
            "metadata": {
                "login_type": "password",
                "username": crud_auth.repo.get(user, "username"),
                BROWSER_METADATA: browser_key(browser, account_id),
            },
        },
    )
    remember_browser(response, browser)
    remember_account(request, response, browser, user)

    return signed_in


@router.post(
    "/logout",
    summary="User Logout",
    description="""
            Terminates the current user session.

            This endpoint:
            - Invalidates the active session in the storage backend
            - Clears the cookies of every configured transport

            After logout, the user will need to authenticate again to access
            protected resources. Any existing session tokens will no longer be valid.
            """,
    responses={200: {"description": "Logout successful, session terminated"}, 401: {"description": "Not authenticated"}},
    response_description="Confirmation of successful logout",
)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSessionDep,
    _: Annotated[Principal, Depends(get_session_principal)],
) -> dict[str, str]:
    """End the session the cookie names, clear the cookies and run the logout hook.

    The session transport does all of it (CSRF-protected); the dependency is what
    reserves the route for a session.
    """
    await session_transport.complete_logout(request, response, db)

    return {"message": "Logged out successfully"}


@router.get("/check-auth")
async def check_auth(
    principal: Annotated[Principal | None, Depends(get_optional_principal)],
    db: AsyncSessionDep,
) -> dict[str, Any]:
    """
    Check if the user is authenticated and return basic user information.

    This is useful for clients to verify authentication status. It responds to both
    authenticated and anonymous callers (anonymous gets ``authenticated: false``
    rather than a 401).

    Returns:
        Authentication status and user information if authenticated.
    """
    if principal is None:
        return {"authenticated": False, "message": "Not authenticated"}

    try:
        user = await crud_users.get(db=db, id=principal.user_id, is_deleted=False)

        if not user:
            return {"authenticated": False, "message": "User not found"}

        session_id = principal.metadata.get("session_id")
        session = await crud_auth.sessions.validate_session(session_id) if session_id else None

        return {
            "authenticated": True,
            "user": {
                "id": user["id"],
                "username": user["username"],
                "email": user["email"],
                "oauth_provider": user.get("oauth_provider"),
            },
            "session": {
                "created_at": session.created_at.isoformat() if session and session.created_at else None,
                "last_activity": session.last_activity.isoformat() if session and session.last_activity else None,
            },
        }
    except Exception as e:
        logger.error(f"Error checking authentication: {str(e)}", exc_info=True)
        return {"authenticated": False, "message": "Error checking authentication status"}
