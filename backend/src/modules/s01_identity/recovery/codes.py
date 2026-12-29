"""Recovery codes: made here, shown once, and stored as a digest."""

import hashlib
import hmac
import uuid

from ....infrastructure.config.settings import settings

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
"""Crockford's base 32: no letter that reads as a digit."""

CODE_LENGTH = 16
"""80 bits. No number of guesses over the network comes near it, so it needs no slow digest either."""

GROUP = 4
_AS_READ = str.maketrans("OIL٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01101234567890123456789")


def code_for(student_id: uuid.UUID, operation_id: uuid.UUID) -> str:
    """The code this operation issues. A retry whose first answer was lost gets the same one.

    It comes from the server's key, so it cannot be worked out from what the database holds.
    """
    drawn = hmac.new(settings.SECRET_KEY.encode(), f"recovery-code:{student_id}:{operation_id}".encode(), hashlib.sha256)
    number = int.from_bytes(drawn.digest())
    code = "".join(ALPHABET[(number >> (5 * place)) & 31] for place in range(CODE_LENGTH))

    return "-".join(code[start : start + GROUP] for start in range(0, CODE_LENGTH, GROUP))


def digest_of(student_id: uuid.UUID, typed: str) -> str:
    """What is stored, and compared with. The hyphens, the case and the kind of digits do not matter."""
    code = "".join(typed.upper().translate(_AS_READ).replace("-", "").split())

    return hashlib.sha256(f"{student_id}:{code}".encode()).hexdigest()
