"""Load an exam from a JSON file.

    uv run python -m src.modules.s09_exams.load --exam FILE --ledger FILE --scripture-digests DIR
    uv run python -m src.modules.s09_exams.load --exam FILE --unreviewed

``FILE`` is one ``s07_quality.exam_release.ExamRelease``. It stands in for the approved release S07 will send (D200), and
goes when exams are built from the bank's exam stock (D279).

An exam for students needs all of it: a name on every question (D115, D244), a line of the ledger for this very file, and a
comparison with the verses and hadiths of its lessons. ``--unreviewed`` is for a developer's machine alone, and the exam is
then marked and the student is told.
"""

import argparse
import asyncio
import hashlib
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.config.settings import settings
from ...infrastructure.database.session import dispose_engine, local_session
from ..s01_identity.contact.senders import in_development
from ..s05_library.exceptions import BookNotFoundError, LessonNotFoundError
from ..s05_library.service import require_lesson
from ..s07_quality.exam_check import refuse_scripture, refuse_unvouched
from ..s07_quality.exam_release import ExamRelease, ReleaseError, parse_release
from ..s07_quality.protected_wording import ProtectedWording
from .publish import publish_exam


async def _pages_of(db: AsyncSession, release: ExamRelease) -> dict[str, list[str]]:
    """The pages of each question's lesson, or of every lesson of the exam when it names none."""
    pages: dict[tuple[str, int], list[str]] = {}
    for lesson in release.covers:
        try:
            found = await require_lesson(db, lesson.book_id, lesson.first_page)
        except (BookNotFoundError, LessonNotFoundError) as error:
            raise ReleaseError(f"{release.id}: {error}") from error
        pages[lesson.book_id, lesson.first_page] = [
            f"{lesson.book_id}/p{page:03d}" for page in range(found.first_page, found.last_page + 1)
        ]
    if not pages:
        raise ReleaseError(f"{release.id}: it names no lesson, so there are no pages to compare it with")

    everything = [page for one in pages.values() for page in one]
    found_for = {}
    for question in release.questions:
        own = pages[question.lesson.book_id, question.lesson.first_page] if question.lesson is not None else everything
        place = [f"{question.place.book_id}/p{question.place.page:03d}"] if question.place is not None else []
        found_for[question.id] = [*own, *place]

    return found_for


async def load(
    db: AsyncSession, exam: Path, *, ledger: Path | None = None, digests: Path | None = None, unreviewed: bool = False
) -> str:
    """Check the file and store the exam. Commits.

    Raises:
        ReleaseError: Something is missing or wrong. Nothing was stored.
    """
    try:
        content = exam.read_bytes()
    except OSError as error:
        raise ReleaseError(f"{exam.name}: {error}") from error
    release = parse_release(content, exam.name)
    if unreviewed:
        if not in_development():
            raise ReleaseError(f"--unreviewed is for development only, and ENVIRONMENT is {settings.ENVIRONMENT.value}")
        # Whatever names stand in the file, nobody vouched for it.
        release = release.without_approval()
    else:
        if ledger is None or digests is None:
            raise ReleaseError("an exam for students needs --ledger and --scripture-digests")
        refuse_unvouched(ledger, hashlib.sha256(content).hexdigest())
        try:
            wording = ProtectedWording.from_files(digests, None)
        except (OSError, ValueError) as error:
            raise ReleaseError(f"{digests}: {error}") from error
        refuse_scripture(release, wording, await _pages_of(db, release))
    done = await publish_exam(db, release, allow_unreviewed=unreviewed)
    await db.commit()

    return f"{release.id}: {done}, {len(release.questions)} questions, {'not ' if unreviewed else ''}approved."


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load an exam from a JSON file.")
    parser.add_argument("--exam", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, help="who wrote it, who checked it, and that it may be an exam")
    parser.add_argument("--scripture-digests", type=Path, help="the digests of the verses and hadiths the books print")
    parser.add_argument("--unreviewed", action="store_true", help="a developer's machine only: mark it as not approved")
    asked = parser.parse_args(argv)

    try:
        async with local_session() as db:
            print(await load(db, asked.exam, ledger=asked.ledger, digests=asked.scripture_digests, unreviewed=asked.unreviewed))
    except ReleaseError as error:
        print(f"Nothing was loaded. {error}", file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
