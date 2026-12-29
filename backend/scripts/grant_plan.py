"""Give a student a plan, or end the one they have, without the staff screens.

Run it from ``backend/``, with the settings of the API it is meant for:

    python scripts/grant_plan.py <username> <basic|plus|pro> --by <staff-username> [--days 30]
    python scripts/grant_plan.py <username> none --by <staff-username>

It is the administrative grant of ``POST /entitlements/grants`` and its revocation, with the same rules, events and
record of who did it: ``--by`` names an account that holds the permission. A database without one gets its first from
``scripts/create_first_superuser.py``.

A plan opens nothing before consent (D246), and this gives none: consent comes from a guardian or from a student of 18
or more, on the student's own page.
"""

import argparse
import asyncio
import sys
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from scripts.seed_errors import SeedError  # noqa: E402
from src.infrastructure.auth.authorization import load_permissions  # noqa: E402
from src.infrastructure.database.initialize import close_database  # noqa: E402
from src.infrastructure.database.registry import import_models  # noqa: E402
from src.infrastructure.database.session import local_session  # noqa: E402
from src.modules.common.exceptions import DomainError  # noqa: E402
from src.modules.s01_identity.consent.service import has_consent  # noqa: E402
from src.modules.s01_identity.student.models import Student  # noqa: E402
from src.modules.s01_identity.user.models import User  # noqa: E402
from src.modules.s04_entitlements import service  # noqa: E402
from src.modules.s04_entitlements.catalogue import Plan  # noqa: E402
from src.modules.s04_entitlements.constants import EntitlementState  # noqa: E402
from src.modules.s04_entitlements.permissions import EntitlementPermission  # noqa: E402
from src.modules.s04_entitlements.schemas import EntitlementGrant, EntitlementRevoke  # noqa: E402

NO_PLAN = "none"
REASON = "scripts/grant_plan.py"


async def _staff_account(db: AsyncSession, username: str, permission: EntitlementPermission) -> int:
    found = (await db.execute(select(User.id, User.is_superuser).where(User.username == username))).one_or_none()
    if found is None:
        raise SeedError(f"No account is called {username}.")
    if permission not in await load_permissions(db, found.id, is_superuser=found.is_superuser):
        raise SeedError(f"{username} does not hold {permission}.")

    return int(found.id)


async def grant_plan(username: str, plan: Plan | None, *, by: str, days: int = 30) -> str:
    """Grant the plan from now, or end the current one when ``plan`` is ``None``. Answers what to print.

    Raises:
        SeedError: No such student or staff account, or the grant was refused.
    """
    import_models()
    async with local_session() as db:
        permission = EntitlementPermission.GRANT if plan else EntitlementPermission.REVOKE
        account_id = await _staff_account(db, by, permission)
        student_id = await db.scalar(
            select(Student.id).join(User, User.id == Student.account_id).where(User.username == username)
        )
        if student_id is None:
            raise SeedError(f"No student is called {username}.")

        try:
            if plan is None:
                held = (await service.read_history(db, student_id)).entitlements
                current = next((one for one in held if one.state is EntitlementState.ACTIVE), None)
                if current is None:
                    raise SeedError(f"{username} has no plan now.")
                await service.revoke(db, account_id, current.id, uuid.uuid4(), EntitlementRevoke(reason=REASON))
                return f"{username} has no plan now. It was {current.plan.label}."

            asked = EntitlementGrant(
                student_id=student_id, plan=plan, ends_at=datetime.now(UTC) + timedelta(days=days), reason=REASON
            )
            granted = (await service.grant(db, account_id, uuid.uuid4(), asked)).body
        except DomainError as error:
            raise SeedError(f"Refused: {error}. End the plan they have with '{NO_PLAN}' first.") from error

        said = f"{username} has {plan.label} until {granted['ends_at']}."
        if not await has_consent(db, student_id):
            said += " It opens nothing yet: there is no consent on the account."

        return said


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Give a student a plan, or end the one they have.")
    parser.add_argument("username", help="the student's username")
    parser.add_argument("plan", choices=[*Plan, NO_PLAN], help=f"{NO_PLAN} ends the plan they have now")
    parser.add_argument("--by", required=True, help="username of the staff account that grants it")
    parser.add_argument("--days", type=int, default=30, choices=range(1, 367), metavar="1-366")
    asked = parser.parse_args(argv)

    try:
        print(
            await grant_plan(asked.username, None if asked.plan == NO_PLAN else Plan(asked.plan), by=asked.by, days=asked.days)
        )
    except SeedError as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
