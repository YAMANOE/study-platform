"""Student account errors."""

from ...common.exceptions import PermissionDeniedError, ResourceExistsError, ResourceNotFoundError
from .constants import MAX_DEVICES


class UsernameTakenError(ResourceExistsError):
    public_detail = "This username is already taken."
    code = "username_taken"


class StudentNotFoundError(ResourceNotFoundError):
    public_detail = "This account is not a student account."
    code = "student_not_found"


class DeviceLimitReachedError(ResourceExistsError):
    public_detail = f"{MAX_DEVICES} devices are already registered for this account. Remove one to register this one."
    code = "device_limit_reached"


class DeviceAlreadyRegisteredError(ResourceExistsError):
    public_detail = "This device is already registered."
    code = "device_already_registered"


class DeviceNotFoundError(ResourceNotFoundError):
    public_detail = "No such device on this account."
    code = "device_not_found"


class DeviceUnknownError(PermissionDeniedError):
    """The session did not record its browser: it did not come from the password sign-in."""

    public_detail = "Sign in again to register this device."
    code = "sign_in_again"


class PasswordIncorrectError(PermissionDeniedError):
    """403 and not 401, which tells the client that nobody is signed in."""

    public_detail = "The password is incorrect."
    code = "password_incorrect"
