"""Exam errors. An error whose answer carries more than a code sets it in ``extra``."""

import uuid
from datetime import datetime

from ..common.exceptions import ResourceExistsError, ResourceNotFoundError
from .schemas import Receipt, RunningExam, StoredAnswer


class ExamNotFoundError(ResourceNotFoundError):
    public_detail = "No such exam."
    code = "exam_not_found"


class AttemptNotFoundError(ResourceNotFoundError):
    """Also for another student's attempt."""

    public_detail = "No such attempt."
    code = "attempt_not_found"


class NoSuchOptionError(ResourceNotFoundError):
    public_detail = "This paper has no such question or option."
    code = "no_such_option"


class AttemptExistsError(ResourceExistsError):
    """One attempt for each student and exam. The answer names it, so that the student goes on with it."""

    public_detail = "You have an attempt at this exam."
    code = "attempt_exists"

    def __init__(self, attempt_id: uuid.UUID) -> None:
        super().__init__(f"attempt {attempt_id} exists")
        self.extra = {"attempt_id": str(attempt_id)}


class OtherDeviceError(ResourceExistsError):
    """Another device holds the attempt. This one is told what is saved, and nothing of the paper (D160)."""

    public_detail = "This attempt is open on another device."
    code = "attempt_on_other_device"

    def __init__(self, attempt_id: uuid.UUID, answered: int, last_saved_at: datetime | None) -> None:
        super().__init__(f"attempt {attempt_id} is on another device")
        self.extra = {
            "attempt_id": str(attempt_id),
            "answered": answered,
            "last_saved_at": last_saved_at.isoformat() if last_saved_at else None,
        }


class AttemptSubmittedError(ResourceExistsError):
    """It arrived after the submission, and changed nothing. The receipt says what was handed in."""

    public_detail = "This attempt was submitted. The change was not counted."
    code = "attempt_submitted"

    def __init__(self, receipt: Receipt) -> None:
        super().__init__(f"attempt {receipt.attempt_id} was submitted")
        self.extra = {"receipt": receipt.model_dump(mode="json")}


class ExamInProgressError(ResourceExistsError):
    """The book, hints, solutions and explanations wait for the submission (D20, D131, D278)."""

    public_detail = "An exam is under way. The book, hints, explanations and solutions open after it is submitted."
    code = "exam_in_progress"

    def __init__(self, attempt_id: uuid.UUID) -> None:
        super().__init__(f"attempt {attempt_id} is running")
        self.extra = RunningExam(attempt_id=attempt_id).model_dump(mode="json")


class NotSubmittedError(ResourceExistsError):
    public_detail = "The result opens after the exam is submitted."
    code = "not_submitted"


class StaleAnswerError(ResourceExistsError):
    """A later choice is stored already (D212). The answer carries it."""

    public_detail = "A later choice is already saved."
    code = "stale_answer"

    def __init__(self, stored: StoredAnswer) -> None:
        super().__init__(f"stale answer to {stored.question_id}")
        self.extra = {"answer": stored.model_dump(mode="json")}


class FaultError(ResourceExistsError):
    """The fault cannot be recorded as it was given."""
