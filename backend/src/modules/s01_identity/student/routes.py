import uuid
from dataclasses import dataclass
from typing import Annotated, Any

from crudauth.ratelimit import KeyBy
from fastapi import APIRouter, Depends, Header, Path, Response

from ....infrastructure.auth.browser import browser_of
from ....infrastructure.auth.deps import CurrentUserDep, SessionPrincipalDep
from ....infrastructure.auth.routes import PASSWORD_ATTEMPT_ACTION
from ....infrastructure.auth.setup import auth
from ....infrastructure.dependencies import AsyncSessionDep
from ...common.operations import OperationIdDep
from . import service
from .constants import STUDENT_HEADER
from .exceptions import AnotherAccountError
from .schemas import (
    DeviceList,
    DeviceRead,
    DeviceRegister,
    DeviceRemove,
    DeviceRemoved,
    SessionList,
    SessionsEnd,
    SessionsEnded,
    StudentRead,
    StudentRegister,
)

router = APIRouter(tags=["Students"])


@dataclass(frozen=True)
class SignedInStudent:
    """The student making the request, and the browser they are making it from."""

    student: StudentRead
    account_id: int
    browser_key: str | None
    session_id: str | None = None
    """The cookie's value: for asking the session store, and never for an answer or a log."""

    @property
    def session_handle(self) -> str | None:
        return auth.sessions.session_handle(self.session_id) if self.session_id else None


async def get_current_student(
    current_user: CurrentUserDep,
    principal: SessionPrincipalDep,
    db: AsyncSessionDep,
    page_of: Annotated[
        uuid.UUID | None, Header(alias=STUDENT_HEADER, description="The student whose page is asking, from their own id.")
    ] = None,
) -> SignedInStudent:
    """The signed-in student. Every student route asks for this, which is what records a device's last activity.

    Raises:
        AnotherAccountError: The page belongs to another student, who was signed in on this browser before.
    """
    student = await service.read_student(db, current_user["id"])
    if page_of is not None and page_of != student.id:
        raise AnotherAccountError(f"a page of {page_of} asked in a session of {student.id}")
    browser_key = await browser_of(principal)
    if browser_key is not None:
        await service.touch_device(db, student.id, browser_key)

    return SignedInStudent(student, current_user["id"], browser_key, principal.metadata.get("session_id"))


CurrentStudentDep = Annotated[SignedInStudent, Depends(get_current_student)]

count_password_attempt = auth.rate_limit(PASSWORD_ATTEMPT_ACTION, key=KeyBy.USER)
"""The budget a password change is counted against, so all of them together can't be used to guess one."""


@router.post(
    "/",
    status_code=201,
    response_model=StudentRead,
    summary="Register a student",
    responses={
        400: {"description": "Operation id missing or not a UUID"},
        409: {"description": "Username taken, or operation id reused with different content"},
    },
)
async def register_student(asked: StudentRegister, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    """Create an account from a username, a password, a display name and a grade. Does not sign in.

    A family phone is optional. The answer is the same whether or not another account has it.
    """
    return (await service.register_student(db, operation_id, asked)).as_response()


@router.get("/me", summary="Read the signed-in student", responses={401: {"description": "Not authenticated"}})
async def read_me(caller: CurrentStudentDep) -> StudentRead:
    return caller.student


@router.get("/me/devices", summary="List my devices", responses={401: {"description": "Not authenticated"}})
async def list_my_devices(caller: CurrentStudentDep, db: AsyncSessionDep) -> DeviceList:
    """The registered devices, when each was last active, and which one this is."""
    return await service.list_devices(db, caller.student.id, caller.browser_key)


@router.post(
    "/me/devices",
    status_code=201,
    response_model=DeviceRead,
    summary="Register a device",
    responses={
        400: {"description": "Operation id missing or not a UUID"},
        401: {"description": "Not authenticated"},
        409: {"description": "Device limit reached, device already registered, or operation id reused with different content"},
    },
)
async def register_my_device(
    asked: DeviceRegister, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """Register the device in use. Three at most.

    A fourth is refused with ``device_limit_reached``: the student picks one from the list,
    removes it, then registers this one.
    """
    return (await service.register_device(db, caller.student.id, caller.browser_key, operation_id, asked)).as_response()


@router.post(
    "/me/devices/{device_id}/remove",
    response_model=DeviceRemoved,
    summary="Remove a device",
    responses={
        400: {"description": "Operation id missing or not a UUID"},
        401: {"description": "Not authenticated"},
        403: {"description": "Password incorrect"},
        404: {"description": "No such device on this account"},
        409: {"description": "Operation id reused with different content"},
        429: {"description": "Too many attempts at the password"},
    },
    dependencies=[Depends(count_password_attempt)],
)
async def remove_my_device(
    device_id: uuid.UUID,
    asked: DeviceRemove,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
) -> Response:
    """Remove a device and end its sessions, after the password is typed again.

    A ``POST`` and not a ``DELETE``, because it carries the password in a body.
    """
    done = await service.remove_device(
        db, caller.student.id, caller.account_id, caller.browser_key, device_id, operation_id, asked
    )
    response = done.as_response()
    if done.body["current"]:
        auth.sessions.clear_session_cookies(response)

    return response


ENDING: dict[int | str, dict[str, Any]] = {
    400: {"description": "Operation id missing or not a UUID"},
    401: {"description": "Not authenticated"},
    403: {"description": "Password incorrect"},
    409: {"description": "Operation id reused with different content"},
    429: {"description": "Too many attempts at the password"},
}


@router.get("/me/sessions", summary="List where I am signed in", responses={401: {"description": "Not authenticated"}})
async def list_my_sessions(caller: CurrentStudentDep, db: AsyncSessionDep) -> SessionList:
    return await service.list_sessions(db, caller.student.id, caller.account_id, caller.session_handle)


async def _end(
    db: AsyncSessionDep, caller: SignedInStudent, operation_id: uuid.UUID, asked: SessionsEnd, session_id: str | None = None
) -> Response:
    done = await service.end_my_sessions(
        db, caller.student.id, caller.account_id, caller.session_handle, operation_id, asked, session_id
    )
    response = done.as_response()
    if done.body["current"]:
        auth.sessions.clear_session_cookies(response)

    return response


@router.post(
    "/me/sessions/end-others",
    response_model=SessionsEnded,
    summary="End all my other sessions",
    responses=ENDING,
    dependencies=[Depends(count_password_attempt)],
)
async def end_my_other_sessions(
    asked: SessionsEnd, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """After the password is typed again. The devices stay registered."""
    return await _end(db, caller, operation_id, asked)


@router.post(
    "/me/sessions/{session_id}/end",
    response_model=SessionsEnded,
    summary="End one of my sessions",
    responses={**ENDING, 404: {"description": "No such session on this account"}},
    dependencies=[Depends(count_password_attempt)],
)
async def end_my_session(
    session_id: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    asked: SessionsEnd,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
) -> Response:
    """After the password is typed again. The device stays registered."""
    return await _end(db, caller, operation_id, asked, session_id)
