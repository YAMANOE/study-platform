"""Signing up, before there is an account or a session. The token of step 1 stands for the sign-up."""

from typing import Any

from crudauth.ratelimit import KeyBy, RateLimit
from fastapi import APIRouter, Depends, Response

from ....infrastructure.auth.setup import auth
from ....infrastructure.dependencies import AsyncSessionDep
from ...common.operations import OperationIdDep
from ..contact.limits import count_a_code_sent, count_a_code_tried
from ..contact.schemas import CodeSent
from ..student.schemas import StudentRead
from . import service
from .schemas import (
    SignupCodeAsk,
    SignupCodeConfirm,
    SignupContactChange,
    SignupFinish,
    SignupRead,
    SignupStart,
    SignupStartedRead,
    SignupState,
    SignupToken,
    UsernameAsk,
    UsernameState,
)

Descriptions = dict[int | str, dict[str, Any]]
COMMON: Descriptions = {
    400: {"description": "Operation id missing or not a UUID"},
    404: {"description": "The sign-up is not open"},
    429: {"description": "Too soon, or too many"},
}
SENDING: Descriptions = {**COMMON, 503: {"description": "Codes cannot be sent this way now"}}

router = APIRouter(tags=["Sign-up"])

NAMES_ASKED = "signup_username"
NAMES_ASKED_PER_IP = RateLimit(300, 3600)
"""The page asks while the name is typed, and a class signs up from one address."""

_names = Depends(auth.rate_limit(NAMES_ASKED, NAMES_ASKED_PER_IP, key=KeyBy.IP))
_sending = Depends(count_a_code_sent)
_trying = Depends(count_a_code_tried)


@router.post("/username", summary="Ask whether a username is free", responses={429: COMMON[429]}, dependencies=[_names])
async def username_state(asked: UsernameAsk, db: AsyncSessionDep) -> UsernameState:
    """A ``POST``, so the name stays out of addresses and logs. It changes nothing and holds nothing."""
    return await service.username_state(db, asked.username)


@router.post(
    "/",
    status_code=201,
    response_model=SignupStartedRead,
    summary="Step 1: start, and send a code",
    responses={
        400: COMMON[400],
        409: {"description": "Username taken, or operation id reused with different content"},
        422: {"description": "Phone, email, username or password cannot be used"},
        429: COMMON[429],
        503: SENDING[503],
    },
    dependencies=[_sending],
)
async def start(asked: SignupStart, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    """Creates no account. The answer is the same whether or not an account has this phone or this email."""
    return (await service.start(db, operation_id, asked)).as_response()


@router.post("/open", summary="Read where my sign-up stands", responses={404: COMMON[404]})
async def read(asked: SignupToken, db: AsyncSessionDep) -> SignupRead:
    """For a page that was opened again. A ``POST``, so the token stays out of addresses and logs."""
    return await service.read(db, asked)


@router.post(
    "/code",
    response_model=CodeSent,
    summary="Step 2: send another code, by WhatsApp or by email",
    responses={**SENDING, 409: {"description": "Confirmed before, or operation id reused with different content"}},
    dependencies=[_sending],
)
async def send_code(asked: SignupCodeAsk, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    """The code before it stops working."""
    return (await service.send_code(db, operation_id, asked)).as_response()


@router.post(
    "/contact",
    response_model=CodeSent,
    summary="Step 2: change the number or the email, and send a code",
    responses={
        **SENDING,
        409: {"description": "Confirmed before, or operation id reused with different content"},
        422: {"description": "Phone or email cannot be used"},
    },
    dependencies=[_sending],
)
async def change_contact(asked: SignupContactChange, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    """Only before it is confirmed. When no code can be sent, nothing changes."""
    return (await service.change_contact(db, operation_id, asked)).as_response()


@router.post(
    "/confirm",
    response_model=SignupState,
    summary="Step 2: confirm the code",
    responses={
        **COMMON,
        403: {"description": "Wrong code"},
        409: {"description": "Code expired, used or guessed at too often, or the number, email or username is taken"},
    },
    dependencies=[_trying],
)
async def confirm(asked: SignupCodeConfirm, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    return (await service.confirm(db, operation_id, asked)).as_response()


@router.post(
    "/finish",
    status_code=201,
    response_model=StudentRead,
    summary="Step 3: create the account",
    responses={
        **COMMON,
        409: {"description": "Not confirmed yet, or the number, email or username was taken meanwhile"},
    },
)
async def finish(asked: SignupFinish, operation_id: OperationIdDep, db: AsyncSessionDep) -> Response:
    """Does not sign in. Under 18 a guardian's consent comes next, and from 18 the student's own."""
    return (await service.finish(db, operation_id, asked)).as_response()
