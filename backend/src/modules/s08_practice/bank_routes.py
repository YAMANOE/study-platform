import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response

from ...infrastructure.dependencies import AsyncSessionDep
from ..common.operations import OperationIdDep
from ..s01_identity.student.routes import CurrentStudentDep
from ..s01_identity.study.access import require_study_device
from ..s04_entitlements.access import Standing, check_feature
from ..s05_library.trial import is_trial_lesson
from ..s09_exams.access import no_exam_running
from . import bank
from .bank_schemas import (
    BankAnswer,
    BankHintOpen,
    BankLesson,
    BankNext,
    BankNextRead,
    BankOverview,
    BankQuestion,
    OnAttempt,
)
from .guards import LOCKED, BookQuery, FirstPageQuery

REFUSED: dict[int | str, dict[str, Any]] = {
    **LOCKED,
    400: {"description": "Operation id missing or not a UUID"},
    409: {
        "description": "An exam is under way, study is on another device, the question was withdrawn or is finished, or "
        "operation id reused with different content"
    },
}
NO_LESSON: dict[int | str, dict[str, Any]] = {404: {"description": "No such lesson, or no checked questions for it"}}
NO_ATTEMPT: dict[int | str, dict[str, Any]] = {404: {"description": "No such attempt of mine"}}

# While an exam runs nothing here opens: every question of the bank comes with help (D131, D132).
router = APIRouter(tags=["Practice"], responses={401: {"description": "Not authenticated"}}, dependencies=[no_exam_running])

WRITES = [require_study_device()]


async def _may(db: AsyncSessionDep, student_id: uuid.UUID, key: str, lesson: tuple[str, int]) -> Standing:
    return await check_feature(db, student_id, key, trial_lesson=await is_trial_lesson(db, *lesson))


def _lesson(book_id: BookQuery, first_page: FirstPageQuery) -> BankLesson:
    return BankLesson(book_id=book_id, first_page=first_page)


@router.get("/lesson", summary="Count a lesson's questions and what I did with them", responses={**LOCKED, **NO_LESSON})
async def read_overview(
    lesson: Annotated[BankLesson, Depends(_lesson)], caller: CurrentStudentDep, db: AsyncSessionDep
) -> BankOverview:
    """The counts are no judgement of mastery (D140)."""
    await _may(db, caller.student.id, "practice.question_bank", (lesson.book_id, lesson.first_page))
    return await bank.read_overview(db, caller.student.id, lesson)


@router.post(
    "/next",
    response_model=BankNextRead,
    summary="Get the next question of a lesson",
    responses={**REFUSED, **NO_LESSON},
    dependencies=WRITES,
)
async def give_next(asked: BankNext, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    """The one left open comes back first. Then new ones in the teacher's order, then those not solved yet."""
    await _may(db, caller.student.id, "practice.question_bank", (asked.book_id, asked.first_page))
    return (await bank.give_next(db, caller.student.id, operation_id, asked)).as_response()


@router.post(
    "/similar",
    response_model=BankQuestion,
    summary="Try a similar question",
    responses={**REFUSED, 404: {"description": "No such attempt of mine, or no question like it"}},
    dependencies=WRITES,
)
async def give_similar(
    asked: OnAttempt, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """«جرّب سؤال مشابه» (D100). The question it is like stays open."""
    lesson = await bank.lesson_of_attempt(db, caller.student.id, asked.attempt_id)
    await _may(db, caller.student.id, "practice.similar_question", lesson)
    return (await bank.give_similar(db, caller.student.id, operation_id, asked)).as_response()


@router.get("/attempts/{attempt_id}", summary="Read a question I was given", responses={**LOCKED, **NO_ATTEMPT})
async def read_attempt(attempt_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep) -> BankQuestion:
    lesson = await bank.lesson_of_attempt(db, caller.student.id, attempt_id)
    await _may(db, caller.student.id, "practice.question_bank", lesson)
    return await bank.read_attempt(db, caller.student.id, attempt_id)


@router.post(
    "/answer",
    response_model=BankQuestion,
    summary="Answer a question",
    responses={**REFUSED, 404: {"description": "No such attempt of mine, or no such option"}},
    dependencies=WRITES,
)
async def answer(asked: BankAnswer, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    """It says whether the answer is right, and not which one is. A wrong one can be tried again."""
    lesson = await bank.lesson_of_attempt(db, caller.student.id, asked.attempt_id)
    standing = await _may(db, caller.student.id, "practice.question_bank", lesson)
    return (await bank.answer(db, caller.student.id, operation_id, asked, consented=standing.consented)).as_response()


@router.post(
    "/hint", response_model=BankQuestion, summary="Open the next hint", responses={**REFUSED, **NO_ATTEMPT}, dependencies=WRITES
)
async def open_hint(
    asked: BankHintOpen, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """One at a time, two at most, and only when the student asks (D93, D96)."""
    lesson = await bank.lesson_of_attempt(db, caller.student.id, asked.attempt_id)
    await _may(db, caller.student.id, "practice.hints", lesson)
    return (await bank.open_hint(db, caller.student.id, operation_id, asked)).as_response()


@router.post(
    "/solution",
    response_model=BankQuestion,
    summary="Open the solution",
    responses={**REFUSED, **NO_ATTEMPT},
    dependencies=WRITES,
)
async def open_solution(
    asked: OnAttempt, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """«حلّ المنصة» (D256), with why each wrong option is wrong. The attempt takes no answer after it."""
    lesson = await bank.lesson_of_attempt(db, caller.student.id, asked.attempt_id)
    await _may(db, caller.student.id, "mathlab.approved_answer", lesson)
    return (await bank.open_solution(db, caller.student.id, operation_id, asked)).as_response()
