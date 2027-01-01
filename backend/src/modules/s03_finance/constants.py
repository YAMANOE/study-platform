"""Constants for activation codes (D247)."""

from enum import StrEnum

CODE_ISSUED = "ActivationCodeIssued"
CODE_USED = "ActivationCodeUsed"
CODE_REVOKED = "ActivationCodeRevoked"

TRANSFER_REF_MAX_LENGTH = 60
REASON_MAX_LENGTH = 300
TAIL_LENGTH = 4
"""How much of a code is kept in sight, to tell one from another."""
TYPED_MAX_LENGTH = 60
MAX_MONTHS = 12


class CodeState(StrEnum):
    """Read from the dates, never stored, so no job has to run for a code to end on time."""

    UNUSED = "unused"
    USED = "used"
    REVOKED = "revoked"
    EXPIRED = "expired"
