"""What a student sees after submitting: the mark, and every question with its answer and solution (D125, D134).

This is the only place that reads the key for a student, and it refuses while the attempt runs.
"""

import uuid
from collections import defaultdict
from datetime import datetime
from typing import Literal, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .exceptions import AttemptNotFoundError, ExamInProgressError, NotSubmittedError
from .models import Answer, AnswerChange, Attempt, Exam, ExamKey, ExamPaper, Submission
from .schemas import Change, PaperQuestion, QuestionKey, ResultRead, ReviewedQuestion
from .service import look_at, percentage_of, receipt_of, running_exam


async def read_result(db: AsyncSession, student_id: uuid.UUID, attempt_id: uuid.UUID, now: datetime) -> ResultRead:
    """
    Raises:
        AttemptNotFoundError: The student has no such attempt.
        NotSubmittedError: It is still running.
        ExamInProgressError: Another one is, and these solutions would help in it.
    """
    wanted = select(Attempt).where(Attempt.id == attempt_id, Attempt.student_id == student_id)
    if await db.scalar(wanted) is None:
        raise AttemptNotFoundError(f"no attempt {attempt_id}")
    if not await look_at(db, attempt_id, now):
        raise NotSubmittedError(f"attempt {attempt_id} is running")
    other = await running_exam(db, student_id, now)
    if other is not None:
        raise ExamInProgressError(other)

    attempt = await db.get_one(Attempt, attempt_id)
    exam = await db.get_one(Exam, attempt.exam_id)
    version = (attempt.exam_id, attempt.paper_version)
    paper = [PaperQuestion.model_validate(one) for one in (await db.get_one(ExamPaper, version)).questions]
    keys = {name: QuestionKey.model_validate(one) for name, one in (await db.get_one(ExamKey, version)).questions.items()}
    answers = {row.question_id: row for row in await db.scalars(select(Answer).where(Answer.attempt_id == attempt_id))}
    changes: defaultdict[str, list[Change]] = defaultdict(list)
    for row in await db.scalars(
        select(AnswerChange).where(AnswerChange.attempt_id == attempt_id).order_by(AnswerChange.sequence)
    ):
        changes[row.question_id].append(Change(option_id=row.option_id, saved_at=row.saved_at))

    questions = [_review(one, keys[one.id], answers.get(one.id), changes[one.id]) for one in paper]
    submission = await db.get_one(Submission, attempt_id)
    total = sum(one.marks for one in paper)

    return ResultRead(
        exam_id=exam.id,
        title=exam.title,
        subject=exam.subject,
        kind=cast(Literal["lesson", "unit"], exam.kind),
        review_status=cast(Literal["unreviewed", "reviewed"], exam.review_status),
        started_at=attempt.started_at,
        receipt=await receipt_of(db, attempt),
        score=submission.score,
        total_marks=total,
        percentage=percentage_of(submission.score, total),
        correct=submission.correct,
        wrong=submission.answered - submission.correct,
        blank=len(paper) - submission.answered,
        questions=questions,
    )


def _review(question: PaperQuestion, key: QuestionKey, answer: Answer | None, changes: list[Change]) -> ReviewedQuestion:
    chosen = answer.option_id if answer is not None else None
    outcome: Literal["correct", "wrong", "blank"] = "wrong"
    if chosen is None:
        outcome = "blank"
    elif chosen == key.answer:
        outcome = "correct"

    return ReviewedQuestion(
        **question.model_dump(),
        option_id=chosen,
        outcome=outcome,
        answer=key.answer,
        solution=key.solution,
        why_wrong=key.why_wrong.get(chosen) if chosen is not None else None,
        idea=key.idea,
        lesson=key.lesson,
        place=key.place,
        spent_seconds=round(answer.spent_ms / 1000) if answer is not None else 0,
        changes=changes,
    )
