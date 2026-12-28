"""Which browser a session was opened in, so a registered device can be tied to its sessions (D160).

Signing in leaves a random token in a long-lived HttpOnly cookie, and the session records a digest
of it. The digest is taken with the account's id, so two siblings on one tablet have different ones
and nothing stored links their accounts (D157). The token grants nothing: it only recognises.
"""

import hashlib
import re
import secrets

from crudauth import Principal
from crudauth.transports.session.schemas import SessionData
from fastapi import Request, Response

from ..config.settings import settings
from .setup import auth

BROWSER_COOKIE = "browser_id"
BROWSER_COOKIE_MAX_AGE = 400 * 24 * 60 * 60
"""Seconds. 400 days is the longest browsers keep a cookie; each sign-in starts it again."""

BROWSER_METADATA = "browser"
"""Where a session records its browser's key."""

_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def browser_token(request: Request) -> str:
    """The token this browser already carries, or a new one."""
    carried = request.cookies.get(BROWSER_COOKIE, "")

    return carried if _TOKEN.fullmatch(carried) else secrets.token_urlsafe(32)


def remember_browser(response: Response, token: str) -> None:
    """Leave the token in the browser."""
    response.set_cookie(
        BROWSER_COOKIE,
        token,
        max_age=BROWSER_COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.SESSION_SECURE_COOKIES,
        samesite="lax",
    )


def browser_key(token: str, account_id: int) -> str:
    """What is stored for this browser under this account."""
    return hashlib.sha256(f"{account_id}:{token}".encode()).hexdigest()


async def browser_of(principal: Principal) -> str | None:
    """The key of the browser the caller signed in from, if the session recorded one."""
    session_id = principal.metadata.get("session_id")
    session = await auth.sessions.get_session(session_id) if session_id else None

    return session.metadata.get(BROWSER_METADATA) if session else None


async def end_browser_sessions(account_id: int, key: str) -> int:
    """End every session ``account_id`` has open in one browser, and answer how many there were.

    Goes to the session storage rather than through the manager's listing, which answers "none"
    when the storage fails: here a failure has to reach the caller.
    """
    storage = auth.sessions.storage
    ended = 0

    for stored_id in await storage.get_user_sessions(account_id):
        session = await storage.get(stored_id, SessionData)
        if session is not None and session.metadata.get(BROWSER_METADATA) == key:
            ended += await storage.delete(stored_id, user_id=session.user_id)

    return ended
