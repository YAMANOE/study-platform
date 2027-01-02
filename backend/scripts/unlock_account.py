"""Clear the login lockout an account is held in.

Run it from ``backend/``:

    python scripts/unlock_account.py <username-or-email> --by <owner's username>

It leaves a row in the staff record: which account, when, and the owner named by ``--by``. Nothing here proves that
the owner typed it, because whoever runs it holds the server already.

The lockout is keyed by the identifier each login submitted, so an account can be held
under its username and under its address; both are cleared, with the three tries of every
device that typed them, the student's own among them. The wide count of the address those
logins came from is left alone: it belongs to whoever filled it, and it expires. An address
is matched ignoring case, so one stored before addresses were canonicalised is found; one
stored with whitespace in it is not, and that account's username still names it.

The counters live in the limiter the API uses, so this clears what a running API reads
only while that limiter is shared (``RATE_LIMITER_BACKEND=redis``, or the database
store). With the in-memory backend each API process holds its own, and only a restart
clears them.
"""

import argparse
import asyncio
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from crudauth.ratelimit.constants import LOCKOUT_NAMESPACE  # noqa: E402
from crudauth.utils import canonical_email, canonical_identifier  # noqa: E402
from sqlalchemy import func, or_, select  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from scripts.seed_errors import SeedError  # noqa: E402
from src.infrastructure.auth.lockout import DeviceLockout  # noqa: E402
from src.infrastructure.auth.setup import auth  # noqa: E402
from src.infrastructure.database.initialize import close_database  # noqa: E402
from src.infrastructure.database.registry import import_models  # noqa: E402
from src.infrastructure.database.session import local_session  # noqa: E402
from src.infrastructure.logging import get_logger  # noqa: E402
from src.modules.s01_identity.user.models import User  # noqa: E402
from src.modules.s16_admin.audit import TargetKind, record_action, staff  # noqa: E402

logger = get_logger()


async def _clear(identifier: str) -> None:
    """Clear what the lockout holds under ``identifier``, and read it back.

    Raises:
        SeedError: There is no limiter to clear, it could not be reached, or it still
            holds the lockout.
    """
    lockout = auth.runtime.lockout
    if not isinstance(lockout, DeviceLockout):
        raise SeedError("No login limiter is configured, so there is no lockout to clear.")

    held = canonical_identifier(identifier)
    try:
        await lockout.release(identifier)
        locked_for = await lockout.backend.get_ttl(f"{LOCKOUT_NAMESPACE}:lock:user:{held}")
        failures = await lockout.backend.get_count(f"{LOCKOUT_NAMESPACE}:user:{held}")
    except Exception as error:
        raise SeedError(f"Could not reach the login limiter: {type(error).__name__}") from error

    if locked_for > 0 or failures:
        raise SeedError("The limiter still holds the lock or the failures behind it, so the clear did not land.")


async def unlock_account(identifier: str, by: str) -> tuple[str, ...]:
    """Clear the login lockout on the account ``identifier`` names, for the owner ``by`` names.

    Returns:
        The identifiers whose counters were cleared: the account's username and address.

    Raises:
        SeedError: No account holds that username or address, ``by`` names no owner, the
            database did not answer, or the limiter could not be reached or still holds the
            lockout.
    """
    import_models()

    async with local_session() as session:
        try:
            found = await session.execute(
                select(User.id, User.username, User.email).where(
                    or_(User.username == identifier, func.lower(User.email) == canonical_email(identifier))
                )
            )
            account = found.first()
            owner = await session.scalar(
                select(User.id).where(User.username == by, User.is_superuser.is_(True), User.is_deleted.is_(False))
            )
            if account is None:
                raise SeedError("No account holds that username or address.")
            if owner is None:
                raise SeedError("--by names no owner.")

            # Written first and kept last: no account is freed where the record cannot be written.
            await record_action(session, staff(owner), "account.unlock", on=(TargetKind.ACCOUNT, account.id))
            cleared = (str(account.username), str(account.email))
            for held in cleared:
                await _clear(held)
            await session.commit()
        except SQLAlchemyError as error:
            raise SeedError(f"Could not read the account or write the record: {type(error).__name__}") from error

    logger.info(f"Login lockout cleared for {len(cleared)} identifiers of one account.")

    return cleared


async def main() -> None:
    asked = argparse.ArgumentParser(description="Clear the login lockout an account is held in.")
    asked.add_argument("identifier", help="the account's username or email")
    asked.add_argument("--by", required=True, help="the username of the owner who decided it")
    given = asked.parse_args()

    try:
        await unlock_account(given.identifier, given.by)
    except SeedError as error:
        logger.error(str(error))
        raise SystemExit(1) from error
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
