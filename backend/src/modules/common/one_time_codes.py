"""Codes a person reads and types: drawn here, shown once, and stored by their owners as a digest."""

import hashlib
import hmac
import secrets

from ...infrastructure.config.settings import settings

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
"""Crockford's base 32: no letter that reads as a digit."""

CODE_LENGTH = 16
"""80 bits. No number of guesses over the network comes near it, so it needs no slow digest either."""

GROUP = 4
_AS_READ = str.maketrans("OIL٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01101234567890123456789")


def draw_code(purpose: str) -> str:
    """The code of this purpose, always the same one: name the operation in it, so a retry whose answer was lost agrees.

    It comes from the server's key, so it cannot be worked out from what the database holds.
    """
    drawn = hmac.new(settings.SECRET_KEY.encode(), purpose.encode(), hashlib.sha256)
    return _written(int.from_bytes(drawn.digest()))


def random_code() -> str:
    """A code nothing can work out again, the server's key included: for one that whoever holds may use."""
    return _written(secrets.randbits(5 * CODE_LENGTH))


def _written(number: int) -> str:
    code = "".join(ALPHABET[(number >> (5 * place)) & 31] for place in range(CODE_LENGTH))

    return "-".join(code[start : start + GROUP] for start in range(0, CODE_LENGTH, GROUP))


def as_read(typed: str) -> str:
    """What was meant: the hyphens, the case and the kind of digits do not matter."""
    return "".join(typed.upper().translate(_AS_READ).replace("-", "").split())
