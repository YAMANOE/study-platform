"""Load an exam from a JSON file.

    uv run python -m src.modules.s09_exams.load --exam FILE --scripture-digests DIR (--ledger FILE | --unreviewed)

``FILE`` is one ``s07_quality.exam_release.ExamRelease``. It stands in for the approved release S07 will send (D200).
A question without a teacher's approval stops the load (D115, D244), and so does an exam whose ``exam_sha256`` has no line
with full use in the ledger (``docs/api-question-bank.md``). ``--unreviewed`` asks for neither, on a developer's machine alone:
the exam is then marked, and the student is told. Words of a verse or a hadith, or what looks like some, stop any exam.
"""

import argparse
import asyncio
import hashlib
import sys
from collections.abc import Sequence
from pathlib import Path

from ...infrastructure.config.base import EnvironmentOption
from ...infrastructure.config.settings import settings
from ...infrastructure.database.session import dispose_engine, local_session
from ..s07_quality.exam_release import ExamRelease, ReleaseError, read_release
from ..s07_quality.exceptions import QuestionLoadError
from ..s07_quality.protected_wording import LIMIT, SCRIPTURE_SUBJECTS, ProtectedWording
from ..s07_quality.question_files import vouched_for
from ..s07_quality.question_rules import Grant
from ..s10_assistant.arabic import STRANGE
from .publish import publish_exam

DEVELOPMENT = (EnvironmentOption.DEVELOPMENT, EnvironmentOption.LOCAL)


def check_wording(release: ExamRelease, wording: ProtectedWording) -> None:
    """
    Raises:
        ReleaseError: A text holds what may be words of a verse or a hadith. No checker's word lets it pass here.
    """
    parts = {"exam": {"title": release.title, "scope": release.scope}, **{one.id: one.fields() for one in release.questions}}
    near = release.subject in SCRIPTURE_SUBJECTS
    found = [
        name
        for name, fields in parts.items()
        if wording.look(fields, of=name, near=near) or any(map(STRANGE.search, fields.values()))
    ]
    if found:
        raise ReleaseError(f"{release.id}: words of a verse or a hadith, or what looks like some, in {', '.join(found)} (D258)")


def check_ledger(exam: Path, ledger: Path | None) -> None:
    """
    Raises:
        ReleaseError: Nobody vouches for this file as an exam.
    """
    if ledger is None:
        raise ReleaseError("an exam is read only with the ledger that vouches for it: --ledger is needed")
    try:
        grant, _ = vouched_for(ledger, "exam_sha256", {"exam_sha256": hashlib.sha256(exam.read_bytes()).hexdigest()})
    except QuestionLoadError as error:
        raise ReleaseError(str(error)) from error
    if grant is not Grant.FULL:
        raise ReleaseError("the ledger gives this exam for practice only")


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load an exam from a JSON file.")
    parser.add_argument("--exam", type=Path, required=True)
    parser.add_argument("--unreviewed", action="store_true", help="take questions no teacher approved (local use only)")
    parser.add_argument("--ledger", type=Path, help="who wrote and who checked, with the exam's hash")
    parser.add_argument("--scripture-digests", type=Path, required=True, help="digests of what the books quote")
    asked = parser.parse_args(argv)

    try:
        release = read_release(asked.exam)
        if not asked.unreviewed:
            check_ledger(asked.exam, asked.ledger)
        elif settings.ENVIRONMENT not in DEVELOPMENT:
            raise ReleaseError("--unreviewed is for a developer's machine")
        check_wording(release, ProtectedWording(digests=asked.scripture_digests))
        async with local_session() as db:
            done = await publish_exam(db, release, allow_unreviewed=asked.unreviewed)
            await db.commit()
        print(
            f"{release.id}: {done}, {len(release.questions)} questions, {'' if release.approved else 'not '}approved. {LIMIT}"
        )
    except (ReleaseError, OSError, ValueError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
