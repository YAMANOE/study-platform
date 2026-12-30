"""Constants for the user module."""

NAME_MAX_LENGTH = 30
EMAIL_MAX_LENGTH = 254
"""The longest address mail can be sent to. A student without an email cannot sign up, so none may be too long."""
USERNAME_MAX_LENGTH = 32
USERNAME_PATTERN = r"^[a-z0-9_]+$"
PROFILE_IMAGE_URL_MAX_LENGTH = 2048

DEFAULT_PROFILE_IMAGE_URL = "https://profileimageurl.com"
"""The avatar an account is created with, until it or its OAuth provider supplies one."""

ACCOUNT_CHANGED = "AccountChanged"
ACCOUNT_CLOSED = "AccountClosed"
"""Of a student's account, by the student."""

STAFF_ACCOUNT_CREATED = "StaffAccountCreated"
