from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Response

from ...infrastructure.auth.authorization import require_permissions
from ...infrastructure.auth.deps import CurrentPrincipalDep
from ...infrastructure.dependencies import AsyncSessionDep
from ..common.operations import OperationIdDep
from ..common.pagination import MAX_INTEGER_ID
from ..s05_library.constants import BOOK_ID_MAX_LENGTH, BOOK_ID_PATTERN
from ..s06_content_prep.question_content import QUESTION_ID_MAX_LENGTH, QUESTION_ID_PATTERN
from . import question_gate
from .permissions import QuestionBankPermission
from .question_rules import State
from .schemas import BankCounts, LoadList, QuestionHistory, QuestionLine, QuestionLines, WithdrawQuestion

STAFF_ONLY: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not authenticated"},
    403: {"description": "Without the permission"},
}
NO_QUESTION: dict[int | str, dict[str, Any]] = {404: {"description": "No such question"}}

router = APIRouter(tags=["Question bank"], responses=STAFF_ONLY)

CAN_READ = require_permissions(QuestionBankPermission.READ)
QuestionIdPath = Annotated[str, Path(pattern=QUESTION_ID_PATTERN, max_length=QUESTION_ID_MAX_LENGTH, examples=["GM-085"])]


@router.get("/counts", summary="Count the generated questions by subject, lesson and state", dependencies=[CAN_READ])
async def read_counts(db: AsyncSessionDep) -> BankCounts:
    return await question_gate.count_bank(db)


@router.get("/questions", summary="List a lesson's generated questions", dependencies=[CAN_READ])
async def list_questions(
    db: AsyncSessionDep,
    book_id: Annotated[str, Query(alias="book", pattern=BOOK_ID_PATTERN, max_length=BOOK_ID_MAX_LENGTH)],
    first_page: Annotated[int, Query(ge=1, le=MAX_INTEGER_ID)],
    state: State | None = None,
) -> QuestionLines:
    """Without what they say. ``reasons`` says why one is not confirmed."""
    return await question_gate.list_lesson(db, book_id, first_page, state)


@router.get(
    "/questions/{question_id}",
    summary="Read every version of a generated question",
    responses=NO_QUESTION,
    dependencies=[CAN_READ],
)
async def read_question(question_id: QuestionIdPath, db: AsyncSessionDep) -> QuestionHistory:
    return await question_gate.read_history(db, question_id)


@router.post(
    "/questions/{question_id}/withdraw",
    response_model=QuestionLine,
    summary="Take a generated question back from students",
    responses={
        **NO_QUESTION,
        400: {"description": "Operation id missing or not a UUID"},
        409: {"description": "Not in use, or operation id reused with different content"},
    },
    dependencies=[require_permissions(QuestionBankPermission.WITHDRAW)],
)
async def withdraw_question(
    question_id: QuestionIdPath,
    asked: WithdrawQuestion,
    operation_id: OperationIdDep,
    principal: CurrentPrincipalDep,
    db: AsyncSessionDep,
) -> Response:
    """It stops at once, for those who have it open too. A new checked version can take its place."""
    return (await question_gate.withdraw(db, principal.user_id, question_id, operation_id, asked)).as_response()


@router.get("/loads", summary="List what the loader did", dependencies=[CAN_READ])
async def list_loads(db: AsyncSessionDep) -> LoadList:
    return await question_gate.list_loads(db)
