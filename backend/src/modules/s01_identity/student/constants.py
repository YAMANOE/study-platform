"""Constants for student accounts."""

from datetime import timedelta
from enum import StrEnum

MAX_DEVICES = 3
"""Registered devices per student (D160)."""

DEVICE_NAME_MAX_LENGTH = 60
DISPLAY_NAME_MIN_LENGTH = 2
"""The same limits the base puts on a name, so an edit there accepts what registration accepted."""

TRACK_MAX_LENGTH = 60


class AccountKind(StrEnum):
    """Whether a real student is behind the account. Nothing but ``real`` is counted in any figure (D178)."""

    REAL = "real"
    DEMO = "demo"
    TEST = "test"


FAMILY_PHONE_MAX_LENGTH = 16

WATERMARK_CODE_PREFIX = "ط-"
WATERMARK_CODE_DIGITS = 7
WATERMARK_CODE_LENGTH = len(WATERMARK_CODE_PREFIX) + WATERMARK_CODE_DIGITS

STUDENT_REGISTERED = "StudentRegistered"
ACCOUNT_MARKED = "StudentAccountMarked"
FIELD_CHANGED = "StudentFieldChanged"
DEVICE_REGISTERED = "DeviceRegistered"
DEVICE_REMOVED = "DeviceRemoved"
SESSIONS_ENDED = "SessionsEnded"
"""Its record is the student: which sessions they were is not kept."""

STUDENT_HEADER = "X-Student-Id"
"""Whose page is asking. A tab left open by one sibling must not act in the other's account (D157)."""

ACTIVITY_PRECISION = timedelta(minutes=1)
"""How far behind a device's last activity may be. Writing it on every request would cost more."""
