"""Link tokens: a row's id and a signature over it.

Nothing secret is stored: neither in the row, nor in the operation's stored answer, which is replayed to a retry.
"""

import base64
import hashlib
import hmac
import uuid

from ....infrastructure.config.settings import settings

GIVE = "consent"
WITHDRAW = "consent/withdraw"
"""What a token is good for, and the path of the page that reads it. A token for one is no token for the other."""


def _signature(purpose: str, row_id: uuid.UUID) -> bytes:
    return hmac.new(settings.SECRET_KEY.encode(), f"{purpose}:{row_id}".encode(), hashlib.sha256).digest()


def token_for(purpose: str, row_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(row_id.bytes + _signature(purpose, row_id)).decode()


def link_for(purpose: str, row_id: uuid.UUID) -> str:
    """The address to send. The token is in the fragment, which browsers do not send, so no server logs it."""
    return f"{settings.FRONTEND_URL.rstrip('/')}/{purpose}#{token_for(purpose, row_id)}"


def id_from(purpose: str, token: str) -> uuid.UUID | None:
    """The row a token names, or ``None`` when we never signed it for this purpose."""
    try:
        raw = base64.b64decode(token, altchars=b"-_", validate=True)
        row_id = uuid.UUID(bytes=raw[:16])
    except ValueError:
        return None

    return row_id if hmac.compare_digest(raw[16:], _signature(purpose, row_id)) else None
