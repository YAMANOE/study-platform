"""Record a proven fault of the platform, which stops the clock of every running exam (D130).

Run it from ``backend/``, with the settings of the API it is meant for:

    python scripts/exam_fault.py open  --from 2026-12-29T10:00:00+03:00 --reason "..." --by NAME
    python scripts/exam_fault.py close --to 2026-12-29T10:12:00+03:00
    python scripts/exam_fault.py record --from ... --to ... --reason "..." --by NAME

Open it before the API and the worker start again after a crash: while it is open no attempt runs out of time. An
attempt handed in before it was recorded is not opened again, and the script says how many there are.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from src.infrastructure.database.initialize import close_database  # noqa: E402
from src.infrastructure.database.registry import import_models  # noqa: E402
from src.infrastructure.database.session import local_session  # noqa: E402
from src.modules.s09_exams.exceptions import FaultError  # noqa: E402
from src.modules.s09_exams.faults import close_fault, open_fault, record_fault  # noqa: E402


def moment(value: str) -> datetime:
    at = datetime.fromisoformat(value)
    if at.tzinfo is None:
        raise argparse.ArgumentTypeError("write the offset too, as in +03:00")

    return at


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Record a proven fault of the platform.")
    parser.add_argument("what", choices=["open", "close", "record"])
    parser.add_argument("--from", dest="start", type=moment)
    parser.add_argument("--to", dest="end", type=moment)
    parser.add_argument("--reason")
    parser.add_argument("--by", help="who proved it")
    asked = parser.parse_args(argv)
    needed = {"open": ("start", "reason", "by"), "close": ("end",), "record": ("start", "end", "reason", "by")}[asked.what]
    if any(getattr(asked, name) is None for name in needed):
        parser.error(f"{asked.what} needs {', '.join({'start': '--from', 'end': '--to'}.get(n, f'--{n}') for n in needed)}")

    import_models()
    now = datetime.now(UTC)
    try:
        async with local_session() as db:
            if asked.what == "open":
                report = await open_fault(db, asked.start, asked.reason, asked.by, now)
            elif asked.what == "close":
                report = await close_fault(db, asked.end, now)
            else:
                report = await record_fault(db, asked.start, asked.end, asked.reason, asked.by, now)
        print(f"Recorded. Running attempts it stops: {report.running}.")
        if report.ran_out:
            print(f"Attempts that had run out in it and are NOT opened again: {report.ran_out}. Someone must look at them.")
    except FaultError as error:
        print(f"Refused: {error}.", file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
