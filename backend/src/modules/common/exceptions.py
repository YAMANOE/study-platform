"""Domain exception classes for business logic errors.

The status code comes from the closest base class in ``EXCEPTION_MAPPING``; a
feature chooses the client-facing message by setting ``public_detail`` on its own
subclass, so the mapping never has to name a feature's errors.
"""

from collections.abc import Mapping
from typing import Any, ClassVar


class DomainError(Exception):
    """Base class for all domain-specific errors."""

    public_detail: ClassVar[str | None] = None
    code: ClassVar[str | None] = None
    """A stable name for the failure, sent beside ``detail`` so a client never matches on the sentence."""
    extra: Mapping[str, Any] = {}
    """More fields for the answer, set on the instance. Only what this caller may read, as plain JSON values."""


class BadRequestError(DomainError):
    """Raised when a request lacks something the route needs before it reads the body."""

    pass


class ResourceNotFoundError(DomainError):
    """Raised when a requested resource cannot be found."""

    pass


class ResourceExistsError(DomainError):
    """Raised when attempting to create a resource that already exists."""

    pass


class ValidationError(DomainError):
    """Raised when data validation fails."""

    pass


class ContentTooLargeError(DomainError):
    """Raised when a request's body is larger than its route accepts."""

    pass


class PermissionDeniedError(DomainError):
    """Raised when a user attempts an action they don't have permission for."""

    pass


class PersistenceError(DomainError):
    """Raised when a write the caller is entitled to make doesn't come back from the database."""

    pass


class TooManyRequestsError(DomainError):
    """Raised when a limit that belongs to a record, and not to the caller's address, is used up."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"again in {retry_after}s")
        self.extra = {"retry_after": retry_after}


class ServiceUnavailableError(DomainError):
    """Raised when something outside the program that the request needs is not there."""

    pass
