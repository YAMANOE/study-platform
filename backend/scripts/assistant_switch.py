"""Stop the assistant for every student, or let it run again (D164). Books, videos, practice and exams go on.

Run it from ``backend/``, with the settings of the API it is meant for:

    python scripts/assistant_switch.py stop --by <superuser> --reason "..."
    python scripts/assistant_switch.py run --by <superuser> --reason "..."

It takes effect with the next question. An answer being written is finished.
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
from src.modules.s01_identity.user.models import User  # noqa: E402
from src.modules.s12_agent_ops.service import switch  # noqa: E402


async def switch_assistant(*, stopped: bool, by: str, reason: str) -> str:
    """Answers what to print.

    Raises:
        SeedError: ``by`` is no superuser.
    """
    import_models()
    async with local_session() as db:
        account_id = await db.scalar(select(User.id).where(User.username == by, User.is_superuser.is_(True)))
        if account_id is None:
            raise SeedError(f"{by} is not a superuser.")
        await switch(db, account_id, stopped=stopped, reason=reason)

    return "The assistant is stopped." if stopped else "The assistant runs."


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Stop the assistant for every student, or let it run again.")
    parser.add_argument("to", choices=["stop", "run"])
    parser.add_argument("--by", required=True, help="username of the superuser who decides")
    parser.add_argument("--reason", required=True)
    asked = parser.parse_args(argv)

    try:
        print(await switch_assistant(stopped=asked.to == "stop", by=asked.by, reason=asked.reason[:300]))
    except SeedError as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
