"""The administration's own way in, apart from the students'.

Staff powers belong to a session opened here, and last ``ADMIN_SESSION_MINUTES``. An owner who signs in where students do
has an ordinary account there: ``dependencies`` takes the flag off the principal, and ``authorization`` finds no grants.

Between the password and the session there is room for a second step. While ``ADMIN_SECOND_STEP`` is on, the password
leaves a signed note in a cookie and opens no session, so nothing but the second step can read it. That step is not built:
it is to call ``account_waiting`` and then ``open_admin_session``. Until then, turning the setting on keeps everyone out.
"""

import base64
import hashlib
import hmac
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any

from crudauth import Principal
from crudauth.transports.session.useragent import parse_user_agent
from fastapi import Request, Response

from ..config.settings import settings
from .browser import BROWSER_METADATA, browser_key, browser_token, device_name, remember_account, remember_browser
from .setup import auth, session_transport

UNTIL_METADATA = "admin_until"
"""Where a session opened here records when it stops being one. Other sessions have none."""

WAITING_COOKIE = "admin_waiting"
WAITING_SECONDS = 300


@dataclass(frozen=True)
class AdminDevice:
    """What a member of staff is working from."""

    name: str
    browser_key: str


acting_device: ContextVar[AdminDevice | None] = ContextVar("acting_device", default=None)
"""The device of the staff session this request came with, for the record of what was done."""


async def _admin_until(principal: Principal) -> datetime | None:
    """When the session stops being one of the administration, or ``None`` when it was not opened here."""
    if UNTIL_METADATA in principal.metadata:
        known: datetime = principal.metadata[UNTIL_METADATA]
        return known

    session = await auth.sessions.get_session(principal.metadata.get("session_id") or "")
    if session is None or UNTIL_METADATA not in session.metadata:
        return None
    acting_device.set(AdminDevice(device_name(session.device_info), session.metadata[BROWSER_METADATA]))

    return datetime.fromisoformat(session.metadata[UNTIL_METADATA])


async def came_by_the_admin_door(principal: Principal) -> bool:
    """Whether the session was opened here and its time is not over. Another kind of credential has limits of its own."""
    if principal.transport != "session":
        return True
    until = await _admin_until(principal)

    return until is not None and datetime.now(UTC) < until


async def without_powers_elsewhere(principal: Principal) -> Principal:
    """The principal as its door allows: the owner's flag holds only here. Costs a student's request nothing."""
    if not principal.is_superuser or principal.transport != "session":
        return principal
    until = await _admin_until(principal)
    if until is None or datetime.now(UTC) >= until:
        return replace(principal, is_superuser=False)

    return replace(principal, metadata={**principal.metadata, UNTIL_METADATA: until})


async def open_admin_session(request: Request, response: Response, user: Any) -> dict[str, Any]:
    """Open the session, once every step has been passed. It never outlives the browser's window."""
    token = browser_token(request)
    account_id = auth.repo.user_id(user)
    device = AdminDevice(
        device_name(parse_user_agent(request.headers.get("user-agent", "")).model_dump()), browser_key(token, account_id)
    )
    until = datetime.now(UTC) + timedelta(minutes=settings.ADMIN_SESSION_MINUTES)
    signed_in = await session_transport.complete_login(
        request,
        response,
        user,
        {
            "metadata": {
                "login_type": "admin",
                "username": auth.repo.get(user, "username"),
                BROWSER_METADATA: device.browser_key,
                UNTIL_METADATA: until.isoformat(),
            }
        },
    )
    remember_browser(response, token)
    remember_account(request, response, token, user)
    response.delete_cookie(WAITING_COOKIE)
    acting_device.set(device)

    return {**signed_in, "ends_at": until}


def _signature(note: str) -> bytes:
    return hmac.new(settings.SECRET_KEY.encode(), f"admin-waiting:{note}".encode(), hashlib.sha256).digest()


def wait_for_the_second_step(response: Response, account_id: int) -> None:
    """Leave word that this account's password was right a moment ago. It signs nobody in."""
    note = f"{account_id}:{int((datetime.now(UTC) + timedelta(seconds=WAITING_SECONDS)).timestamp())}"
    response.set_cookie(
        WAITING_COOKIE,
        f"{note}:{base64.urlsafe_b64encode(_signature(note)).decode()}",
        max_age=WAITING_SECONDS,
        httponly=True,
        secure=settings.SESSION_SECURE_COOKIES,
        samesite="strict",
    )


def account_waiting(request: Request) -> int | None:
    """The account whose password was just right in this browser, or ``None`` when there is none or its time is over."""
    try:
        account_id, until, signed = request.cookies.get(WAITING_COOKIE, "").split(":")
        genuine = hmac.compare_digest(base64.b64decode(signed, altchars=b"-_"), _signature(f"{account_id}:{until}"))
    except ValueError:
        return None

    return int(account_id) if genuine and datetime.now(UTC).timestamp() < int(until) else None
