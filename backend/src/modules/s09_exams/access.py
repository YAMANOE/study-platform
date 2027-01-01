"""The question other modules ask: does this student have an exam under way? (D20, D131, D278)

No page of a book, hint, explanation or solution opens before the submission. ``no_exam_running`` guards a route that
gives one. ``has_running_exam`` only looks.
"""

from fastapi import Depends

from ...infrastructure.dependencies import AsyncSessionDep
from ..s01_identity.student.routes import CurrentStudentDep
from .clock import NowDep
from .exceptions import ExamInProgressError
from .service import has_running_exam, running_exam

__all__ = ["has_running_exam", "no_exam_running"]


async def _refuse(caller: CurrentStudentDep, db: AsyncSessionDep, now: NowDep) -> None:
    attempt_id = await running_exam(db, caller.student.id, now)
    if attempt_id is not None:
        raise ExamInProgressError(attempt_id)


no_exam_running = Depends(_refuse)
"""In a route's ``dependencies``: 409 ``exam_in_progress`` while an attempt runs, with its id and an Arabic message.

Name it before ``require_study_device``. It can hand in an exam whose time ran out, which commits, and the place that
``require_study_device`` holds for a write lasts only until the next commit.
"""
