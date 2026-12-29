"""Consent errors."""

from ...common.exceptions import PermissionDeniedError, ResourceExistsError, ResourceNotFoundError
from .constants import ADULT_AGE


class ConsentLinkInvalidError(ResourceNotFoundError):
    """Never issued, or changed on the way."""

    public_detail = "This link is not valid."
    code = "consent_link_invalid"


class ConsentLinkExpiredError(ResourceNotFoundError):
    public_detail = "This link has expired. The student can create another."
    code = "consent_link_expired"


class ConsentLinkUsedError(ResourceExistsError):
    public_detail = "This link was already used."
    code = "consent_link_used"


class ConsentAlreadyGivenError(ResourceExistsError):
    public_detail = "Consent was already given for this student."
    code = "consent_already_given"


class ConsentTextChangedError(ResourceExistsError):
    """The person read an earlier wording. They have to read this one before agreeing."""

    public_detail = "The text changed since it was read. Read it again."
    code = "consent_text_changed"


class NoConsentError(ResourceNotFoundError):
    public_detail = "There is no consent to withdraw."
    code = "no_consent"


class GuardianConsentRequiredError(PermissionDeniedError):
    public_detail = f"Under {ADULT_AGE}, a guardian has to consent."
    code = "guardian_consent_required"
