"""A question the reference failed: kept with its place, reported once, and offered again when it is mended (D137)."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s05_library.material import read_solutions
from .constants import CONTENT_FAULT_FOUND
from .context import Situation
from .exceptions import HeldQuestionNotFoundError
from .ledger import LEDGER
from .models import HeldQuestion
from .schemas import Done, HeldQuestionList, HeldQuestionRead, Ref
from .search import index_of


async def hold(
    db: AsyncSession, student_id: uuid.UUID, seen: Situation, reason: Literal["missing", "conflict", "unsettled"]
) -> None:
    """Keep the question in the caller's transaction. What the student wrote on it stays in S08's sheet, where it is."""
    key = seen.question_ids[0]
    book = seen.indexes[key.split("/")[0]]
    page = int(key.split("/")[1][1:])
    solution = seen.solutions.get(key)
    written = insert(HeldQuestion).values(
        id=uuid.uuid4(),
        student_id=student_id,
        activity_id=key,
        book_id=book.id,
        pdf_page=page,
        page_version=book.page_versions[page],
        solution_version=solution.version if solution else 0,
        reason=reason,
        held_at=datetime.now(UTC),
    )
    held_id = await db.scalar(
        written.on_conflict_do_update(
            index_elements=["student_id", "activity_id"],
            set_={name: written.excluded[name] for name in ("page_version", "solution_version", "reason", "held_at")},
        ).returning(HeldQuestion.id)
    )
    assert held_id is not None
    await record_event(db, LEDGER, CONTENT_FAULT_FOUND, record_id=held_id, record_version=1)


async def list_held(db: AsyncSession, student_id: uuid.UUID) -> HeldQuestionList:
    """The student's kept questions, those that can be gone back to first."""
    rows = (await db.scalars(select(HeldQuestion).where(HeldQuestion.student_id == student_id))).all()
    solutions = await read_solutions(db, [row.activity_id for row in rows])
    questions = []
    for row in rows:
        book = await index_of(db, row.book_id)
        if book is None or row.pdf_page not in book.page_versions:
            continue
        solution = solutions.get(row.activity_id)
        printed = next((key for key, page in book.by_printed.items() if page == row.pdf_page), None)
        questions.append(
            HeldQuestionRead(
                id=row.id,
                activity_id=row.activity_id,
                book_id=row.book_id,
                page=row.pdf_page,
                printed_page_number=printed,
                reason=row.reason,
                held_at=row.held_at,
                mended=(solution.version if solution else 0) > row.solution_version
                or book.page_versions[row.pdf_page] > row.page_version,
            )
        )

    return HeldQuestionList(questions=sorted(questions, key=lambda one: (not one.mended, one.held_at)))


async def let_go(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, held_id: uuid.UUID) -> OperationResult:
    """The student went back to it, or no longer wants to.

    Raises:
        HeldQuestionNotFoundError: The student has no such question.
    """

    async def work() -> Done:
        gone = await db.scalar(
            delete(HeldQuestion)
            .where(HeldQuestion.id == held_id, HeldQuestion.student_id == student_id)
            .returning(HeldQuestion.id)
        )
        if gone is None:
            raise HeldQuestionNotFoundError(f"no held question {held_id}")
        return Done(changed=True)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="assistant.held.let_go",
        body=Ref(id=held_id),
        status_code=200,
        work=work,
    )
