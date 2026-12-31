"""A scored attempt by its id, for the receiver of ``ExamScored`` (D200). Reads only, and writes or commits nothing.

The event names the attempt and nobody else, so this answers whose it is. It gives no answer, solution or option: what a
student reads of those stays in ``results``, behind its own checks.
"""

import hashlib
import json
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Answer, Attempt, Exam, ExamKey, ExamPaper, Submission
from .schemas import LessonRef


@dataclass(frozen=True)
class QuestionEvidence:
    question_id: str
    position: int
    """On the paper, from 1."""
    outcome: Literal["correct", "wrong", "blank"]
    idea: str | None
    content_hash: str
    """The same for the same question on another paper."""
    spent_ms: int


@dataclass(frozen=True)
class AttemptEvidence:
    attempt_id: uuid.UUID
    version: int
    student_id: uuid.UUID
    exam_id: str
    title: str
    subject: str
    grade: int
    kind: str
    scope: str
    lesson_book_id: str | None
    lesson_first_page: int | None
    submitted_at: datetime
    score: int
    total_marks: int
    questions: tuple[QuestionEvidence, ...]


def _hash(question: dict[str, Any]) -> str:
    asked = [question["text"], question["figure"], sorted(option["text"] for option in question["options"])]

    return hashlib.sha256(json.dumps(asked, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


async def read_evidence(db: AsyncSession, attempt_id: uuid.UUID) -> AttemptEvidence | None:
    """What a submitted attempt shows, as it is now. ``None`` when there is no such attempt or it still runs."""
    found = await db.execute(
        select(Attempt, Submission, Exam, ExamPaper.questions, ExamKey.questions)
        .join(Submission, Submission.attempt_id == Attempt.id)
        .join(Exam, Exam.id == Attempt.exam_id)
        .join(ExamPaper, (ExamPaper.exam_id == Attempt.exam_id) & (ExamPaper.version == Attempt.paper_version))
        .join(ExamKey, (ExamKey.exam_id == Attempt.exam_id) & (ExamKey.version == Attempt.paper_version))
        .where(Attempt.id == attempt_id)
        .execution_options(populate_existing=True)
    )
    row = found.one_or_none()
    if row is None:
        return None

    attempt, submission, exam, paper, key = row
    answers = {
        answer.question_id: answer
        for answer in await db.execute(
            select(Answer.question_id, Answer.option_id, Answer.spent_ms).where(Answer.attempt_id == attempt_id)
        )
    }
    questions = []
    for position, question in enumerate(paper, start=1):
        answer = answers.get(question["id"])
        chosen = answer.option_id if answer is not None else None
        outcome: Literal["correct", "wrong", "blank"] = "wrong"
        if chosen is None:
            outcome = "blank"
        elif chosen == key[question["id"]]["answer"]:
            outcome = "correct"
        questions.append(
            QuestionEvidence(
                question_id=question["id"],
                position=position,
                outcome=outcome,
                idea=key[question["id"]]["idea"],
                content_hash=_hash(question),
                spent_ms=answer.spent_ms if answer is not None else 0,
            )
        )

    return AttemptEvidence(
        attempt_id=attempt.id,
        version=attempt.version,
        student_id=attempt.student_id,
        exam_id=exam.id,
        title=exam.title,
        subject=exam.subject,
        grade=exam.grade,
        kind=exam.kind,
        scope=exam.scope,
        lesson_book_id=exam.lesson_book_id,
        lesson_first_page=exam.lesson_first_page,
        submitted_at=submission.submitted_at,
        score=submission.score,
        total_marks=sum(question["marks"] for question in paper),
        questions=tuple(questions),
    )


async def lessons_asked(db: AsyncSession, attempt_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, dict[str, LessonRef]]:
    """The lesson each question of these attempts is from, by question id, where the release said it.

    Only submitted ones answer: which lesson a question is from is part of the key (D131).
    """
    found = await db.execute(
        select(Attempt.id, ExamKey.questions)
        .join(Submission, Submission.attempt_id == Attempt.id)
        .join(ExamKey, (ExamKey.exam_id == Attempt.exam_id) & (ExamKey.version == Attempt.paper_version))
        .where(Attempt.id.in_(attempt_ids))
    )

    return {
        attempt_id: {name: LessonRef.model_validate(one["lesson"]) for name, one in key.items() if one.get("lesson")}
        for attempt_id, key in found.tuples()
    }
