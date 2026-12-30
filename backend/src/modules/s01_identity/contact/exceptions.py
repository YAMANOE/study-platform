"""Errors about a phone, an email and their codes. None of them carries the address or the code."""

from ...common.exceptions import (
    PermissionDeniedError,
    ResourceExistsError,
    ServiceUnavailableError,
    TooManyRequestsError,
    ValidationError,
)


class PhoneInvalidError(ValidationError):
    public_detail = "Not a Jordanian mobile number."
    code = "phone_invalid"


class EmailInvalidError(ValidationError):
    public_detail = "Not a complete email address."
    code = "email_invalid"


class CodeWrongError(PermissionDeniedError):
    public_detail = "The code is not right."
    code = "code_wrong"

    def __init__(self, attempts_left: int) -> None:
        super().__init__(f"{attempts_left} attempts left")
        self.extra = {"attempts_left": attempts_left}


class CodeExpiredError(ResourceExistsError):
    """Too old, or another was sent after it, or the address changed."""

    public_detail = "The code has expired. Ask for a new one."
    code = "code_expired"


class CodeUsedError(ResourceExistsError):
    public_detail = "This code was already used."
    code = "code_used"


class CodeAttemptsUsedError(ResourceExistsError):
    public_detail = "Too many wrong codes. Ask for a new one."
    code = "code_attempts_used"


class ResendTooSoonError(TooManyRequestsError):
    public_detail = "A code was sent a moment ago. Wait before asking for another."
    code = "resend_too_soon"


class TooManyCodesError(TooManyRequestsError):
    """The same answer whichever limit it was: the sign-up's own, or that of the number or address."""

    public_detail = "Too many codes were asked for. Try again later."
    code = "too_many_codes"


class ContactConfirmedError(ResourceExistsError):
    public_detail = "This was already confirmed."
    code = "contact_already_confirmed"


class PhoneLimitReachedError(ResourceExistsError):
    """Said only to someone who has just proved that the number reaches them."""

    public_detail = "This number already has as many accounts as it may have."
    code = "phone_limit_reached"


class EmailInUseError(ResourceExistsError):
    """Said only to someone who has just proved that the address reaches them."""

    public_detail = "Another account uses this email."
    code = "email_in_use"


class ChannelUnavailableError(ServiceUnavailableError):
    public_detail = "Codes cannot be sent this way now."
    code = "channel_unavailable"
