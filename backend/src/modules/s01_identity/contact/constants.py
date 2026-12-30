"""Constants of the confirmation codes."""

from datetime import timedelta
from enum import StrEnum

CODE_LENGTH = 6
MAX_ATTEMPTS = 5
"""Guesses at one code, right or wrong. After that only a new code helps."""

CODES_PER_SUBJECT = 5
"""In an hour, for one sign-up or one student, over both channels."""
CODES_PER_DESTINATION_HOUR = 8
CODES_PER_DESTINATION_DAY = 12
"""To one number or address, whoever asked. Room for brothers and sisters signing up on the same evening."""

HOUR, DAY = timedelta(hours=1), timedelta(days=1)

KEEP_CODES = DAY
"""A code's row is needed as long as the longest of these limits looks back, and no longer."""

PHONE_LENGTH = 13
PHONE_INPUT_MAX_LENGTH = 40
EMAIL_INPUT_MAX_LENGTH = 320

CODE_ISSUED = "ContactCodeIssued"
CONTACT_CONFIRMED = "ContactConfirmed"


class Channel(StrEnum):
    WHATSAPP = "whatsapp"
    EMAIL = "email"
