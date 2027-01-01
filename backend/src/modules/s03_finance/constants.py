"""Constants for activation codes (D247)."""

from enum import StrEnum

CODE_ISSUED = "ActivationCodeIssued"
CODE_USED = "ActivationCodeUsed"
CODE_REVOKED = "ActivationCodeRevoked"
BATCH_ISSUED = "CodeBatchIssued"
BATCH_ACTIVATED = "CodeBatchActivated"
BATCH_STOPPED = "CodeBatchStopped"

TRANSFER_REF_MAX_LENGTH = 60
REASON_MAX_LENGTH = 300
TAIL_LENGTH = 4
"""How much of a code is kept in sight, to tell one from another."""
TYPED_MAX_LENGTH = 60
MAX_MONTHS = 12

# Codes of a batch belong to whoever holds them, like cash. No document gives these numbers: the owners decide.
LABEL_MAX_LENGTH = 80
BATCH_MAX_CODES = 200
BATCH_CODES_A_DAY = 500
BATCH_MAX_DAYS = 365
BATCH_DAYS = 90


class CodeState(StrEnum):
    """Read from the dates, never stored, so no job has to run for a code to end on time."""

    UNUSED = "unused"
    USED = "used"
    REVOKED = "revoked"
    EXPIRED = "expired"
