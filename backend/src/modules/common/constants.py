"""Common constants used across the application."""

from collections.abc import Callable

from ...infrastructure.http_exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    HTTPException,
    NotFoundException,
    UnprocessableEntityException,
)
from .exceptions import (
    BadRequestError,
    ContentTooLargeError,
    DomainError,
    PermissionDeniedError,
    PersistenceError,
    ResourceExistsError,
    ResourceNotFoundError,
    ServiceUnavailableError,
    TooManyRequestsError,
    ValidationError,
)

# Generic error message for client-facing responses (never leak internal details)
GENERIC_ERROR_MESSAGE = "Something went wrong. Please try again."
BUSY_MESSAGE = "Too many people are here at once. Try again in a moment."
BUSY_SECONDS = 10
INVALID_REQUEST_MESSAGE = "Invalid request. Please check your input and try again."
SUPPORT_ID_LENGTH = 8

DEFAULT_BATCH_SIZE = 100

EXCEPTION_MAPPING: dict[type[DomainError], Callable[[str], HTTPException]] = {
    BadRequestError: lambda message: BadRequestException(detail="The request is incomplete."),
    ResourceNotFoundError: lambda message: NotFoundException(detail="The requested resource was not found."),
    ResourceExistsError: lambda message: ConflictException(detail="This resource already exists."),
    ValidationError: lambda message: UnprocessableEntityException(detail="The request could not be processed."),
    ContentTooLargeError: lambda message: HTTPException(status_code=413, detail="The request is too large."),
    PermissionDeniedError: lambda message: ForbiddenException(detail="You don't have permission for this action."),
    TooManyRequestsError: lambda message: HTTPException(status_code=429, detail="Too many requests. Try again later."),
    ServiceUnavailableError: lambda message: HTTPException(status_code=503, detail="This is not available now."),
    PersistenceError: lambda message: HTTPException(status_code=500, detail=GENERIC_ERROR_MESSAGE),
}
