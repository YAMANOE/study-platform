"""Which browser a session was opened in, so a registered device can be tied to its sessions (D160).

Signing in leaves a random token in a long-lived HttpOnly cookie, and the session records a digest
of it. The digest is taken with the account's id, so two siblings on one tablet have different ones
and nothing stored links their accounts (D157). The token grants nothing: it only recognises.
"""

import hashlib
import hmac
import re
import secrets
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from crudauth import Principal
from crudauth.transports.session.schemas import SessionData
from fastapi import Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..config.settings import settings
from .lockout import known_device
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


KNOWN_COOKIE = "known_here"
"""The accounts this browser signed in to, as marks that only the server can make, and that name nobody."""
KNOWN_ACCOUNTS = 10


def _mark(token: str, user: Any) -> str:
    """Of this browser and this account, by its number, and only until its password changes: whoever had the old one
    keeps no tries."""
    text = f"known-device:{token}:{auth.repo.user_id(user)}:{auth.repo.get(user, 'hashed_password')}"

    return hmac.new(settings.SECRET_KEY.encode(), text.encode(), hashlib.sha256).hexdigest()[:32]


async def check_password(db: AsyncSession, identifier: str, password: str, request: Request) -> Any:
    """``auth.authenticate_password``, which also says to the lockout whether this browser is known to the account."""
    marks = [one for one in request.cookies.get(KNOWN_COOKIE, "").split(".") if one]
    # Without a mark there is nothing to look up, and a browser that is locked out costs the database nothing.
    user = await auth.repo.resolve_login(db, identifier) if marks else None
    mark = _mark(request.cookies.get(BROWSER_COOKIE, ""), user) if user is not None else None
    known = mark is not None and any(hmac.compare_digest(mark.encode(), one.encode()) for one in marks)
    asked = known_device.set(mark if known else None)
    try:
        return await auth.authenticate_password(db, identifier, password, request=request)
    finally:
        known_device.reset(asked)


async def remember_after_new_password(db: AsyncSession, request: Request, response: Response, username: str) -> None:
    """Whoever set the new password proved that the account is theirs: their browser is known, and no other is now."""
    user = await auth.repo.resolve_login(db, username)
    if user is None:
        return
    await db.refresh(user)
    token = browser_token(request)
    remember_browser(response, token)
    remember_account(request, response, token, user)


def remember_account(request: Request, response: Response, token: str, user: Any) -> None:
    """After a sign-in: this browser is known to the account, whichever of its names is typed."""
    mark = _mark(token, user)
    kept = [one for one in request.cookies.get(KNOWN_COOKIE, "").split(".") if one and one != mark]
    response.set_cookie(
        KNOWN_COOKIE,
        ".".join([mark, *kept][:KNOWN_ACCOUNTS]),
        max_age=BROWSER_COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.SESSION_SECURE_COOKIES,
        samesite="lax",
    )


def browser_key(token: str, account_id: int) -> str:
    """What is stored for this browser under this account."""
    return hashlib.sha256(f"{account_id}:{token}".encode()).hexdigest()


@dataclass(frozen=True)
class SessionBrowser:
    """The browser a live session was opened in."""

    key: str
    name: str
    """What to call it until the student names it, read from what the browser says of itself."""


@dataclass(frozen=True)
class OpenSession:
    """One live session of an account. ``handle`` names it and signs nobody in."""

    handle: str
    browser_key: str | None
    browser_name: str
    signed_in_at: datetime
    last_activity_at: datetime


def device_name(device: Mapping[str, Any]) -> str:
    """«هاتف، Chrome»: the kind of device and the browser, as far as they are known."""
    kind = (
        "هاتف"
        if device.get("is_mobile")
        else "تابلت"
        if device.get("is_tablet")
        else "حاسوب"
        if device.get("is_pc")
        else "جهاز"
    )
    browser = str(device.get("browser") or "")

    # A browser writes this itself, and it is shown and stored: keep it short.
    return f"{kind}، {browser[:30]}" if browser and browser not in ("Unknown", "Other") else kind


async def session_browser(session_id: str | None) -> SessionBrowser | None:
    """The browser of a session that is live now, or ``None`` when it ended or recorded none."""
    session = await auth.sessions.get_session(session_id) if session_id else None
    key = session.metadata.get(BROWSER_METADATA) if session else None

    return SessionBrowser(key, device_name(session.device_info)) if session and key else None


async def browser_of(principal: Principal) -> str | None:
    """The key of the browser the caller signed in from, if the session recorded one."""
    browser = await session_browser(principal.metadata.get("session_id"))

    return browser.key if browser else None


async def open_sessions(account_id: int) -> list[OpenSession]:
    """Every live session of an account, the last one used first.

    Goes to the session storage rather than through the manager's listing, which answers "none"
    when the storage fails: here a failure has to reach the caller.
    """
    storage = auth.sessions.storage
    found = []
    for handle in await storage.get_user_sessions(account_id):
        session = await storage.get(handle, SessionData)
        if session is not None:
            key = session.metadata.get(BROWSER_METADATA)
            found.append(OpenSession(handle, key, device_name(session.device_info), session.created_at, session.last_activity))

    return sorted(found, key=lambda session: session.last_activity_at, reverse=True)


async def end_sessions(account_id: int, handles: Iterable[str]) -> int:
    """End these sessions of ``account_id``, and answer how many there were. A failure reaches the caller."""
    storage = auth.sessions.storage
    ended = 0
    for handle in handles:
        ended += await storage.delete(handle, user_id=account_id)

    return ended


async def end_browser_sessions(account_id: int, key: str) -> int:
    """End every session ``account_id`` has open in one browser, and answer how many there were."""
    return await end_sessions(
        account_id, [session.handle for session in await open_sessions(account_id) if session.browser_key == key]
    )


async def make_room(account_id: int, spared: str | None, replaced: str | None) -> None:
    """End the sessions used longest ago until one more fits, and not the newest one of the browser ``spared``.

    crudauth does the same when it opens a session, and would push out whichever is the oldest. That can be the
    student's study, or their exam, on a device that lost its connection: signing in elsewhere must not end it (D160).
    ``replaced`` is the session cookie the sign-in came with, whose session it takes the place of.
    """
    going = auth.sessions.session_handle(replaced) if replaced else None
    sessions = [session for session in await open_sessions(account_id) if session.handle != going]
    excess = len(sessions) - settings.MAX_SESSIONS_PER_USER + 1
    if excess <= 0:
        return

    kept = next((session for session in sessions if spared is not None and session.browser_key == spared), None)
    oldest = [session.handle for session in reversed(sessions) if session is not kept]
    await end_sessions(account_id, oldest[:excess])
