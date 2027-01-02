"""Errors about the bank of generated questions."""

from ..common.exceptions import ResourceExistsError, ResourceNotFoundError


class QuestionNotFoundError(ResourceNotFoundError):
    public_detail = "The bank has no such question."
    code = "question_not_found"


class NotConfirmedError(ResourceExistsError):
    """Only what a student could be given is withdrawn."""

    public_detail = "This question is not in use, so there is nothing to withdraw."
    code = "question_not_in_use"


class QuestionLoadError(Exception):
    """The files as a whole cannot be read. Nothing was loaded."""
