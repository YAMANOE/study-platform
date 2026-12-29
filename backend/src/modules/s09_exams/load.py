"""Load an exam from a JSON file.

    uv run python -m src.modules.s09_exams.load --exam FILE [--unreviewed]

``FILE`` is one ``s07_quality.exam_release.ExamRelease``. It stands in for the approved release S07 will send (D200).
A question without a teacher's approval stops the load (D115, D244). ``--unreviewed`` takes it anyway, for local use:
the exam is then marked, and the student is told.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from ...infrastructure.database.session import dispose_engine, local_session
from ..s07_quality.exam_release import ReleaseError, read_release
from .publish import publish_exam


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load an exam from a JSON file.")
    parser.add_argument("--exam", type=Path, required=True)
    parser.add_argument("--unreviewed", action="store_true", help="take questions no teacher approved (local use only)")
    asked = parser.parse_args(argv)

    try:
        release = read_release(asked.exam)
        async with local_session() as db:
            done = await publish_exam(db, release, allow_unreviewed=asked.unreviewed)
            await db.commit()
        print(f"{release.id}: {done}, {len(release.questions)} questions, {'' if release.approved else 'not '}approved.")
    except ReleaseError as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
