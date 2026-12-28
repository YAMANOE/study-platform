"""Student account errors."""

from ...common.exceptions import ResourceExistsError, ResourceNotFoundError
from .constants import MAX_DEVICES


class UsernameTakenError(ResourceExistsError):
    public_detail = "This username is already taken."
    code = "username_taken"


class StudentNotFoundError(ResourceNotFoundError):
    public_detail = "This account is not a student account."
    code = "student_not_found"


class DeviceLimitReachedError(ResourceExistsError):
    public_detail = f"{MAX_DEVICES} devices are already registered for this account."
    code = "device_limit_reached"
