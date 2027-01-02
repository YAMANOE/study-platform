"""Taking an approved exam from S07 (D200)."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..s07_quality.exam_check import refuse_scripture
from ..s07_quality.exam_release import ExamRelease, ReleasedQuestion, ReleaseError
from ..s07_quality.protected_wording import ProtectedWording
from .constants import EXAM_PUBLISHED
from .ledger import LEDGER
from .models import Exam, ExamKey, ExamPaper
from .schemas import Figure, LessonRef, PaperOption, PaperQuestion, PlaceRef, QuestionKey


def _paper(question: ReleasedQuestion) -> dict[str, Any]:
    figure = question.figure and Figure(svg=question.figure.svg, description=question.figure.description)

    return PaperQuestion(
        id=question.id,
        text=question.text,
        figure=figure,
        options=[PaperOption(id=option.id, text=option.text) for option in question.options],
        marks=question.marks,
    ).model_dump(mode="json")


def _key(question: ReleasedQuestion) -> dict[str, Any]:
    return QuestionKey(
        answer=question.answer,
        solution=question.solution,
        why_wrong={option.id: option.why_wrong for option in question.options if option.why_wrong},
        idea=question.idea,
        lesson=question.lesson and LessonRef(book_id=question.lesson.book_id, first_page=question.lesson.first_page),
        place=question.place and PlaceRef(**question.place.model_dump()),
    ).model_dump(mode="json")


async def publish_exam(
    db: AsyncSession, release: ExamRelease, *, allow_unreviewed: bool = False
) -> Literal["added", "replaced", "unchanged"]:
    """Store the exam in the caller's transaction.

    Changed content is a new version of the paper. Attempts keep the version they started with, questions, order of
    options and key alike (D131).

    Raises:
        ReleaseError: A question has no teacher's approval, and ``allow_unreviewed`` does not say to take it anyway. Or words
            of the Quran are in it: that much is checked whoever calls. ``load`` compares with the books' passages too.
    """
    if not release.approved and not allow_unreviewed:
        raise ReleaseError(f"{release.id}: every question of an exam needs a teacher's approval first (D115, D244)")

    refuse_scripture(release, ProtectedWording())

    content = release.model_dump(mode="json")
    # Fields added after the first exams were loaded count only where they are used, so an old file is still unchanged.
    if not content["lessons"]:
        del content["lessons"]
    for one in content["questions"]:
        for name in ("lesson", "place"):
            if one[name] is None:
                del one[name]
    content_hash = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    values: dict[str, Any] = {
        "title": release.title,
        "subject": release.subject,
        "grade": release.grade,
        "kind": release.kind,
        "scope": release.scope,
        "lesson_book_id": release.lesson and release.lesson.book_id,
        "lesson_first_page": release.lesson and release.lesson.first_page,
        "lessons": [one.model_dump(mode="json") for one in release.covers],
        "curriculum_version": release.curriculum_version,
        "duration_seconds": release.duration_minutes * 60,
        "counted_by_school": release.counted_by_school,
        "question_count": len(release.questions),
        "total_marks": sum(question.marks for question in release.questions),
        "review_status": "reviewed" if release.approved else "unreviewed",
        "content_hash": content_hash,
    }

    # One at a time: two would each find the exam missing.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("s09_exams.publish"))))
    exam = await db.get(Exam, release.id, populate_existing=True)
    if exam is not None and exam.content_hash == content_hash:
        return "unchanged"

    done: Literal["added", "replaced"] = "added" if exam is None else "replaced"
    if exam is None:
        exam = Exam(id=release.id, **values)
        db.add(exam)
    else:
        for name, value in values.items():
            setattr(exam, name, value)
        exam.version += 1
        exam.updated_at = datetime.now(UTC)
    await db.flush()
    db.add(ExamPaper(exam_id=exam.id, version=exam.version, questions=[_paper(one) for one in release.questions]))
    await db.flush()
    db.add(ExamKey(exam_id=exam.id, version=exam.version, questions={one.id: _key(one) for one in release.questions}))
    await db.flush()
    await record_event(db, LEDGER, EXAM_PUBLISHED, record_id=exam.id, record_version=exam.version)

    return done
