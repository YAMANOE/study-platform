"""Load a set of generated questions with the independent checker's verdicts.

    uv run python -m src.modules.s07_quality.load_questions --generated DIR [--checked DIR --ledger FILE [--full]]
        [--name NAME] [--scripture-digests DIR] [--page-records DIR] [--stock practice|exam] [--report FILE]
    uv run python -m src.modules.s07_quality.load_questions --generated DIR --checked DIR --hashes

``--generated`` holds the generator's ``generated.json`` and its figures, ``--checked`` the checker's ``compare.json`` and
``summary.json``. Both are outside the repository, and stay there. Without ``--checked`` every new question waits.
``--ledger`` holds a line of JSON for each folder a checker handed back: the two agents, who recorded it, the hashes of
the files, and ``use``: ``practice_only``, which is also what a line without it means, or ``full``, which counts only when
whoever loads says ``--full`` too. ``--hashes`` prints the hashes for such a line and loads nothing.
A question that quotes a verse or a hadith is held, and its words are not stored. The whole Quran is always compared with.
``--scripture-digests`` holds the digests of what the books quote, hadiths above all (``docs/scripture-digests.md``);
a set of Arabic or of Islamic education is refused without them. ``--page-records`` holds page records that still have
marked wording in them.

A record that breaks a rule is refused alone, with the reason. The rest goes in one transaction. The operation id is a
digest of what the run decided, so the same files loaded again change nothing. A question that says something new gets
another version, and the versions before stay.

S06 keeps what the questions say (D200) and writes it itself, in this transaction.
"""

import argparse
import asyncio
import hashlib
import json
import sys
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.database.session import dispose_engine, local_session
from ..common.schemas import problem_in
from ..s05_library.schemas import LessonRead
from ..s05_library.service import list_books, list_lessons, list_pages
from ..s06_content_prep import question_bank
from ..s06_content_prep.question_content import RUN_NAME_MAX_LENGTH, WITHHELD, Candidate, ProtectedPlace, Stored
from ..s10_assistant.arabic import STRANGE
from .exceptions import QuestionLoadError
from .models import QuestionLoad, QuestionRelease
from .protected_wording import LIMIT, SCRIPTURE_SUBJECTS, SPECIALIST_SUBJECTS, Found, ProtectedWording
from .question_files import (
    CheckedSet,
    GeneratedRecord,
    GeneratedSet,
    Verdict,
    hashes_of,
    is_question_id,
    read_checked,
    read_generated,
)
from .question_gate import hold, in_use, judged_with, latest_load_of, record_decision, replace_reveals
from .question_rules import Decision, Grant, OptionsOnly, Reason, State, Stock, Use, Why, decide
from .schemas import CheckEvidence, LoadReport, NotAsChecked, ReasonRead, Refused, as_reasons

NAMESPACE = uuid.UUID("5c0f5d0e-6d0b-5f0e-9d52-6f7a1c8a2b10")


class RefusedError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class _Book:
    title: str
    lessons: list[LessonRead]
    sheet_of: dict[int, int]
    """The sheet each printed page number is on."""

    def lesson_of(self, sheet: int) -> LessonRead | None:
        return next((one for one in self.lessons if one.first_page <= sheet <= one.last_page), None)

    def sheets(self, record: GeneratedRecord) -> list[int]:
        missing = [page for page in record.printed_pages if page not in self.sheet_of]
        if missing:
            raise RefusedError("page_not_in_library", f"{record.book}: {', '.join(map(str, missing))}")

        return [self.sheet_of[page] for page in record.printed_pages]


@dataclass(frozen=True)
class _Judged:
    candidate: Candidate
    decision: Decision
    evidence: CheckEvidence
    from_checker: bool


async def _read_book(db: AsyncSession, book_id: str, title: str) -> _Book:
    pages = (await list_pages(db, book_id)).pages
    numbers = ((one.printed_page_number or "", one.page) for one in reversed(pages))
    printed = {int(number): page for number, page in numbers if number.isdecimal()}

    return _Book(title, (await list_lessons(db, book_id)).lessons, printed)


def _lessons_by_label(records: Sequence[GeneratedRecord], book: _Book) -> dict[int | str, LessonRead]:
    """The library's lesson for each lesson the generator names without a unit: the one most of its pages are in."""
    votes: dict[int | str, Counter[int]] = {}
    for record in records:
        if record.unit is None and record.lesson is not None:
            for page in record.printed_pages:
                lesson = book.lesson_of(book.sheet_of.get(page, 0))
                if lesson is not None:
                    votes.setdefault(record.lesson, Counter())[lesson.first_page] += 1
    starting = {lesson.first_page: lesson for lesson in book.lessons}

    return {label: starting[found.most_common(1)[0][0]] for label, found in votes.items()}


def _lesson_for(record: GeneratedRecord, book: _Book, sheets: list[int], labels: dict[int | str, LessonRead]) -> LessonRead:
    if record.lesson is not None and record.unit is not None:
        named = (str(record.unit), str(record.lesson))
        lesson = next((one for one in book.lessons if (one.unit_number, one.lesson_number) == named), None)
    elif record.lesson is not None:
        lesson = labels.get(record.lesson)
    else:
        # A question of a mixed paper belongs where the last thing it needs is taught (D86).
        lesson = next((found for sheet in reversed(sheets) if (found := book.lesson_of(sheet))), None)
    if lesson is None:
        raise RefusedError("lesson_not_in_library", f"{record.book}: no such lesson")

    return lesson


class _Sieve:
    """Everything one set is judged by."""

    def __init__(
        self, generated: GeneratedSet, checked: CheckedSet | None, books: dict[str, _Book], wording: ProtectedWording
    ) -> None:
        self._set, self._checked, self._books, self._wording = generated, checked, books, wording
        self._labels = {
            book_id: _lessons_by_label([one for one in generated.records if one.book == book_id and _has_pages(one)], book)
            for book_id, book in books.items()
        }
        self._order: dict[str, tuple[str, int, int, int]] = {}
        """Where each question of the set stands: its book, its lesson, its path and its place there."""
        self._stale: set[str] = set()
        self._cleared: dict[str, frozenset[str]] = {}
        """What the checker of this set calls chance, by the digests of the words."""
        self.suspected: set[str] = set()
        """Held for words that may be everyday language: no finding, so nothing else of them is taken away."""

    def place(self, record: GeneratedRecord) -> tuple[list[int], LessonRead]:
        """
        Raises:
            RefusedError: The library has no such book, page or lesson, or another question stands there.
        """
        book = self._books.get(record.book)
        if book is None:
            raise RefusedError("book_not_in_library", record.book)
        try:
            sheets = book.sheets(record)
        except ValueError as error:
            raise RefusedError("shape", f"book_page: {error}") from error
        lesson = _lesson_for(record, book, sheets, self._labels[record.book])
        place = (record.book, lesson.first_page, record.path, record.sequence)
        taken = next((other for other, one in self._order.items() if one == place), None)
        if taken is not None:
            raise RefusedError("order", f"it has the place of {taken} in the lesson (D66)")
        if record.depends_on is not None and not self._comes_before(record.depends_on, place):
            raise RefusedError("order", "it depends on a question that is not before it in the lesson (D66)")
        self._order[record.id] = place

        return sheets, lesson

    def give_up_place(self, question_id: str) -> None:
        self._order.pop(question_id, None)

    def _comes_before(self, question_id: str, place: tuple[str, int, int, int]) -> bool:
        other = self._order.get(question_id)

        return other is not None and other[:2] == place[:2] and other < place

    def forget_verdicts_of(self, question_ids: set[str]) -> None:
        """The checker's file was read for another version of these."""
        self._stale = question_ids

    def candidate(self, record: GeneratedRecord, sheets: list[int], lesson: LessonRead) -> Candidate:
        """
        Raises:
            RefusedError: It is not a question of the shape the bank holds.
        """
        verdict = self._verdict_on(record)
        try:
            record.generator_reasons()
            content = record.content(self._set.drawings)
        except ValueError as error:
            raise RefusedError("shape", problem_in(error)) from error
        fields = {**content.fields(), "skill": record.skill, "difficulty": record.difficulty}
        strange = [name for name, text in fields.items() if STRANGE.search(text)]
        if strange:
            raise RefusedError("shape", f"characters that only look like plain Arabic, or cannot be seen: {', '.join(strange)}")
        places = self._places(record.book, sheets, lesson)
        found = self._wording.look(fields, places, of=record.id, near=self._prints_scripture(record.book))
        certain = found.certain or bool(verdict and verdict.wording_found)
        self._cleared[record.id] = self._cleared_by(verdict, found)
        wording = certain or not found.unsure <= self._cleared[record.id]
        if wording and not certain:
            self.suspected.add(record.id)
        # Its page stands in for words that may not be kept, or that only the picture may show.
        protected = record.protected_place
        if protected is None and (wording or record.needs_verse_image or record.contains_verse_or_hadith):
            protected = ProtectedPlace(page=sheets[0])
        said = json.dumps(record.repair, ensure_ascii=False)
        in_lesson = [sheet for sheet in sheets if lesson.first_page <= sheet <= lesson.last_page]

        return Candidate(
            question_id=record.id,
            book_id=record.book,
            lesson_first_page=lesson.first_page,
            pages=sheets,
            elements=record.elements,
            path=record.path,
            position=record.sequence,
            pattern_ids=record.pattern_ids,
            skill=WITHHELD if wording else record.skill,
            difficulty=WITHHELD if wording else record.difficulty,
            needs_diacritics=record.depends_on_diacritics,
            content=None if wording else content,
            protected_place=protected,
            activity_page=(in_lesson or [lesson.first_page])[0],
            repair=None if wording or self._wording.look({"repair": said}, places) else record.repair or None,
        )

    def _verdict_on(self, record: GeneratedRecord) -> Verdict | None:
        return None if self._checked is None or self._is_stale(record) else self._checked.verdicts.get(record.id)

    def _prints_scripture(self, book_id: str) -> bool:
        return self._books[book_id].title in SCRIPTURE_SUBJECTS

    @staticmethod
    def _places(book_id: str, sheets: list[int], lesson: LessonRead) -> list[str]:
        return [f"{book_id}/p{sheet:03d}" for sheet in {*sheets, *range(lesson.first_page, lesson.last_page + 1)}]

    @staticmethod
    def _cleared_by(verdict: Verdict | None, found: Found) -> frozenset[str]:
        """What a checker who says there is no quotation has cleared. A run between two fields only when it names both."""
        if verdict is None or not verdict.wording_cleared:
            return frozenset()

        return found.unsure if found.fields <= verdict.cleared_in else found.pieces

    def found_in(self, stored: Stored, cleared: set[str], *, judged_here: bool) -> Reason | None:
        """Why a version students have may not stay with them, going by what is known of verses and hadiths now."""
        placed, book = stored.placed, self._books.get(stored.placed.book_id)
        lesson = book.lesson_of(placed.lesson_first_page) if book is not None else None
        if stored.content is None or lesson is None:
            return None
        fields = {**stored.content.fields(), "skill": placed.skill, "difficulty": placed.difficulty}
        places, near = self._places(placed.book_id, stored.pages, lesson), self._prints_scripture(placed.book_id)
        found = self._wording.look(fields, places, of=placed.question_id, near=near)
        if found.certain:
            return Reason.WORDING_REMOVED
        known = cleared | (self._cleared.get(placed.question_id, frozenset()) if judged_here else frozenset())

        return None if found.unsure <= known else Reason.WORDING_SUSPECTED

    def judge(self, record: GeneratedRecord, candidate: Candidate, lesson: LessonRead) -> _Judged:
        """Everything that stands against it, from the generator, the checker and the rules here."""
        book = self._books[record.book]
        verdict = self._verdict_on(record)
        reasons = record.generator_reasons()
        if verdict is None:
            reasons.append(Why(Reason.NOT_CHECKED))
        else:
            reasons += verdict.reasons
            if verdict.confirmed and verdict.generator_answer != record.answer:
                reasons.append(Why(Reason.ANSWERS_DIFFER, "the checker compared with another answer than this file has"))
            if verdict.confirmed and book.title in SPECIALIST_SUBJECTS and not verdict.specialist_asked:
                reasons.append(Why(Reason.SPECIALIST, "the checker did not say whether a specialist is needed"))
        if candidate.content is None:
            reasons.append(Why(Reason.WORDING_REMOVED))
        elif candidate.protected_place is not None:
            reasons.append(Why(Reason.VERSE_OR_HADITH))
        beyond = [
            sheet for sheet in candidate.pages if (later := book.lesson_of(sheet)) and later.first_page > lesson.last_page
        ]
        if beyond:
            reasons.append(Why(Reason.LATER_LESSON, f"sheets {', '.join(map(str, beyond))}"))
        by = self._revealed_by(record.id)
        if by:
            reasons.append(Why(Reason.REVEALED_EARLIER, ", ".join(by)))
        # The agents' own sentences are shown to staff, and may quote what was wrong with the question.
        places = self._places(record.book, candidate.pages, lesson)
        reasons = [Why(why.reason) if why.detail and self._quotes(why.detail, places) else why for why in reasons]
        evidence = verdict.evidence if verdict else CheckEvidence()

        return _Judged(
            candidate,
            decide(reasons),
            evidence.model_copy(update={"wording_cleared": sorted(self._cleared[record.id])}),
            from_checker=verdict is not None,
        )

    def _quotes(self, text: str, places: list[str]) -> bool:
        return bool(self._wording.look({"detail": text}, places))

    def _is_stale(self, record: GeneratedRecord) -> bool:
        """Whether the verdict is about an earlier text: a repaired question needs a checker who saw the repair."""
        return record.id in self._stale

    def _revealed_by(self, question_id: str) -> list[str]:
        """The questions of its lesson before it that give its answer away (D66)."""
        leaks = self._checked.leaks if self._checked is not None else set()
        place = self._order[question_id]

        return sorted(a for a, b in leaks if b == question_id and self._comes_before(a, place))


def _has_pages(record: GeneratedRecord) -> bool:
    try:
        return bool(record.printed_pages)
    except ValueError:
        return False


def _digest(
    name: str,
    stock: Stock,
    checked: CheckedSet | None,
    wording: ProtectedWording,
    judged: list[_Judged],
    refused: list[Refused],
) -> uuid.UUID:
    said = {
        "wording": wording.fingerprint,
        "name": name,
        "stock": stock.value,
        "options": checked and [checked.options_only.value, checked.options_guessed, checked.options_tried],
        "checked": checked and checked.file_hash,
        "grant": checked and checked.grant.value,
        "reveals": sorted((checked and checked.reveals) or []),
        "refused": [one.model_dump() for one in refused],
        "judged": [
            [
                one.candidate.question_id,
                question_bank.hash_of(one.candidate),
                one.from_checker,
                [[why.reason.value, why.detail] for why in one.decision.reasons],
                one.evidence.model_dump(),
            ]
            for one in judged
        ],
    }

    return uuid.uuid5(NAMESPACE, hashlib.sha256(json.dumps(said, sort_keys=True, ensure_ascii=False).encode()).hexdigest())


async def load(
    db: AsyncSession,
    *,
    generated: Path,
    checked: Path | None = None,
    ledger: Path | None = None,
    name: str | None = None,
    scripture_digests: Path | None = None,
    page_records: Path | None = None,
    stock: Stock = Stock.PRACTICE,
    full: bool = False,
) -> LoadReport:
    """Read the files, store what may be stored, decide on each question, and commit.

    Raises:
        QuestionLoadError: The files as a whole cannot be read. Nothing was loaded.
    """
    name = name or generated.resolve().name
    if not 0 < len(name) <= RUN_NAME_MAX_LENGTH:
        raise QuestionLoadError(f"a set is named in 1 to {RUN_NAME_MAX_LENGTH} characters")
    given = read_generated(generated)
    if checked is not None and ledger is None:
        raise QuestionLoadError("verdicts are read only with the ledger that vouches for them: --ledger is needed")
    verdicts = read_checked(checked, given, ledger) if checked is not None and ledger is not None else None
    if full and (verdicts is None or verdicts.grant is not Grant.FULL):
        raise QuestionLoadError("--full is asked for, and the ledger does not give this set full use")
    if verdicts is not None and not full:
        verdicts = replace(verdicts, grant=Grant.PRACTICE_ONLY)
    if verdicts is not None and verdicts.grant is not Grant.FULL and stock is Stock.EXAM:
        raise QuestionLoadError("for practice only, without --full and a ledger that gives it: the set is no stock for exams")
    book_ids = {record.book for record in given.records}
    try:
        wording = ProtectedWording.from_files(scripture_digests, page_records)
    except (OSError, ValueError, KeyError) as error:
        raise QuestionLoadError(f"the protected wording cannot be read: {error!r}") from error

    try:
        # One load at a time: two would each find a question missing.
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("s07_quality.load_questions"))))
        titles = {book.id: book.title for book in (await list_books(db)).books}
        unprotected = sorted(one for one in book_ids & set(titles) if titles[one] in SCRIPTURE_SUBJECTS)
        if scripture_digests is None and unprotected:
            raise QuestionLoadError(f"{', '.join(unprotected)} prints verses and hadiths: --scripture-digests is needed")
        books = {book_id: await _read_book(db, book_id, titles[book_id]) for book_id in sorted(book_ids & set(titles))}
        report = await _load(db, given, verdicts, books, wording, name, stock)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    return report


async def _load(
    db: AsyncSession,
    given: GeneratedSet,
    checked: CheckedSet | None,
    books: dict[str, _Book],
    wording: ProtectedWording,
    name: str,
    stock: Stock,
) -> LoadReport:
    sieve = _Sieve(given, checked, books, wording)
    refused = [Refused(question_id=one, code="shape", detail=why) for one, why in given.broken]
    placed: list[tuple[GeneratedRecord, Candidate, LessonRead]] = []
    # In the order of the teacher's sequence, so that what a question depends on is known before it.
    for record in sorted(given.records, key=lambda one: (one.path, one.sequence)):
        try:
            if record.id in given.repeated:
                raise RefusedError("shape", "the id is in the file more than once")
            if not is_question_id(record.id):
                raise RefusedError("shape", "the id is not one of the generator's")
            sheets, lesson = sieve.place(record)
            placed.append((record, sieve.candidate(record, sheets, lesson), lesson))
        except RefusedError as error:
            sieve.give_up_place(record.id)
            name_of = record.id if is_question_id(record.id) else f"entry {given.records.index(record) + 1}"
            refused.append(Refused(question_id=name_of, code=error.code, detail=error.detail))
    refused.sort(key=lambda one: one.question_id)

    if checked is not None:
        stale = await _judged_before(db, checked.file_hash, [candidate for _, candidate, _ in placed])
        sieve.forget_verdicts_of(stale)
        # What such a verdict cleared was another text.
        placed = [
            (record, sieve.candidate(record, kept.pages, lesson) if record.id in stale else kept, lesson)
            for record, kept, lesson in placed
        ]
    judged = [sieve.judge(record, candidate, lesson) for record, candidate, lesson in placed]

    load_id = _digest(name, stock, checked, wording, judged, refused)
    ids = [one.candidate.question_id for one in judged]
    while (before := await db.get(QuestionLoad, load_id)) is not None:
        if await latest_load_of(db, before) == load_id:
            done: Counter[str] = Counter(unchanged=len(ids))
            report = await _report(db, before, given, checked, books, wording, refused, ids, done, [], [])
            return report.model_copy(update={"repeated": True})
        # These files were loaded with another decision since, such as a wider use: this one has to be made again.
        load_id = uuid.uuid5(load_id, "again")

    row = QuestionLoad(
        id=load_id,
        name=name,
        generated_hash=given.file_hash,
        checked_hash=checked.file_hash if checked else None,
        stock=stock.value,
        options_only=(checked.options_only if checked else OptionsOnly.NOT_MEASURED).value,
        options_guessed=checked.options_guessed if checked else None,
        options_tried=checked.options_tried if checked else None,
        report={},
    )
    db.add(row)
    await db.flush()
    await question_bank.open_run(db, load_id, name, given.file_hash)
    done = Counter()
    waiting = []
    stored_now: set[question_bank.Key] = set()
    for one in judged:
        certain = one.candidate.question_id not in sieve.suspected
        version, how = await question_bank.store_candidate(db, load_id, one.candidate, forget_earlier=certain)
        if one.candidate.content is None and certain:
            await hold(db, row, one.candidate.question_id, Reason.WORDING_REMOVED)
        done[how] += 1
        if how == "new_version" and not one.from_checker:
            waiting.append(one.candidate.question_id)
        key = (one.candidate.question_id, version)
        done["decided"] += await record_decision(
            db, row, key, one.decision, one.evidence, from_checker=one.from_checker, grant=_grant(checked)
        )
        stored_now.add(key)
    held = await _hold_what_students_have(db, row, sieve, [record.id for record in given.records], stored_now)
    if checked is not None and checked.reveals is not None:
        stored = set(ids)
        await replace_reveals(db, load_id, stored, {pair for pair in checked.reveals if stored.issuperset(pair)})

    report = await _report(db, row, given, checked, books, wording, refused, ids, done, waiting, held)
    row.report = report.model_dump(mode="json")

    return report


async def _hold_what_students_have(
    db: AsyncSession, row: QuestionLoad, sieve: _Sieve, question_ids: list[str], stored_now: set[question_bank.Key]
) -> list[str]:
    """Compare what is in use with what is known now: the file may say something newer, and the digests may too."""
    held = []
    using = await in_use(db, question_ids)
    for key, stored in sorted((await question_bank.read_versions(db, using)).items()):
        why = sieve.found_in(stored, using[key], judged_here=key in stored_now)
        if why is None:
            continue
        if why is Reason.WORDING_REMOVED:
            await question_bank.forget_words(db, key[0], stored.protected_place or ProtectedPlace(page=stored.pages[0]))
        await hold(db, row, key[0], why)
        held.append(key[0])

    return held


def _grant(checked: CheckedSet | None) -> Grant:
    return checked.grant if checked is not None else Grant.PRACTICE_ONLY


async def _judged_before(db: AsyncSession, checked_hash: str, candidates: list[Candidate]) -> set[str]:
    """The questions this file of verdicts was already read for, when they said something else."""
    judged = await judged_with(db, checked_hash, [one.question_id for one in candidates])
    versions = await question_bank.versions_saying(db, [one for one in candidates if one.question_id in judged])

    return {question_id for question_id, version in judged.items() if versions.get(question_id) != version}


async def _report(
    db: AsyncSession,
    row: QuestionLoad,
    given: GeneratedSet,
    checked: CheckedSet | None,
    books: dict[str, _Book],
    wording: ProtectedWording,
    refused: list[Refused],
    ids: list[str],
    done: Counter[str],
    waiting: list[str],
    held: list[str],
) -> LoadReport:
    found = await db.scalars(
        select(QuestionRelease)
        .where(QuestionRelease.is_current, QuestionRelease.question_id.in_(ids))
        .order_by(QuestionRelease.question_id)
        .execution_options(populate_existing=True)
    )
    rows = found.all()
    confirmed = {one for one, verdict in checked.verdicts.items() if verdict.confirmed} if checked else set()

    return LoadReport(
        operation_id=row.id,
        name=row.name,
        subject=[book.title for book in books.values()],
        read=len(given.records) + len(given.broken),
        refused=refused,
        states=dict(Counter(State(one.state) for one in rows)),
        reasons=dict(Counter(reason.reason for one in rows for reason in as_reasons(one.reasons))),
        uses=dict(Counter(use for one in rows for use in Use if getattr(one, f"allow_{use.value}"))),
        added=done["added"],
        new_versions=done["new_version"],
        unchanged=done["unchanged"],
        decided=done["decided"],
        waiting_versions=waiting,
        checker_confirmed=len(confirmed),
        confirmed_and_not_released=[
            NotAsChecked(
                question_id=one.question_id,
                state=State(one.state),
                reasons=[ReasonRead(reason=why.reason, detail=why.detail) for why in as_reasons(one.reasons)],
            )
            for one in rows
            if one.question_id in confirmed and one.state != State.CONFIRMED
        ],
        grant=_grant(checked),
        ledger=checked and checked.line,
        held_for_wording=held,
        options_only=OptionsOnly(row.options_only),
        options_guessed=row.options_guessed,
        options_tried=row.options_tried,
        scripture_digests=wording.digests,
        protected_passages=wording.passages,
    )


def describe(report: LoadReport) -> str:
    def counted(counts: dict) -> str:
        return ", ".join(f"{count} {name.value}" for name, count in counts.items()) or "none"

    lines = [
        f"{report.name} ({', '.join(report.subject) or 'no book of it is in the library'}): operation {report.operation_id}",
        "Loaded before: nothing changed." if report.repeated else "",
        f"Read {report.read}. Added {report.added}, new versions {report.new_versions}, unchanged {report.unchanged}, "
        f"refused {len(report.refused)}. Decisions made or changed: {report.decided}.",
        f"They stand now: {counted(report.states)}. Reasons against: {counted(report.reasons)}.",
        f"May be used for: {counted(report.uses)}.",
        f"Use given: {report.grant.value}"
        + (f", by line {report.ledger.line_sha256[:12]} of the ledger." if report.ledger else "."),
        f"Taken from students for words of a verse or a hadith, found or suspected: {', '.join(report.held_for_wording)}."
        if report.held_for_wording
        else "",
        f"Options-only gate: {report.options_only.value}"
        + (f", {report.options_guessed} of {report.options_tried} guessed." if report.options_tried else "."),
        f"Compared with the Quran, {report.scripture_digests} digests of what the books quote, "
        f"and {report.protected_passages} passages marked in page records.",
        LIMIT,
        f"The checker confirmed {report.checker_confirmed}. Of those not released here: "
        f"{len(report.confirmed_and_not_released)}.",
        *(
            f"  {one.question_id}: {one.state.value}, {', '.join(why.reason.value for why in one.reasons)}"
            for one in report.confirmed_and_not_released
        ),
        f"Changed and waiting for a checker: {', '.join(report.waiting_versions)}." if report.waiting_versions else "",
        *(f"  Refused {one.question_id}: {one.code}: {one.detail}" for one in report.refused),
    ]

    return "\n".join(line for line in lines if line)


async def _run(asked: argparse.Namespace) -> LoadReport:
    try:
        async with local_session() as db:
            return await load(
                db,
                generated=asked.generated,
                checked=asked.checked,
                ledger=asked.ledger,
                name=asked.name,
                scripture_digests=asked.scripture_digests,
                page_records=asked.page_records,
                stock=Stock(asked.stock),
                full=asked.full,
            )
    finally:
        await dispose_engine()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load generated questions with an independent checker's verdicts.")
    parser.add_argument("--generated", type=Path, required=True, help="the generator's folder, with generated.json")
    parser.add_argument("--checked", type=Path, help="the checker's folder, with compare.json and summary.json")
    parser.add_argument("--ledger", type=Path, help="who wrote and who checked, with the hashes; needed with --checked")
    parser.add_argument("--full", action="store_true", help="open mastery, unlocking and exams, when the ledger gives full use")
    parser.add_argument("--hashes", action="store_true", help="print the hashes for the ledger's line, and load nothing")
    parser.add_argument("--name", help="what to call the set; left out, the generator's folder's name")
    parser.add_argument("--scripture-digests", type=Path, help="digests of the verses and hadiths the books quote")
    parser.add_argument("--page-records", type=Path, help="page records whose marked verses and hadiths may not appear")
    parser.add_argument("--stock", choices=[one.value for one in Stock], default=Stock.PRACTICE.value)
    parser.add_argument("--report", type=Path, help="write the whole report here as JSON")
    asked = parser.parse_args(argv)

    try:
        if asked.hashes:
            if asked.checked is None:
                raise QuestionLoadError("--hashes needs --checked")
            print(json.dumps(hashes_of(asked.checked, read_generated(asked.generated))))
            return 0
        report = asyncio.run(_run(asked))
    except QuestionLoadError as error:
        print(f"Nothing was loaded. {error}", file=sys.stderr)
        return 1

    print(describe(report))
    if asked.report is not None:
        asked.report.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
