"""User errors."""

from ...common.exceptions import ResourceExistsError, ResourceNotFoundError


class UserNotFoundError(ResourceNotFoundError):
    """Raised when a user cannot be found."""

    public_detail = "User not found."


class UserExistsError(ResourceExistsError):
    """Raised when attempting to create a user with an existing email or username."""

    public_detail = "A user with this email or username already exists."


class EmailAlreadyRegisteredError(UserExistsError):
    """Raised when a new account names an address that already has one.

    Only staff create accounts here, so they are told; it answers as the conflict it inherits from.
    """
