"""Which generated questions a student may be given, and for what (D115, D244, D258).

Every module that serves one asks here. Nothing else hands out what a question says.
"""

import uuid
from collections import Counter
from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s05_library.service import list_books, list_lessons
from ..s06_content_prep import question_bank
from ..s06_content_prep.question_bank import Key
from ..s06_content_prep.question_content import Placed, Stored
from ..s16_admin.audit import TargetKind, record_action, staff
from .exceptions import NotConfirmedError, QuestionNotFoundError
from .ledger import LEDGER
from .models import QuestionCheck, QuestionLoad, QuestionRelease, QuestionReveal
from .question_rules import Decision, Grant, OptionsOnly, Reason, State, Stock, Use, uses_of
from .schemas import (
    BankCounts,
    CheckEvidence,
    LessonCount,
    LoadLine,
    LoadList,
    LoadReport,
    QuestionHistory,
    QuestionLine,
    QuestionLines,
    VersionRead,
    WithdrawQuestion,
    as_reasons,
)

RELEASE_APPROVED = "ReleaseApproved"
"""A version may be given to students (D200)."""
RELEASE_WITHDRAWN = "ReleaseWithdrawn"
"""A version that could be given no longer may, because of a later verdict or a person's decision."""

# --- what other modules ask -------------------------------------------------------------------------------------------


async def _usable(db: AsyncSession, use: Use, placed: Sequence[Placed]) -> list[Placed]:
    """The ones that stand for their question now and are allowed for this use."""
    if not placed:
        return []
    row = QuestionRelease
    found = await db.execute(
        select(row.question_id, row.version).where(
            row.question_id.in_({one.question_id for one in placed}), row.is_current, _allow(use)
        )
    )
    usable = {(question_id, version) for question_id, version in found.tuples()}

    return [one for one in placed if (one.question_id, one.version) in usable]


async def usable_among(db: AsyncSession, use: Use, question_ids: Collection[str]) -> set[str]:
    """Those of these questions that may be used for this now."""
    row = QuestionRelease

    return set(await db.scalars(select(row.question_id).where(row.question_id.in_(question_ids), row.is_current, _allow(use))))


def _allow(use: Use) -> Any:
    return getattr(QuestionRelease, f"allow_{use.value}")


async def usable_in_lesson(db: AsyncSession, use: Use, book_id: str, first_page: int) -> list[Placed]:
    """The questions of a lesson that may be used for this, in the order they are met in (D66)."""
    return await _usable(db, use, await question_bank.placed_in_lesson(db, book_id, first_page))


async def usable_like(db: AsyncSession, use: Use, question_id: str, version: int) -> list[Placed]:
    """Other questions that follow the same place of the reference bank, or ask for the same skill (D100).

    Those that share a place come first. None is from a later lesson.
    """
    one = next((one for one in await question_bank.placed_of(db, [question_id]) if one.version == version), None)
    if one is None:
        return []
    alike = await _usable(db, use, await question_bank.placed_like(db, one))
    pattern = set(one.pattern_ids)

    return sorted(alike, key=lambda other: (pattern.isdisjoint(other.pattern_ids), other.order))


async def read_usable(db: AsyncSession, use: Use, question_id: str, version: int) -> Stored | None:
    """What a version says, if it may still be used for this. ``None`` when it may not, whatever the reason.

    A student who has begun a version goes on with it after a better one came (D114): both have to be allowed.
    """
    row = QuestionRelease
    allowed = await db.execute(
        select(row.version).where(row.question_id == question_id, _allow(use), (row.version == version) | row.is_current)
    )
    versions = set(allowed.scalars())
    current = await db.scalar(select(row.version).where(row.question_id == question_id, row.is_current))
    if version not in versions or current not in versions:
        return None

    return (await question_bank.read_versions(db, [(question_id, version)])).get((question_id, version))


async def reveals_among(db: AsyncSession, question_ids: Collection[str]) -> set[tuple[str, str]]:
    """Pairs of these questions of which the first gives the second away (D66)."""
    row = QuestionReveal
    found = await db.execute(
        select(row.revealing_id, row.revealed_id).where(row.revealing_id.in_(question_ids), row.revealed_id.in_(question_ids))
    )

    return set(found.tuples())


# --- deciding ---------------------------------------------------------------------------------------------------------


async def record_decision(
    db: AsyncSession,
    load: QuestionLoad,
    key: Key,
    decision: Decision,
    evidence: CheckEvidence,
    *,
    from_checker: bool,
    grant: Grant,
) -> bool:
    """Keep what a run found for a version, and decide on it, in the caller's transaction. Whether anything changed.

    A version a person withdrew stays withdrawn: only another version can take its place.
    """
    question_id, version = key
    rows = (await db.scalars(select(QuestionRelease).where(QuestionRelease.question_id == question_id).with_for_update())).all()
    row = next((one for one in rows if one.version == version), None)
    current = next((one for one in rows if one.is_current), None)
    reasons = [{"reason": why.reason.value, "detail": why.detail} for why in decision.reasons]
    uses = uses_of(decision.state, Stock(load.stock), OptionsOnly(load.options_only), grant)
    values: dict[str, Any] = {
        "state": decision.state.value,
        "reasons": reasons,
        "needs_specialist": decision.needs_specialist,
        "stock": load.stock,
        "options_only": load.options_only,
        **{f"allow_{use.value}": use in uses for use in Use},
    }
    if row is not None and (
        row.state == State.WITHDRAWN
        or (row.state != State.GENERATED and not from_checker)
        or all(getattr(row, name) == value for name, value in values.items())
    ):
        return False

    db.add(
        QuestionCheck(
            question_id=question_id,
            version=version,
            load_id=load.id,
            from_checker=from_checker,
            state=decision.state.value,
            reasons=reasons,
            evidence=evidence.model_dump(mode="json"),
        )
    )
    was_usable = current is not None and current.allow_practice | current.allow_exam
    # A version nobody checked takes only the place of another such (D113).
    takes_over = current is None or (version >= current.version and (from_checker or current.state == State.GENERATED))
    if takes_over and current is not None and current is not row:
        current.is_current = False
        await db.flush()
    if row is None:
        row = QuestionRelease(
            question_id=question_id, version=version, is_current=takes_over, decided_at=datetime.now(UTC), **values
        )
        db.add(row)
    else:
        for name, value in values.items():
            setattr(row, name, value)
        row.is_current = takes_over
        row.decided_at = datetime.now(UTC)
        row.revision += 1
    await db.flush()
    if takes_over and uses:
        await record_event(db, LEDGER, RELEASE_APPROVED, record_id=question_id, record_version=version)
    elif takes_over and was_usable:
        await record_event(db, LEDGER, RELEASE_WITHDRAWN, record_id=question_id, record_version=version)

    return True


async def in_use(db: AsyncSession, question_ids: Collection[str]) -> dict[Key, set[str]]:
    """The confirmed versions that stand for these questions now, each with the suspicions a checker cleared in it."""
    row, check = QuestionRelease, QuestionCheck
    found = await db.execute(
        select(row.question_id, row.version, check.evidence)
        .join(check, (check.question_id == row.question_id) & (check.version == row.version) & check.from_checker)
        .where(row.question_id.in_(question_ids), row.is_current, row.state == State.CONFIRMED)
    )
    cleared: dict[Key, set[str]] = {}
    for question_id, version, evidence in found.tuples():
        cleared.setdefault((question_id, version), set()).update(CheckEvidence.model_validate(evidence).wording_cleared)

    return cleared


async def hold(db: AsyncSession, load: QuestionLoad, question_id: str, reason: Reason) -> None:
    """Words of a verse or a hadith were found in the question, or are suspected (D258): the version in use is held."""
    row = await db.scalar(
        select(QuestionRelease)
        .where(QuestionRelease.question_id == question_id, QuestionRelease.is_current, QuestionRelease.state == State.CONFIRMED)
        .with_for_update()
    )
    if row is None:
        return
    was_usable = row.allow_practice | row.allow_exam
    row.state = State.HELD.value
    row.reasons = [{"reason": reason.value, "detail": None}]
    for use in Use:
        setattr(row, f"allow_{use.value}", False)
    row.decided_at = datetime.now(UTC)
    row.revision += 1
    db.add(
        QuestionCheck(
            question_id=question_id,
            version=row.version,
            load_id=load.id,
            from_checker=False,
            state=row.state,
            reasons=row.reasons,
            evidence=CheckEvidence().model_dump(mode="json"),
        )
    )
    await db.flush()
    if was_usable:
        await record_event(db, LEDGER, RELEASE_WITHDRAWN, record_id=question_id, record_version=row.version)


async def replace_reveals(
    db: AsyncSession, load_id: uuid.UUID, question_ids: Collection[str], pairs: Collection[tuple[str, str]]
) -> None:
    """Put a checker's reading of who reveals whom in place of the one before, for the questions it read."""
    row = QuestionReveal
    await db.execute(delete(row).where(row.revealing_id.in_(question_ids), row.revealed_id.in_(question_ids)))
    if pairs:
        written = insert(row).values([{"revealing_id": a, "revealed_id": b, "load_id": load_id} for a, b in sorted(pairs)])
        await db.execute(written.on_conflict_do_nothing())


async def latest_load_of(db: AsyncSession, load: QuestionLoad) -> uuid.UUID | None:
    """The last load of the same files under the same name."""
    row = QuestionLoad
    found = await db.scalars(
        select(row)
        .where(
            row.name == load.name,
            row.generated_hash == load.generated_hash,
            row.checked_hash.is_not_distinct_from(load.checked_hash),
        )
        .order_by(row.loaded_at.desc())
        .limit(1)
    )
    last = found.first()

    return last.id if last is not None else None


async def judged_with(db: AsyncSession, checked_hash: str, question_ids: Collection[str]) -> dict[str, int]:
    """Which version of each question this file of verdicts was first read for. It says nothing about any other."""
    found = await db.execute(
        select(QuestionCheck.question_id, QuestionCheck.version)
        .join(QuestionLoad, QuestionLoad.id == QuestionCheck.load_id)
        .where(
            QuestionLoad.checked_hash == checked_hash, QuestionCheck.from_checker, QuestionCheck.question_id.in_(question_ids)
        )
        .order_by(QuestionLoad.loaded_at.desc())
    )

    return dict(found.tuples().all())


async def withdraw(
    db: AsyncSession, user_id: int, question_id: str, operation_id: uuid.UUID, asked: WithdrawQuestion
) -> OperationResult:
    """Take a question back from students at once (D114).

    Raises:
        QuestionNotFoundError: No such question.
        NotConfirmedError: It is not in use.
    """

    async def work() -> QuestionLine:
        row = await db.scalar(
            select(QuestionRelease)
            .where(QuestionRelease.question_id == question_id, QuestionRelease.is_current)
            .with_for_update()
        )
        if row is None:
            raise QuestionNotFoundError(f"no question {question_id}")
        if row.state != State.CONFIRMED:
            raise NotConfirmedError(f"{question_id} is {row.state}")

        await db.execute(
            update(QuestionRelease)
            .where(QuestionRelease.question_id == question_id, QuestionRelease.version == row.version)
            .values(
                state=State.WITHDRAWN.value,
                withdrawn_reason=asked.reason,
                revision=QuestionRelease.revision + 1,
                decided_at=datetime.now(UTC),
                **{f"allow_{use.value}": False for use in Use},
            )
        )
        await record_event(db, LEDGER, RELEASE_WITHDRAWN, record_id=question_id, record_version=row.version)
        await record_action(
            db, staff(user_id), "question_bank.withdraw", on=(TargetKind.QUESTION, question_id), reason=asked.reason
        )
        await db.refresh(row)

        return _line(await _placed_version(db, question_id, row.version), row)

    return await run_once(
        db,
        LEDGER,
        actor=f"user:{user_id}",
        operation_id=operation_id,
        action=f"question_bank.withdraw:{question_id}",
        body=asked,
        status_code=200,
        work=work,
    )


# --- what an operator reads -------------------------------------------------------------------------------------------


async def _placed_version(db: AsyncSession, question_id: str, version: int) -> Placed:
    return next(one for one in await question_bank.placed_of(db, [question_id]) if one.version == version)


def _uses(row: QuestionRelease) -> list[Use]:
    return [use for use in Use if getattr(row, f"allow_{use.value}")]


def _line_values(placed: Placed, row: QuestionRelease) -> dict[str, Any]:
    return {
        "question_id": placed.question_id,
        "version": placed.version,
        "book_id": placed.book_id,
        "first_page": placed.lesson_first_page,
        "skill": placed.skill,
        "difficulty": placed.difficulty,
        "pattern_ids": list(placed.pattern_ids),
        "state": State(row.state),
        "reasons": as_reasons(row.reasons),
        "stock": Stock(row.stock),
        "options_only": OptionsOnly(row.options_only),
        "uses": _uses(row),
    }


def _line(placed: Placed, row: QuestionRelease) -> QuestionLine:
    return QuestionLine(**_line_values(placed, row))


async def _current(db: AsyncSession, placed: Sequence[Placed]) -> list[tuple[Placed, QuestionRelease]]:
    keys = [(one.question_id, one.version) for one in placed]
    if not keys:
        return []
    row = QuestionRelease
    found = await db.scalars(select(row).where(row.is_current, tuple_(row.question_id, row.version).in_(keys)))
    rows = {(one.question_id, one.version): one for one in found}

    return [(one, rows[key]) for one, key in zip(placed, keys, strict=True) if key in rows]


async def count_bank(db: AsyncSession) -> BankCounts:
    """How many questions each lesson has, by state and by what they may be used for."""
    by_lesson: dict[tuple[str, int], list[QuestionRelease]] = {}
    for placed, row in await _current(db, await question_bank.placed_of(db)):
        by_lesson.setdefault((placed.book_id, placed.lesson_first_page), []).append(row)

    books = {book.id: book for book in (await list_books(db)).books}
    names = {
        (book_id, lesson.first_page): lesson
        for book_id in sorted({book_id for book_id, _ in by_lesson} & set(books))
        for lesson in (await list_lessons(db, book_id)).lessons
    }
    counts = []
    for (book_id, first_page), rows in sorted(by_lesson.items(), key=lambda item: item[0]):
        lesson = names.get((book_id, first_page))
        counts.append(
            LessonCount(
                book_id=book_id,
                subject=books[book_id].title if book_id in books else book_id,
                grade=books[book_id].grade if book_id in books else 0,
                unit_number=lesson.unit_number if lesson else None,
                lesson_number=lesson.lesson_number if lesson else None,
                lesson_name=lesson.lesson_name if lesson else None,
                first_page=first_page,
                total=len(rows),
                states=dict(Counter(State(row.state) for row in rows)),
                uses=dict(Counter(use for row in rows for use in _uses(row))),
            )
        )

    return BankCounts(lessons=counts)


async def list_lesson(db: AsyncSession, book_id: str, first_page: int, state: State | None) -> QuestionLines:
    """The questions of a lesson in their order, with the reasons of those that are not confirmed."""
    placed = await question_bank.placed_in_lesson(db, book_id, first_page)

    return QuestionLines(
        questions=[_line(one, row) for one, row in await _current(db, placed) if state is None or row.state == state]
    )


async def read_history(db: AsyncSession, question_id: str) -> QuestionHistory:
    """Every version of a question with what was decided about it.

    Raises:
        QuestionNotFoundError: No such question.
    """
    rows = (
        await db.scalars(
            select(QuestionRelease).where(QuestionRelease.question_id == question_id).order_by(QuestionRelease.version.desc())
        )
    ).all()
    if not rows:
        raise QuestionNotFoundError(f"no question {question_id}")
    said = await question_bank.read_versions(db, [(question_id, row.version) for row in rows])
    runs = await question_bank.run_names(db, {one.placed.run_id for one in said.values()})

    return QuestionHistory(
        question_id=question_id,
        versions=[
            VersionRead(
                **_line_values(one.placed, row),
                is_current=row.is_current,
                run=runs[one.placed.run_id],
                decided_at=row.decided_at,
                withdrawn_reason=row.withdrawn_reason,
                pages=one.pages,
                protected_place=one.protected_place,
                content=one.content,
            )
            for row in rows
            for one in [said[question_id, row.version]]
        ],
    )


async def list_loads(db: AsyncSession) -> LoadList:
    """The loader's runs, the last one first."""
    found = await db.scalars(select(QuestionLoad).order_by(QuestionLoad.loaded_at.desc()))

    return LoadList(loads=[LoadLine(loaded_at=row.loaded_at, report=LoadReport.model_validate(row.report)) for row in found])
