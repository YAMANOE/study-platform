"""Student account errors."""

from ...common.exceptions import PermissionDeniedError, ResourceExistsError, ResourceNotFoundError
from .constants import MAX_DEVICES


class UsernameTakenError(ResourceExistsError):
    public_detail = "This username is already taken."
    code = "username_taken"


class StudentNotFoundError(ResourceNotFoundError):
    public_detail = "This account is not a student account."
    code = "student_not_found"


class NoFieldInGradeError(ResourceExistsError):
    public_detail = "Only a student of grade 12 has a field."
    code = "no_field_in_grade"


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


class PasswordRequiredError(PermissionDeniedError):
    public_detail = "Type the password to end other sessions: use /students/me/sessions."
    code = "password_required"


class AccountPasswordRequiredError(PermissionDeniedError):
    """The account may be open on the family's tablet: having it open is not enough to change or close it."""

    public_detail = "Type the password to change or close the account."
    code = "password_required"


class SessionNotFoundError(ResourceNotFoundError):
    public_detail = "No such session on this account. It may have ended."
    code = "session_not_found"


class AnotherAccountError(ResourceExistsError):
    """The page that asked belongs to one student, and another is signed in on this browser now (D157)."""

    public_detail = "Another account is signed in on this browser now."
    code = "another_account"
    extra = {"message": "فُتح حساب آخر على هذا الجهاز، فأُقفل هذا الحساب. بدّل الحساب لتكمل."}
