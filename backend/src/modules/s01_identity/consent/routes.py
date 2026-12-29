from typing import Any

from fastapi import APIRouter, Response

from ....infrastructure.dependencies import AsyncSessionDep
from ...common.operations import OperationIdDep
from ..student.routes import CurrentStudentDep
from . import service
from .schemas import (
    ConsentLinkRead,
    ConsentRead,
    ConsentStatus,
    ConsentWithdrawn,
    GuardianConsent,
    GuardianConsentGiven,
    GuardianPage,
    SelfConsent,
    TokenOnly,
)

BAD_OPERATION: dict[int | str, dict[str, Any]] = {400: {"description": "Operation id missing or not a UUID"}}
NO_LINK: dict[int | str, dict[str, Any]] = {404: {"description": "The link is not valid, or has expired"}}

student_router = APIRouter(tags=["Consent"], responses={401: {"description": "Not authenticated"}})
"""What the signed-in student does."""

router = APIRouter(tags=["Consent"])
"""What a guardian does. The link is all they have: no account and no session."""


@student_router.get("", summary="Read whether I have consent")
async def read_status(caller: CurrentStudentDep, db: AsyncSessionDep) -> ConsentStatus:
    return await service.read_status(db, caller.student.id)


@student_router.post(
    "/link",
    status_code=201,
    response_model=ConsentLinkRead,
    summary="Create a link for my guardian",
    responses={**BAD_OPERATION, 409: {"description": "Consent already given"}},
)
async def create_link(operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    """The student sends the link themselves (D246)."""
    return (await service.create_link(db, caller.student.id, operation_id)).as_response()


@student_router.post(
    "",
    status_code=201,
    response_model=ConsentRead,
    summary="Consent for myself, from 18",
    responses={
        **BAD_OPERATION,
        403: {"description": "Under 18"},
        409: {"description": "Consent already given, text changed, or operation id reused with different content"},
    },
)
async def give_as_student(
    asked: SelfConsent, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    return (await service.give_as_student(db, caller.student.id, operation_id, asked)).as_response()


@student_router.post(
    "/withdraw",
    response_model=ConsentWithdrawn,
    summary="Withdraw the consent on my account",
    responses={**BAD_OPERATION, 404: {"description": "No consent in force"}},
)
async def withdraw_as_student(operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    return (await service.withdraw_as_student(db, caller.student.id, operation_id)).as_response()


@router.post("/open", summary="Read what a link asks for", responses={**NO_LINK, 409: {"description": "The link was used"}})
async def open_link(asked: TokenOnly, db: AsyncSessionDep) -> GuardianPage:
    """A ``POST``, so the token stays out of addresses and logs. It changes nothing."""
    return await service.open_link(db, asked)


@router.post(
    "/",
    status_code=201,
    response_model=GuardianConsentGiven,
    summary="Consent as a guardian",
    responses={
        **BAD_OPERATION,
        **NO_LINK,
        409: {"description": "Link used, consent already given, text changed, or operation id reused"},
    },
)
async def give_as_guardian(asked: GuardianConsent, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    return (await service.give_as_guardian(db, operation_id, asked)).as_response()


@router.post(
    "/withdraw",
    response_model=ConsentWithdrawn,
    summary="Withdraw as a guardian",
    responses={**BAD_OPERATION, 404: {"description": "Not a withdrawal link, or withdrawn before"}},
)
async def withdraw_as_guardian(asked: TokenOnly, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    return (await service.withdraw_as_guardian(db, operation_id, asked)).as_response()
