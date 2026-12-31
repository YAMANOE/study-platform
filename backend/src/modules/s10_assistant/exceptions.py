"""Errors of the assistant. One a student can meet carries an Arabic ``message`` to show as it is."""

import uuid

from ..common.exceptions import (
    ContentTooLargeError,
    ResourceExistsError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from . import wording


class ConversationNotFoundError(ResourceNotFoundError):
    """Also for another student's."""

    public_detail = "No such conversation."
    code = "conversation_not_found"


class MessageNotFoundError(ResourceNotFoundError):
    public_detail = "No such message."
    code = "message_not_found"


class PreferenceNotFoundError(ResourceNotFoundError):
    public_detail = "Nothing of this is remembered."
    code = "preference_not_found"


class SubjectNotFoundError(ResourceNotFoundError):
    public_detail = "No such subject."
    code = "subject_not_found"


class HeldQuestionNotFoundError(ResourceNotFoundError):
    public_detail = "No such question is kept."
    code = "held_question_not_found"


class AnswerInProgressError(ResourceExistsError):
    """One answer at a time in a conversation. The same operation id reads this one back when it is done."""

    public_detail = "An answer is being written in this conversation."
    code = "answer_in_progress"

    def __init__(self, message_id: uuid.UUID) -> None:
        super().__init__(f"answer {message_id} is pending")
        self.extra = {"message_id": str(message_id)}


class NoAnswerError(ServiceUnavailableError):
    """The model failed. Nothing was charged, and the same operation id may be sent again."""

    public_detail = "The assistant could not answer. Nothing was charged."
    code = "assistant_failed"

    def __init__(self, message_id: uuid.UUID) -> None:
        super().__init__(f"answer {message_id} failed")
        self.extra = {"message": wording.FAILED, "message_id": str(message_id)}


class BodyTooLargeError(ContentTooLargeError):
    public_detail = "The question is too long."
    code = "question_too_long"
