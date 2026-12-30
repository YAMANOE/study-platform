"""One stored form for a phone number and for an email address."""

import re

from crudauth.utils import canonical_email
from email_validator import EmailNotValidError, validate_email

from ..user.constants import EMAIL_MAX_LENGTH
from .exceptions import EmailInvalidError, PhoneInvalidError

WESTERN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

_SEPARATORS = re.compile(r"[\s()\-.\u200e\u200f\u202a-\u202e\u2066-\u2069]")
"""What people and phones put between the digits, the invisible direction marks of a copied number included."""

_JORDANIAN_MOBILE = re.compile(r"(?:(?:\+|00)?962)?0?(7[789][0-9]{7})")


def jordanian_mobile(typed: str) -> str:
    """``0791234567``, ``+962 79 123 4567`` and ``٠٧٩١٢٣٤٥٦٧`` are one number, stored as ``+962791234567``.

    Raises:
        PhoneInvalidError: It is not a Jordanian mobile number.
    """
    found = _JORDANIAN_MOBILE.fullmatch(_SEPARATORS.sub("", typed.translate(WESTERN_DIGITS)))
    if found is None:
        raise PhoneInvalidError("not a Jordanian mobile number")

    return f"+962{found[1]}"


def personal_email(typed: str) -> str:
    """The address as it is stored and compared: trimmed and in lower case.

    Raises:
        EmailInvalidError: It is not an address, or is longer than the column.
    """
    try:
        validate_email(typed.strip(), check_deliverability=False)
    except EmailNotValidError as error:
        # Its message quotes the address.
        raise EmailInvalidError("not an email address") from error

    email: str = canonical_email(typed)
    if len(email) > EMAIL_MAX_LENGTH:
        raise EmailInvalidError("longer than an address may be")

    return email
