"""Prepared hints, and which hints and solutions a student opened (D93, D95, D96, D100).

What needs a model is not here: choosing a hint by what the student tried, and offering one when they are stuck (D94).
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s05_library.explanation import start_of_activity
from ..s05_library.service import solution_versions
from .constants import HELP_OPENED, HINTS_PUBLISHED
from .exceptions import HintOutOfOrderError, NoHintsError
from .ledger import LEDGER
from .models import HelpOpening, QuestionHints
from .schemas import HintList, HintOpen, HintRead, PreparedHints, SolutionsOpened, SolutionsRecorded


async def publish_hints(db: AsyncSession, activity_id: str, hints: PreparedHints) -> Literal["added", "replaced", "unchanged"]:
    """Store a question's hints in the caller's transaction. Changed ones replace the old and get the next version."""
    content = [hint.model_dump(mode="json") for hint in hints]
    content_hash = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    row = await db.scalar(select(QuestionHints).where(QuestionHints.activity_id == activity_id))
    if row is not None and row.content_hash == content_hash:
        return "unchanged"

    done: Literal["added", "replaced"] = "added" if row is None else "replaced"
    if row is None:
        row = QuestionHints(activity_id=activity_id, content=content, content_hash=content_hash)
        db.add(row)
    else:
        row.content = content
        row.content_hash = content_hash
        row.version += 1
        row.updated_at = datetime.now(UTC)
    await record_event(db, LEDGER, HINTS_PUBLISHED, record_id=row.id, record_version=row.version)

    return done


async def read_hints(db: AsyncSession, student_id: uuid.UUID, activity_id: str) -> HintList:
    """How many hints a question has, and the text of those the student opened.

    Raises:
        ActivityNotFoundError: The library has no such activity.
    """
    kept_under = await start_of_activity(db, activity_id)
    prepared = await _prepared(db, kept_under)

    return await _shown(db, student_id, kept_under, prepared)


async def _prepared(db: AsyncSession, activity_id: str) -> QuestionHints | None:
    found: QuestionHints | None = await db.scalar(select(QuestionHints).where(QuestionHints.activity_id == activity_id))
    return found


async def _shown(db: AsyncSession, student_id: uuid.UUID, activity_id: str, prepared: QuestionHints | None) -> HintList:
    if prepared is None:
        return HintList(activity_id=activity_id, prepared=0, opened=[])

    found = await db.execute(
        select(HelpOpening.help, HelpOpening.opened_at).where(
            HelpOpening.student_id == student_id, HelpOpening.activity_id == activity_id
        )
    )
    opened_at = {row.help: row.opened_at for row in found}

    return HintList(
        activity_id=activity_id,
        prepared=len(prepared.content),
        opened=[
            HintRead(**hint, opened_at=opened_at[f"hint_{hint['level']}"])
            for hint in prepared.content
            if f"hint_{hint['level']}" in opened_at
        ],
    )


async def _record_opening(db: AsyncSession, student_id: uuid.UUID, activity_id: str, what: str, version: int) -> bool:
    """Whether it was the first time. Opening it again changes nothing."""
    opening_id = await db.scalar(
        insert(HelpOpening)
        .values(
            id=uuid.uuid4(),
            student_id=student_id,
            activity_id=activity_id,
            help=what,
            content_version=version,
            opened_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing()
        .returning(HelpOpening.id)
    )
    if opening_id is None:
        return False

    await record_event(db, LEDGER, HELP_OPENED, record_id=opening_id, record_version=1)
    return True


async def open_hint(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: HintOpen) -> OperationResult:
    """Give the student one hint they asked for, and record that they did.

    Raises:
        ActivityNotFoundError: The library has no such activity.
        NoHintsError: None are prepared for it.
        HintOutOfOrderError: The second was asked for before the first.
    """

    async def work() -> HintList:
        activity_id = await start_of_activity(db, asked.activity_id)
        prepared = await _prepared(db, activity_id)
        if prepared is None:
            raise NoHintsError(f"no hints for {activity_id}")

        before = await _shown(db, student_id, activity_id, prepared)
        if asked.level > len(before.opened) + 1:
            raise HintOutOfOrderError(f"hint {asked.level} of {activity_id} before the first")

        await _record_opening(db, student_id, activity_id, f"hint_{asked.level}", prepared.version)
        return await _shown(db, student_id, activity_id, prepared)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="practice.hint.open",
        body=asked,
        status_code=200,
        work=work,
    )


async def record_solutions(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: SolutionsOpened
) -> OperationResult:
    """Record that the student had these solutions shown.

    Raises:
        NoSolutionError: One of the questions has no solution.
    """

    async def work() -> SolutionsRecorded:
        versions = await solution_versions(db, asked.activity_ids)
        # Sorted, so two requests for the same questions take their rows in one order and never wait on each other.
        recorded = [
            await _record_opening(db, student_id, await start_of_activity(db, question_id), "solution", version)
            for question_id, version in sorted(versions.items())
        ]
        return SolutionsRecorded(recorded=sum(recorded))

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="practice.solutions.open",
        body=asked,
        status_code=200,
        work=work,
    )
