"""crudauth composition root.

A single module-level ``auth`` singleton wired over the existing ``User`` model.
It is constructed here, not in the lifespan, because routers and ``current_user``
dependencies reference it at import time; the lifespan only opens and closes its
connections via ``auth.initialize()`` / ``auth.shutdown()`` (see ``app_factory``).

Wires the session transport (sessions + CSRF + escalating login lockout) over the
configured session backend, whatever other transports the wiring selected, the limiter
behind the login lockout, the password policy, the email recovery flows over the sender the
wiring chose, and every OAuth provider whose credentials are configured. The session
transport comes first, so a request carrying both a cookie and another credential is its
session. ``SESSION_BACKEND=database`` hands crudauth the database store, which then also
holds the one-time-token and OAuth-state stores. Sudo is intentionally not configured: no
route gates on it.
"""

from typing import Any

from crudauth import (
    AuthHooks,
    CookieConfig,
    CRUDAuth,
    EmailConfig,
    HookContext,
    NewUserContext,
    OAuthCredentials,
    SessionTransport,
)
from crudauth.constants import DEFAULT_FRESH_SIGN_IN_SECONDS
from sqlalchemy.ext.asyncio import AsyncSession

from ...modules.s01_identity.contact.after_email_change import record_the_confirmed_email
from ...modules.s01_identity.recovery.after_reset import void_the_recovery_code
from ...modules.s01_identity.user.constants import NAME_MAX_LENGTH
from ...modules.s01_identity.user.models import User
from ...wiring.email import EMAIL_SENDER
from ...wiring.transports import EXTRA_TRANSPORTS
from ..composition import Lifecycle
from ..config.enums import SessionBackend
from ..config.settings import settings
from ..database.session import async_session
from .audit import record_a_lockout, record_a_refused_login
from .evictions import end_every_session_through
from .limiter import build_rate_limiter, rate_limiter_redis_client
from .lockout import DeviceLockout
from .oauth_profile import refresh_the_provider_profile
from .password_policy import password_policy
from .store import database_store

OAUTH_PREFIX = f"{settings.API_PREFIX}/v1/auth/oauth"
OAUTH_PROVIDERS = ("google", "github")
"""The providers this project reads credentials for, each named as crudauth registers it."""


def _absolute_timeout_hours() -> int | None:
    """``SESSION_ABSOLUTE_TIMEOUT_HOURS``, or ``None`` where no cap is configured.

    Raises:
        ValueError: The setting is below one hour, which would expire every session as
            soon as it was created.
    """
    hours = settings.SESSION_ABSOLUTE_TIMEOUT_HOURS
    if hours is not None and hours < 1:
        raise ValueError(f"SESSION_ABSOLUTE_TIMEOUT_HOURS={hours!r} isn't supported; leave it unset for no cap.")

    return hours


def _fresh_sign_in_seconds() -> int:
    """``FRESH_SIGN_IN_SECONDS``, or crudauth's own default where the setting is unset.

    crudauth reads ``0`` as "never fresh", which would close its ``/set-password`` and
    passwordless MFA enrolment to every caller.

    Raises:
        ValueError: The setting is below one second, which no sign-in could satisfy.
    """
    seconds = settings.FRESH_SIGN_IN_SECONDS
    if seconds is None:
        return DEFAULT_FRESH_SIGN_IN_SECONDS

    if seconds < 1:
        raise ValueError(f"FRESH_SIGN_IN_SECONDS={seconds!r} isn't supported; leave it unset to ask for nothing.")

    return seconds


def _session_backend() -> SessionBackend:
    """The backend ``SESSION_BACKEND`` names.

    Raises:
        ValueError: The setting names a backend crudauth has no store for.
    """
    try:
        return SessionBackend(settings.SESSION_BACKEND)
    except ValueError as unsupported:
        supported = ", ".join(repr(backend.value) for backend in SessionBackend)
        raise ValueError(f"SESSION_BACKEND={settings.SESSION_BACKEND!r} isn't supported; use {supported}.") from unsupported


def _session_transport() -> SessionTransport:
    """Cookie sessions on ``SESSION_BACKEND``, on their own Redis database when Redis-backed."""
    backend = _session_backend()
    return SessionTransport(
        backend=backend.value,
        redis_url=settings.SESSION_REDIS_URL if backend == SessionBackend.REDIS else None,
        csrf=settings.CSRF_ENABLED,
        max_sessions_per_user=settings.MAX_SESSIONS_PER_USER,
        session_timeout_minutes=settings.SESSION_TIMEOUT_MINUTES,
        absolute_timeout_hours=_absolute_timeout_hours(),
        cleanup_interval_minutes=settings.SESSION_CLEANUP_INTERVAL_MINUTES,
    )


def _new_user_fields(context: NewUserContext) -> dict[str, Any]:
    """The columns crudauth doesn't fill for an account it creates: the display name."""
    return {"name": context.suggested_name[:NAME_MAX_LENGTH]}


def _oauth_providers() -> dict[str, OAuthCredentials]:
    """Every provider crudauth ships whose client id and secret are both configured."""
    configured = {}
    for provider in OAUTH_PROVIDERS:
        client_id = getattr(settings, f"OAUTH_{provider.upper()}_CLIENT_ID")
        client_secret = getattr(settings, f"OAUTH_{provider.upper()}_CLIENT_SECRET")
        if client_id and client_secret:
            configured[provider] = OAuthCredentials(client_id=client_id, client_secret=client_secret)

    return configured


session_transport = _session_transport()
_end_the_sessions = end_every_session_through(session_transport)


async def _after_email_changed(user: dict[str, Any], *, db: AsyncSession, context: HookContext) -> None:
    """End the account's sessions, then keep a student's record of the address right."""
    await _end_the_sessions(user, db=db, context=context)
    await record_the_confirmed_email(user, db=db, context=context)


async def _after_a_refused_login(identifier: str, *, user: dict[str, Any] | None, reason: str, context: HookContext) -> None:
    await record_a_refused_login(identifier, user=user, reason=reason, context=context)
    if isinstance(auth.runtime.lockout, DeviceLockout) and context.ip_address is not None:
        await auth.runtime.lockout.record_wrong(context.ip_address)


email_config = EmailConfig(sender=EMAIL_SENDER, frontend_url=settings.FRONTEND_URL.rstrip("/"))

auth = CRUDAuth(
    session=async_session,
    user_model=User,
    SECRET_KEY=settings.SECRET_KEY,
    cookies=CookieConfig(secure=settings.SESSION_SECURE_COOKIES),
    transports=[session_transport, *EXTRA_TRANSPORTS],
    database_store=database_store if _session_backend() == SessionBackend.DATABASE else None,
    rate_limiter=build_rate_limiter(),
    trusted_proxy_hops=settings.TRUSTED_PROXY_HOPS,
    fresh_sign_in_seconds=_fresh_sign_in_seconds(),
    hooks=AuthHooks(
        on_login_failed=_after_a_refused_login,
        on_lockout=record_a_lockout,
        on_oauth_login=refresh_the_provider_profile,
        on_after_password_reset=void_the_recovery_code,
        on_after_email_changed=_after_email_changed,
    ),
    password_policy=password_policy,
    new_user_fields=_new_user_fields,
    email=email_config,
    oauth=_oauth_providers() or None,
    redirect_base_url=settings.OAUTH_REDIRECT_BASE_URL.rstrip("/"),
    oauth_paths={
        "prefix": OAUTH_PREFIX,
        "authorize_path": "/{provider}",
        "callback_path": "/callback/{provider}",
    },
    oauth_response_mode="redirect",
)

auth.runtime.lockout = DeviceLockout(
    auth.runtime.rate_limiter,
    max_attempts=settings.LOGIN_MAX_ATTEMPTS,
    account_attempts=settings.LOGIN_MAX_ATTEMPTS_ACCOUNT,
    address_attempts=settings.LOGIN_MAX_ATTEMPTS_ADDRESS,
    attempt_window_seconds=settings.LOGIN_ATTEMPT_WINDOW_SECONDS,
    lockout_base_seconds=settings.LOGIN_LOCKOUT_BASE_SECONDS,
    lockout_max_seconds=settings.LOGIN_LOCKOUT_MAX_SECONDS,
)


async def _close_limiter_client() -> None:
    await rate_limiter_redis_client.aclose()


lifecycle = Lifecycle("accounts", startup=auth.initialize, shutdown=(auth.shutdown, _close_limiter_client))
