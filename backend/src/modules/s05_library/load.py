"""Load page records and page images into the library.

    uv run python -m src.modules.s05_library.load --records DIR --pages DIR --book-meta FILE [--solutions FILE] [--hints FILE]
        [--scripture-digests DIR | --scripture-check FILE]

It stands in for the approved release S07 will send (D200) until S07 exists, so every page it writes is
``unreviewed``. ``FILE`` is a JSON list with one ``BookMeta`` per book. The image of a page is
``BOOK-pNNN.png`` in the pages directory, as ``tools/extract_pages.py`` names it.

``trial_lesson`` in a ``BookMeta`` names the subject's trial lesson (D238) by the sheet it starts on. Left out, the book
keeps the one it has; ``null`` takes the mark away. Which lesson it is, is the owners' choice.

The solutions file is optional: a JSON object from question id to ``schemas.Solution``. A question it does not name keeps
the solution it has.

The hints file is optional too, with the same rules: a JSON object from question id to its two hints. Hints are S08's
(D200), which writes them itself, in this transaction.

A record, a solution or a hint in which words of a verse, a hadith or an athar are typed stops the load, and nothing switches
that off (``typed_scripture``). A book of a subject that prints them is refused without ``--scripture-digests``, the digests of
what the books quote. Where those cannot be, ``--scripture-check`` is the result of the same check made elsewhere on these very
files; they are then compared here with the Quran alone.

A pass of that check is not proof. The books of ``LIBRARY_SCRIPTURE_BOOKS`` load only when ``reread.json`` lies beside the
folder of records: ``{"read_by", "reread_by", "looked_at": "page picture", "files": {name: sha256}}``, with every page of
theirs as it is now. Somebody other than the reader has read each of them against its picture, and found no wording.

Everything is checked before anything is written, and one transaction holds the whole load.
"""

import argparse
import asyncio
import hashlib
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.config.settings import settings
from ...infrastructure.database.session import dispose_engine, local_session
from ..common.events import record_event
from ..common.schemas import problem_in, refuse_unencodable_text
from ..s06_content_prep.page_record import PageRecord
from ..s07_quality.protected_wording import JUDGED_ON, LIMIT, SCRIPTURE_SUBJECTS, ProtectedWording
from ..s08_practice.hints import publish_hints
from ..s08_practice.schemas import PreparedHints
from .constants import (
    ACTIVITY_ID_MAX_LENGTH,
    ACTIVITY_ID_PATTERN,
    BOOK_ID_MAX_LENGTH,
    BOOK_ID_PATTERN,
    BOOK_PUBLISHED,
    CURRICULUM_VERSION_MAX_LENGTH,
    PAGE_PUBLISHED,
    PRINTED_NUMBER_MAX_LENGTH,
    SOLUTION_PUBLISHED,
    TITLE_MAX_LENGTH,
    UNREVIEWED,
)
from .exceptions import LoadError
from .explanation import start_of_activity
from .ledger import LEDGER
from .models import BookEdition, BookPage, QuestionSolution
from .schemas import Solution
from .service import list_lessons
from .storage import PageImage, read_png, store_image
from .typed_scripture import typed_in_files


class BookMeta(BaseModel):
    """What the records do not say about their book."""

    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(pattern=BOOK_ID_PATTERN, max_length=BOOK_ID_MAX_LENGTH)]
    title: Annotated[str, Field(min_length=1, max_length=TITLE_MAX_LENGTH)]
    kind: Literal["student_book", "workbook"]
    grade: Literal[11, 12]
    semester: Literal[1, 2]
    page_count: Annotated[int, Field(ge=1)]
    source_file_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    curriculum_version: Annotated[str | None, Field(min_length=1, max_length=CURRICULUM_VERSION_MAX_LENGTH)] = None
    trial_lesson: Annotated[int | None, Field(ge=1)] = None

    def columns(self) -> dict[str, Any]:
        """What is stored as it stands. The trial lesson is looked up in the pages first."""
        return self.model_dump(exclude={"trial_lesson"})


@dataclass
class LoadReport:
    books_added: int = 0
    books_changed: int = 0
    books_unchanged: int = 0
    pages_added: int = 0
    pages_replaced: int = 0
    pages_unchanged: int = 0
    solutions_added: int = 0
    solutions_replaced: int = 0
    solutions_unchanged: int = 0
    hints_added: int = 0
    hints_replaced: int = 0
    hints_unchanged: int = 0


@dataclass(frozen=True)
class _Page:
    book_id: str
    pdf_page: int
    printed_page_number: str | None
    record: dict[str, Any]
    record_hash: str
    image: PageImage


REREAD = "reread.json"


def _refuse_unread(read: list["_Page"], files: list[Path], records: Path) -> None:
    """
    Raises:
        LoadError: A page of a book that prints scripture was not read a second time, by another, as it is now.
    """
    pages = [file for page, file in zip(read, files, strict=True) if page.book_id in settings.LIBRARY_SCRIPTURE_BOOKS]
    if not pages:
        return
    file = records.resolve().parent / REREAD
    try:
        said = json.loads(file.read_bytes())
        reader, second = (" ".join(said[name].split()).casefold() for name in ("read_by", "reread_by"))
        by_another = reader and second and reader != second and said["looked_at"] == JUDGED_ON
        other = [page.name for page in pages if said["files"].get(page.name) != hashlib.sha256(page.read_bytes()).hexdigest()]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise LoadError(f"these pages print verses and hadiths: {REREAD} is needed beside {records.name}") from error
    if not by_another:
        raise LoadError(f"{REREAD}: it has to name the reader and another who read the pages again, on the page picture")
    if other:
        raise LoadError(f"{REREAD}: not read again as they are now: {', '.join(other[:5])} ({len(other)} in all)")


def _problem(error: OSError | ValueError) -> str:
    return str(error) if isinstance(error, OSError) else problem_in(error)


def _read_books(path: Path) -> dict[str, BookMeta]:
    try:
        listed = TypeAdapter(list[BookMeta]).validate_json(path.read_bytes())
    except (OSError, ValidationError) as error:
        raise LoadError(f"{path.name}: {_problem(error)}") from error

    books = {book.id: book for book in listed}
    if len(books) != len(listed):
        raise LoadError(f"{path.name}: a book is listed twice")

    return books


def _read_page(path: Path, pages: Path, books: dict[str, BookMeta]) -> _Page:
    try:
        checked = PageRecord.model_validate_json(path.read_bytes())
        record = checked.model_dump(mode="json")
        refuse_unencodable_text("the record", record)
        source = checked.page
        book = books.get(source.source_name)
        if book is None:
            raise ValueError(f"{source.source_name} is not in the book list")
        if source.file_version != book.source_file_hash:
            raise ValueError("the record was read from another file than the book list names")
        if source.pdf_page_index > book.page_count:
            raise ValueError(f"page {source.pdf_page_index} of a book of {book.page_count}")
        if source.printed_page_number is not None and len(source.printed_page_number) > PRINTED_NUMBER_MAX_LENGTH:
            raise ValueError("the printed page number is too long")
        image = read_png(pages / f"{book.id}-p{source.pdf_page_index:03d}.png")
    except (OSError, ValueError) as error:
        raise LoadError(f"{path.name}: {_problem(error)}") from error

    return _Page(
        book_id=book.id,
        pdf_page=source.pdf_page_index,
        printed_page_number=source.printed_page_number,
        record=record,
        record_hash=_hash_of(record),
        image=image,
    )


def _hash_of(content: dict[str, Any]) -> str:
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

    return hashlib.sha256(canonical.encode()).hexdigest()


QuestionId = Annotated[str, Field(pattern=ACTIVITY_ID_PATTERN, max_length=ACTIVITY_ID_MAX_LENGTH)]


def _read_solutions(path: Path) -> dict[str, Solution]:
    try:
        return TypeAdapter(dict[QuestionId, Solution]).validate_json(path.read_bytes())
    except (OSError, ValidationError) as error:
        raise LoadError(f"{path.name}: {_problem(error)}") from error


def _read_hints(path: Path) -> dict[str, PreparedHints]:
    try:
        return TypeAdapter(dict[QuestionId, PreparedHints]).validate_json(path.read_bytes())
    except (OSError, ValidationError) as error:
        raise LoadError(f"{path.name}: {_problem(error)}") from error


def _refuse_scripture(
    subjects: set[str], records: list[Path], by_id: list[Path], digests: Path | None, check: Path | None
) -> None:
    """
    Raises:
        LoadError: Wording is typed somewhere, or nothing here could tell.
    """
    try:
        if check is not None:
            passed = json.loads(check.read_bytes())["files"]
            other = [
                file.name
                for file in (*records, *by_id)
                if passed.get(file.name) != hashlib.sha256(file.read_bytes()).hexdigest()
            ]
            if other:
                raise LoadError(f"{check.name}: made for other files than these: {', '.join(other[:5])}")
        elif digests is None and subjects & SCRIPTURE_SUBJECTS:
            raise LoadError(f"{', '.join(sorted(subjects & SCRIPTURE_SUBJECTS))}: --scripture-digests is needed")
        found = typed_in_files(records, by_id, ProtectedWording(digests=digests))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise LoadError(f"the check for verses and hadiths could not be made: {type(error).__name__}") from error
    if found:
        raise LoadError("; ".join(f"{name}: {why}" for name, why in sorted(found.items())))


async def load(
    db: AsyncSession,
    *,
    records: Path,
    pages: Path,
    book_meta: Path,
    storage: Path,
    solutions: Path | None = None,
    hints: Path | None = None,
    scripture_digests: Path | None = None,
    scripture_check: Path | None = None,
) -> LoadReport:
    """Validate the files, store the images and write the rows, then commit.

    A page whose record and image are already there is left alone. One that differs is replaced, goes back to
    ``unreviewed`` and gets the next version number. A page with no file in ``records`` stays as it was.

    Raises:
        LoadError: A file is not valid, or does not agree with the others.
    """
    books = _read_books(book_meta)
    files = sorted(records.glob("*.json"))
    read = [_read_page(path, pages, books) for path in files]
    if not read:
        raise LoadError(f"no records in {records}")
    if len({(page.book_id, page.pdf_page) for page in read}) != len(read):
        raise LoadError("two records are for the same page")

    solved = _read_solutions(solutions) if solutions is not None else {}
    hinted = _read_hints(hints) if hints is not None else {}
    subjects = {books[page.book_id].title for page in read}
    by_id = [file for file in (solutions, hints) if file is not None]
    _refuse_scripture(subjects, files, by_id, scripture_digests, scripture_check)
    _refuse_unread(read, files, records)

    for page in read:
        store_image(storage, page.image)

    report = LoadReport()
    try:
        # One load at a time: two would each find a page missing and both insert it.
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("s05_library.load"))))
        for book_id in sorted({page.book_id for page in read}):
            await _write_book(db, books[book_id], report)
        await db.flush()
        for page in read:
            await _write_page(db, page, report)
        await db.flush()
        for book_id in sorted({page.book_id for page in read}):
            await _mark_trial_lesson(db, books[book_id])
        for question_id, solution in solved.items():
            await _write_solution(db, question_id, solution, report)
        await _write_hints(db, hinted, report)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    return report


async def _write_book(db: AsyncSession, meta: BookMeta, report: LoadReport) -> None:
    book = await db.get(BookEdition, meta.id)
    if book is None:
        book = BookEdition(**meta.columns())
        db.add(book)
        report.books_added += 1
    elif book.source_file_hash != meta.source_file_hash:
        raise LoadError(f"{meta.id} was loaded from another file: a new edition needs an id of its own (D45)")
    else:
        changed = {name: value for name, value in meta.columns().items() if getattr(book, name) != value}
        if not changed:
            report.books_unchanged += 1
            return
        for name, value in changed.items():
            setattr(book, name, value)
        book.version += 1
        book.updated_at = datetime.now(UTC)
        report.books_changed += 1

    await record_event(db, LEDGER, BOOK_PUBLISHED, record_id=book.id, record_version=book.version)


async def _mark_trial_lesson(db: AsyncSession, meta: BookMeta) -> None:
    """Store which sheets the trial lesson runs over, as the pages loaded so far say."""
    book = await db.get_one(BookEdition, meta.id)
    first = meta.trial_lesson if "trial_lesson" in meta.model_fields_set else book.trial_first_page
    last = None
    if first is not None:
        lessons = (await list_lessons(db, meta.id)).lessons
        last = next((lesson.last_page for lesson in lessons if lesson.first_page == first), None)
        if last is None:
            raise LoadError(f"the trial lesson of {meta.id}: no loaded lesson starts on page {first}")
        other = await db.scalar(
            select(BookEdition.id).where(
                BookEdition.grade == book.grade,
                BookEdition.title == book.title,
                BookEdition.id != book.id,
                BookEdition.trial_first_page.is_not(None),
            )
        )
        if other is not None:
            raise LoadError(f"{meta.id} and {other} are one subject, which has one trial lesson (D238)")

    if (book.trial_first_page, book.trial_last_page) == (first, last):
        return

    book.trial_first_page, book.trial_last_page = first, last
    book.version += 1
    book.updated_at = datetime.now(UTC)
    await db.flush()
    await record_event(db, LEDGER, BOOK_PUBLISHED, record_id=book.id, record_version=book.version)


async def _write_page(db: AsyncSession, page: _Page, report: LoadReport) -> None:
    content: dict[str, Any] = {
        "printed_page_number": page.printed_page_number,
        "image_file": page.image.file,
        "image_hash": page.image.sha256,
        "image_width": page.image.width,
        "image_height": page.image.height,
        "record": page.record,
        "record_hash": page.record_hash,
    }
    row = await db.get(BookPage, (page.book_id, page.pdf_page))
    if row is None:
        row = BookPage(book_id=page.book_id, pdf_page=page.pdf_page, **content)
        db.add(row)
        report.pages_added += 1
    elif (row.record_hash, row.image_hash) == (page.record_hash, page.image.sha256):
        report.pages_unchanged += 1
        return
    else:
        for name, value in content.items():
            setattr(row, name, value)
        # A teacher reviewed the content that was there, not this one (D244).
        row.review_status = UNREVIEWED
        row.version += 1
        row.updated_at = datetime.now(UTC)
        report.pages_replaced += 1

    record_id = f"{page.book_id}/p{page.pdf_page:03d}"
    await record_event(db, LEDGER, PAGE_PUBLISHED, record_id=record_id, record_version=row.version)


async def _require_unsolved_question(db: AsyncSession, question_id: str, what: str) -> tuple[str, int]:
    """The book and the page of a question the book leaves unsolved."""
    book_id, sheet, _ = question_id.split("/")
    pdf_page = int(sheet[1:])
    page = await db.get(BookPage, (book_id, pdf_page))
    elements = {element["id"]: element for element in page.record["elements"]} if page is not None else {}
    if question_id not in elements or elements[question_id]["type"] != "question":
        raise LoadError(f"{what} for {question_id}, which is not a question of a loaded page")
    if any(element["type"] == "solution_step" and element["parent_id"] == question_id for element in elements.values()):
        raise LoadError(f"{what} for {question_id}, which the book itself solves (D253)")

    return book_id, pdf_page


async def _write_hints(db: AsyncSession, hinted: dict[str, PreparedHints], report: LoadReport) -> None:
    named: dict[str, str] = {}
    for question_id, hints in hinted.items():
        await _require_unsolved_question(db, question_id, "hints are")
        # A question on two pages has an id on each, and a student's work is kept under the first.
        start = await start_of_activity(db, question_id)
        if start in named:
            raise LoadError(f"hints are for {named[start]} and for {question_id}, which are one question")
        named[start] = question_id
        done = await publish_hints(db, start, hints)
        setattr(report, f"hints_{done}", getattr(report, f"hints_{done}") + 1)


async def _write_solution(db: AsyncSession, question_id: str, solution: Solution, report: LoadReport) -> None:
    book_id, pdf_page = await _require_unsolved_question(db, question_id, "a solution is")
    content = solution.model_dump(mode="json")
    content_hash = _hash_of(content)
    row = await db.scalar(select(QuestionSolution).where(QuestionSolution.activity_id == question_id))
    if row is None:
        row = QuestionSolution(
            activity_id=question_id, book_id=book_id, pdf_page=pdf_page, content=content, content_hash=content_hash
        )
        db.add(row)
        report.solutions_added += 1
    elif row.content_hash == content_hash:
        report.solutions_unchanged += 1
        return
    else:
        row.content = content
        row.content_hash = content_hash
        row.version += 1
        row.updated_at = datetime.now(UTC)
        report.solutions_replaced += 1

    await record_event(db, LEDGER, SOLUTION_PUBLISHED, record_id=row.id, record_version=row.version)


async def _run(arguments: argparse.Namespace) -> LoadReport:
    try:
        async with local_session() as db:
            return await load(
                db,
                records=arguments.records,
                pages=arguments.pages,
                book_meta=arguments.book_meta,
                storage=settings.LIBRARY_STORAGE_DIR,
                solutions=arguments.solutions,
                hints=arguments.hints,
                scripture_digests=arguments.scripture_digests,
                scripture_check=arguments.scripture_check,
            )
    finally:
        await dispose_engine()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load page records and page images into the library.")
    parser.add_argument("--records", type=Path, required=True, help="directory of page records (*.json)")
    parser.add_argument("--pages", type=Path, required=True, help="directory of page images (BOOK-pNNN.png)")
    parser.add_argument("--book-meta", type=Path, required=True, help="JSON list describing the books")
    parser.add_argument("--solutions", type=Path, help="JSON object from question id to its solution")
    parser.add_argument("--hints", type=Path, help="JSON object from question id to its two hints")
    compared = parser.add_mutually_exclusive_group()
    compared.add_argument("--scripture-digests", type=Path, help="digests of the verses and hadiths the books quote")
    compared.add_argument("--scripture-check", type=Path, help="the result of the check, made elsewhere on these files")

    try:
        report = asyncio.run(_run(parser.parse_args(argv)))
    except LoadError as error:
        print(f"Nothing was loaded. {error}", file=sys.stderr)
        return 1

    print(
        f"Books: {report.books_added} added, {report.books_changed} changed, {report.books_unchanged} unchanged. "
        f"Pages: {report.pages_added} added, {report.pages_replaced} replaced, {report.pages_unchanged} unchanged. "
        f"Solutions: {report.solutions_added} added, {report.solutions_replaced} replaced, "
        f"{report.solutions_unchanged} unchanged. "
        f"Hints: {report.hints_added} added, {report.hints_replaced} replaced, {report.hints_unchanged} unchanged."
    )
    print(LIMIT)
    if report.pages_added or report.pages_replaced:
        print("Next, the lighter page images: python -m src.modules.s05_library.versions")
        print("And where each page opens: python -m src.modules.s05_library.layouts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
