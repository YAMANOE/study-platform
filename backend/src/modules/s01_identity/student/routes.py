from typing import Annotated

from fastapi import APIRouter, Depends, Response

from ....infrastructure.auth.deps import CurrentUserDep
from ....infrastructure.dependencies import AsyncSessionDep
from ...common.operations import OperationIdDep
from . import service
from .schemas import DeviceList, DeviceRead, DeviceRegister, StudentRead, StudentRegister

router = APIRouter(tags=["Students"])


async def get_current_student(current_user: CurrentUserDep, db: AsyncSessionDep) -> StudentRead:
    """The signed-in student."""
    return await service.read_student(db, current_user["id"])


CurrentStudentDep = Annotated[StudentRead, Depends(get_current_student)]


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
    """Create an account from a username and a password. Does not sign in.

    A family phone is optional. The answer is the same whether or not another account has it.
    """
    return (await service.register_student(db, operation_id, asked)).as_response()


@router.get("/me", summary="Read the signed-in student", responses={401: {"description": "Not authenticated"}})
async def read_me(student: CurrentStudentDep) -> StudentRead:
    return student


@router.get("/me/devices", summary="List my devices", responses={401: {"description": "Not authenticated"}})
async def list_my_devices(student: CurrentStudentDep, db: AsyncSessionDep) -> DeviceList:
    return await service.list_devices(db, student.id)


@router.post(
    "/me/devices",
    status_code=201,
    response_model=DeviceRead,
    summary="Register a device",
    responses={
        400: {"description": "Operation id missing or not a UUID"},
        401: {"description": "Not authenticated"},
        409: {"description": "Device limit reached, or operation id reused with different content"},
    },
)
async def register_my_device(
    asked: DeviceRegister, operation_id: OperationIdDep, student: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """Register the device in use. Three at most; a fourth is refused with ``device_limit_reached``."""
    return (await service.register_device(db, student.id, operation_id, asked)).as_response()
