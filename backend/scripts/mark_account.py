"""Say that an account is a real student's, a demo or a test, so that no figure counts the last two.

Run it from ``backend/``, with the settings of the API it is meant for:

    python scripts/mark_account.py <username> <real|demo|test>
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from sqlalchemy import select  # noqa: E402

from scripts.seed_errors import SeedError  # noqa: E402
from src.infrastructure.database.initialize import close_database  # noqa: E402
from src.infrastructure.database.registry import import_models  # noqa: E402
from src.infrastructure.database.session import local_session  # noqa: E402
from src.modules.s01_identity.student.constants import AccountKind  # noqa: E402
from src.modules.s01_identity.student.models import Student  # noqa: E402
from src.modules.s01_identity.student.service import mark_account  # noqa: E402
from src.modules.s01_identity.user.models import User  # noqa: E402


async def mark(username: str, kind: AccountKind) -> str:
    """
    Raises:
        SeedError: No student is called that.
    """
    import_models()
    async with local_session() as db, db.begin():
        student_id = await db.scalar(
            select(Student.id).join(User, User.id == Student.account_id).where(User.username == username)
        )
        if student_id is None:
            raise SeedError(f"No student is called {username}.")
        await mark_account(db, student_id, kind)

    return f"{username} is marked {kind}."


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Mark an account as real, demo or test.")
    parser.add_argument("username")
    parser.add_argument("kind", type=AccountKind, choices=list(AccountKind))
    asked = parser.parse_args(argv)

    try:
        print(await mark(asked.username, asked.kind))
    except SeedError as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
