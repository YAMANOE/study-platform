"""Errors of signing up."""

from ...common.exceptions import ResourceExistsError, ResourceNotFoundError


class SignupNotFoundError(ResourceNotFoundError):
    """Never ours, over its hour, or finished. One answer for all three."""

    public_detail = "This sign-up is not open any more. Start again."
    code = "signup_not_found"


class ContactNotConfirmedError(ResourceExistsError):
    public_detail = "Confirm the code first."
    code = "contact_not_confirmed"
