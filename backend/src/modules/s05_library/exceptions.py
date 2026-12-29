"""Library errors."""

from ..common.exceptions import DomainError, ResourceNotFoundError


class BookNotFoundError(ResourceNotFoundError):
    public_detail = "No such book."
    code = "book_not_found"


class LessonNotFoundError(ResourceNotFoundError):
    public_detail = "No lesson known here starts on this page."
    code = "lesson_not_found"


class PageNotPreparedError(ResourceNotFoundError):
    public_detail = "This page is not prepared yet."
    code = "page_not_prepared"


class ActivityNotFoundError(ResourceNotFoundError):
    public_detail = "No such activity."
    code = "activity_not_found"


class NoSolutionError(ResourceNotFoundError):
    public_detail = "This question has no solution."
    code = "no_solution"


class LoadError(DomainError):
    """Something in the files given to the loader is wrong. Nothing was written to the database."""
