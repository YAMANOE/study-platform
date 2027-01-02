from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from crudauth import Principal
from fastapi import APIRouter, Header, Request, Response
from fastcrud import PaginatedListResponse, compute_offset, paginated_response

from ....infrastructure.auth.authorization import load_permissions, require_permissions
from ....infrastructure.auth.deps import (
    CurrentPermissionsDep,
    CurrentPrincipalDep,
    CurrentSuperUserDep,
    CurrentUserDep,
    FreshSessionPrincipalDep,
)
from ....infrastructure.auth.scope import carries_a_scope
from ....infrastructure.dependencies import AsyncSessionDep
from ...common.events import record_event
from ...common.exceptions import PermissionDeniedError
from ...common.operations import OPERATION_HEADER, OperationIdDep, operation_id_from_header, run_once
from ...common.pagination import ItemsPerPageDep, PageDep
from ...s16_admin.audit import TargetKind, record_action, staff
from ..ledger import LEDGER
from ..student.exceptions import AccountPasswordRequiredError
from ..student.identity import NamedDep
from ..student.routes import count_password_attempt
from ..student.service import check_password, is_student_account
from .constants import ACCOUNT_CHANGED, ACCOUNT_CLOSED, STAFF_ACCOUNT_CREATED
from .dependencies import UserServiceDep
from .exceptions import UserNotFoundError
from .permissions import UserPermission
from .schemas import (
    AccountClose,
    AccountDone,
    ProfileUpdate,
    UserCreate,
    UserProfileRead,
    UserRead,
)

router = APIRouter(tags=["Users"])

GuardedOperationId = Annotated[
    str | None,
    Header(alias=OPERATION_HEADER, description="A UUID, the same on every retry. Required of a student account."),
]


async def _by_a_student(
    db: AsyncSessionDep,
    request: Request,
    response: Response,
    principal: Principal,
    operation: str | None,
    asked: ProfileUpdate | AccountClose | None,
    target_id: int,
    event: str,
    message: str,
    change: Callable[[], Awaitable[Any]],
) -> Response:
    """Change or close an account for a student: with the password typed again, once, and with its event.

    As removing a device and ending a session do (D159, D160): the account may be open on the family's tablet.

    Raises:
        AccountPasswordRequiredError: No password was sent.
        PasswordIncorrectError: It is not the student's.
    """
    operation_id = operation_id_from_header(operation)
    if asked is None or asked.password is None:
        raise AccountPasswordRequiredError(f"account {principal.user_id} sent no password")
    await count_password_attempt(request, response, principal)
    await check_password(db, principal.user_id, asked.password)

    async def work() -> AccountDone:
        await change()
        await record_event(db, LEDGER, event, record_id=str(target_id), record_version=1)

        return AccountDone(message=message)

    done = await run_once(
        db,
        LEDGER,
        actor=f"account:{principal.user_id}",
        operation_id=operation_id,
        action=f"account.{event}.{target_id}",
        body=asked,
        status_code=200,
        work=work,
    )

    return done.as_response()


@router.post(
    "/",
    status_code=201,
    response_model=UserRead,
    summary="Create a Staff Account",
    description="""
           Creates an account that is not a student's, with no roles and no permissions.

           Requires the `user.create` permission, which a role grants; superusers always
           pass. Students register themselves at `POST /api/v1/students/`, and nobody else
           can open an account without signing in (D150, D151).

           Needs an `Idempotency-Key` header: a UUID, the same on every retry.
           """,
    responses={
        400: {"description": "Operation id missing or not a UUID"},
        401: {"description": "Not authenticated"},
        403: {"description": "Not authorized - requires the user.create permission"},
        409: {"description": "Email or username already exists, or operation id reused with different content"},
    },
    response_description="The created account",
    dependencies=[require_permissions("user.create")],
)
async def create_user(
    user: UserCreate,
    operation_id: OperationIdDep,
    principal: CurrentPrincipalDep,
    db: AsyncSessionDep,
    user_service: UserServiceDep,
) -> Response:
    """Create a staff account and record its event in one transaction."""

    async def work() -> UserRead:
        created = await user_service.create(user, db, commit=False)
        await record_event(db, LEDGER, STAFF_ACCOUNT_CREATED, record_id=str(created["id"]), record_version=1)
        await record_action(db, staff(principal.user_id), "user.create", on=(TargetKind.ACCOUNT, created["id"]))

        return UserRead.model_validate(created)

    done = await run_once(
        db,
        LEDGER,
        actor=f"account:{principal.user_id}",
        operation_id=operation_id,
        action="user.create",
        body=user,
        status_code=201,
        work=work,
    )

    return done.as_response()


@router.get(
    "/",
    response_model=PaginatedListResponse[UserRead],
    summary="List All Users",
    description="""
           Retrieves a paginated list of all users in the system.

           Requires the `user.read` permission, which a role grants. Students are in the
           list only for the owners (D277): everyone else sees staff accounts. The results
           include basic profile information for each user.

           For security reasons, sensitive information like passwords is never included
           in the response.
           """,
    responses={
        401: {"description": "Not authenticated"},
        403: {"description": "Not authorized - requires the user.read permission"},
    },
    response_description="A paginated list of users with total count and pagination metadata",
    dependencies=[require_permissions("user.read")],
)
async def get_users(
    db: AsyncSessionDep,
    user_service: UserServiceDep,
    named: NamedDep,
    page: PageDep = 1,
    items_per_page: ItemsPerPageDep = 10,
) -> dict[str, Any]:
    """Get paginated list of users."""
    listed = user_service.get_paginated if named else user_service.get_staff_paginated
    users_data = await listed(skip=compute_offset(page, items_per_page), limit=items_per_page, db=db)

    return paginated_response(crud_data=users_data, page=page, items_per_page=items_per_page)


@router.get(
    "/me",
    response_model=UserRead,
    summary="Get Current User Profile",
    description="""
            Retrieves the profile information of the currently authenticated user.

            This endpoint provides users with their own profile data including:
            - Basic profile information (name, username, email)
            - Profile image URL
            - Authentication details (superuser status, email verification)

            This is a convenient way for frontend applications to get the current
            user's information for display or personalization purposes.
            """,
    responses={401: {"description": "Not authenticated"}},
    response_description="The current user's profile data",
)
async def get_current_user_profile(
    current_user: CurrentUserDep,
) -> dict[str, Any]:
    """Get current authenticated user's profile."""
    return current_user


@router.get(
    "/{username}",
    response_model=UserProfileRead,
    summary="Get User Profile by Username",
    description="""
            Retrieves a user's public profile by their unique username.

            An account can look itself up. Looking up another needs the `user.read`
            permission, checked before the name is, so a student can't find out which
            other accounts exist (D157). A student is found only by the owners (D277).
            The response carries the display fields only.

            Note that usernames are case-sensitive in lookup operations.
            """,
    responses={
        401: {"description": "Not authenticated"},
        403: {"description": "Another account, without the user.read permission"},
        404: {"description": "User not found"},
    },
    response_description="The requested user's profile data",
)
async def get_user_by_username(
    username: str,
    current_user: CurrentUserDep,
    principal: CurrentPrincipalDep,
    permissions: CurrentPermissionsDep,
    db: AsyncSessionDep,
    user_service: UserServiceDep,
) -> dict[str, Any]:
    """Get user profile by username."""
    allowed = user_service.is_self_or_superuser(current_user, username, is_superuser=principal.is_superuser)
    if not allowed and UserPermission.READ.value not in permissions:
        raise PermissionDeniedError("You don't have permission to read this user")

    user = await user_service.get_by_username(username, db)
    if not allowed and await is_student_account(db, user["id"]):
        raise UserNotFoundError("a student, and the caller is no owner")

    return user


@router.get(
    "/active-and-inactive/{username}",
    response_model=UserRead,
    summary="Get Active and Inactive User Profile by Username(Admin)",
    description="""
            Retrieve a user's profile information by their unique username.

            This endpoint can be used to look up any user in the system by their
            username. It returns the same profile data structure as other user
            endpoints but does not include sensitive information.

            Note that usernames are case-sensitive in lookup operations.
            """,
    responses={
        401: {"description": "Not authenticated"},
        403: {"description": "Not authorized - requires admin privileges"},
        404: {"description": "User not found"},
    },
    response_description="the requested user's profile data",
)
async def get_active_and_inactive_user_by_username(
    username: str,
    db: AsyncSessionDep,
    _: CurrentSuperUserDep,
    user_service: UserServiceDep,
) -> dict[str, Any]:
    """Get active and inactive profile by username."""
    return await user_service.get_active_and_inactive_by_username(username, db)


@router.patch(
    "/{username}",
    summary="Update User Profile",
    description="""
            Updates a user's profile information.

            This endpoint allows users to modify their own profile data, and users
            holding the `user.update` permission to modify another user's data. Only
            the fields provided in the request will be updated, and all fields are
            optional.

            Permission rules:
            - Regular users can only update their own profiles
            - Superusers can update any user's profile
            - A credential that carries a scope, an API key among them, needs
              `user.update` even for its owner's own profile
            - A `user.update` holder can update another user only when that user is
              not a superuser and holds no permission the requester lacks

            The email address is not updatable here: an account moves its own address
            through `POST /api/v1/auth/email/change-request`, which emails the new
            address a confirmation link and tells the old one once it is used.

            Username changes are validated to ensure uniqueness.

            A student account sends its current `password` with the changes, and an
            `Idempotency-Key` header. Attempts count against the budget of a password change.
            """,
    responses={
        200: {"description": "Profile updated successfully"},
        400: {"description": "Invalid profile data"},
        403: {"description": "Not authorized to update this profile, or a student's password missing or incorrect"},
        404: {"description": "User not found"},
        409: {"description": "Username already exists, or operation id reused with different content"},
        429: {"description": "Too many attempts at the password"},
    },
    response_description="Success confirmation message",
)
async def update_user_profile(
    username: str,
    asked: ProfileUpdate,
    current_user: CurrentUserDep,
    principal: CurrentPrincipalDep,
    permissions: CurrentPermissionsDep,
    db: AsyncSessionDep,
    user_service: UserServiceDep,
    request: Request,
    response: Response,
    operation: GuardedOperationId = None,
) -> Any:
    """Update user profile information."""
    values = asked.changes()
    acting_as_superuser = principal.is_superuser
    await user_service.verify_update_permission(
        current_user, username, permissions, is_superuser=acting_as_superuser, scoped=carries_a_scope(principal)
    )
    user = await user_service.get_by_username(username, db)

    if not user_service.is_self_or_superuser(current_user, user["username"], is_superuser=acting_as_superuser):
        target_permissions = await load_permissions(db, user["id"])
        user_service.verify_no_privilege_escalation(user, values, permissions, target_permissions)

    message = "User updated successfully"
    if await is_student_account(db, principal.user_id):

        async def change() -> None:
            await user_service.update(user["id"], values, db, commit=False)

        return await _by_a_student(
            db, request, response, principal, operation, asked, user["id"], ACCOUNT_CHANGED, message, change
        )

    await user_service.update(user["id"], values, db, commit=False)
    await record_action(db, staff(principal.user_id), "user.update", on=(TargetKind.ACCOUNT, user["id"]))
    await db.commit()
    return {"message": message}


@router.delete(
    "/{username}",
    summary="Deactivate User Account",
    description="""
            Soft-deletes (deactivates) a user account.

            This endpoint performs a logical deletion of a user account, marking it
            as deactivated in the system rather than permanently removing it. This allows
            for potential reactivation in the future.

            Permission rules:
            - Regular users can only deactivate their own accounts
            - Administrators can deactivate any user's account
            - The caller must be signed in to a session; an API key cannot close an account
            - With `FRESH_SIGN_IN_SECONDS` set, the sign-in must be no older than that

            - A student account sends its current `password` in a JSON body, and an
              `Idempotency-Key` header

            Deactivated accounts cannot be used for login and are typically hidden
            from regular user listings.
            """,
    responses={
        200: {"description": "Account deactivated successfully"},
        401: {"description": "Not signed in to a session"},
        403: {
            "description": "Not authorized to deactivate this account, signed in too long ago, "
            "or a student's password missing or incorrect"
        },
        404: {"description": "User not found"},
    },
    response_description="Success confirmation message",
)
async def delete_user_account(
    username: str,
    current_user: CurrentUserDep,
    db: AsyncSessionDep,
    user_service: UserServiceDep,
    principal: FreshSessionPrincipalDep,
    request: Request,
    response: Response,
    asked: AccountClose | None = None,
    operation: GuardedOperationId = None,
) -> Any:
    """Soft delete a user account, for a caller signed in to a session recently enough."""
    await user_service.verify_user_permission(
        current_user, username, "delete this account", is_superuser=principal.is_superuser
    )
    user = await user_service.get_by_username(username, db)

    message = "User account deactivated"
    if await is_student_account(db, principal.user_id):

        async def change() -> None:
            await user_service.delete(user["id"], db, commit=False)

        return await _by_a_student(
            db, request, response, principal, operation, asked, user["id"], ACCOUNT_CLOSED, message, change
        )

    await user_service.delete(user["id"], db, commit=False)
    await record_action(db, staff(principal.user_id), "user.delete", on=(TargetKind.ACCOUNT, user["id"]), detail="closed")
    await db.commit()
    return {"message": message}


@router.delete(
    "/db/{username}",
    summary="GDPR Delete User (Admin)",
    description="""
            GDPR/LGPD compliant user deletion with data anonymization.

            This admin-only endpoint anonymizes user PII while preserving business data
            integrity and maintaining referential relationships for conversations and
            analytics data.

            This operation:
            - Removes personally identifiable information (PII)
            - Retains email for legal compliance purposes
            - Prevents future login by clearing credentials
            - Maintains foreign key relationships (conversations, logs)
            - Logs the deletion event with legal basis for audit compliance

            Unlike hard deletion, this approach:
            - Complies with GDPR Article 17 (Right to Erasure)
            - Preserves business analytics data
            - Eliminates foreign key constraint violations
            - Maintains audit trails for legal requirements

            This operation is needed for:
            - GDPR/LGPD data deletion requests
            - Legal compliance while preserving business data
            - Safe user removal without breaking referential integrity
            """,
    responses={
        200: {"description": "User anonymized successfully"},
        403: {"description": "Not authorized - requires admin privileges"},
        404: {"description": "User not found"},
    },
    response_description="Success confirmation message",
)
async def gdpr_delete_user(
    username: str,
    db: AsyncSessionDep,
    user_service: UserServiceDep,
    owner: CurrentSuperUserDep,
) -> dict[str, str]:
    """GDPR compliant user anonymization (admin only)."""
    user = await user_service.get_active_and_inactive_by_username(username, db)
    await user_service.anonymize_user(user["id"], db, commit=False)
    await record_action(db, staff(owner["id"]), "user.delete", on=(TargetKind.ACCOUNT, user["id"]), detail="erased")
    await db.commit()
    return {"message": "User data anonymized in compliance with GDPR"}
