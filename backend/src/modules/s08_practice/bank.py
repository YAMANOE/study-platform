"""Practice on the platform's own questions: give one, answer it, help with it.

S07 says which questions a student may be given and hands out what they say (``s07_quality.question_gate``); nothing here
reaches one another way. The hints and the solution are recorded like those of a book's question, in ``help_opening``.
"""

import uuid
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s05_library.exceptions import LessonNotFoundError
from ..s05_library.service import list_lessons
from ..s06_content_prep.question_content import Placed, QuestionContent, Stored
from ..s07_quality import question_gate
from ..s07_quality.question_rules import Use
from .activity import Act, record
from .bank_choice import Met, choose
from .bank_schemas import (
    BankAnswer,
    BankHintOpen,
    BankLesson,
    BankNext,
    BankOption,
    BankOverview,
    BankQuestion,
    BankSolution,
    OnAttempt,
    WhyWrong,
)
from .constants import PLATFORM_SOLUTION, PRACTICE_SCORED
from .exceptions import (
    BankAttemptFinishedError,
    HintOutOfOrderError,
    NoBankAttemptError,
    NoBankOptionError,
    NoBankQuestionsError,
    NoSimilarQuestionError,
    QuestionWithdrawnError,
)
from .hints import record_opening
from .ledger import LEDGER
from .models import BankAttempt, HelpOpening
from .schemas import HintRead

# --- choosing ---------------------------------------------------------------------------------------------------------


async def pick(
    db: AsyncSession,
    student_id: uuid.UUID,
    use: Use,
    *,
    lesson: tuple[str, int] | None = None,
    like: tuple[str, int] | None = None,
    limit: int = 1,
) -> list[Placed]:
    """The questions this student may be given next, for a lesson or like another question. It records nothing.

    ``lesson`` is a book and the sheet the lesson starts on, ``like`` a question and its version. For an exam only
    questions the student never met count.
    """
    if (lesson is None) == (like is None):
        raise ValueError("name a lesson or a question, and not both")
    if lesson is not None:
        candidates = await question_gate.usable_in_lesson(db, use, *lesson)
        ahead: Sequence[Placed] = candidates
    else:
        assert like is not None
        candidates = await question_gate.usable_like(db, use, *like)
        lessons = sorted({(one.book_id, one.lesson_first_page) for one in candidates})
        ahead = [one for place in lessons for one in await question_gate.usable_in_lesson(db, Use.PRACTICE, *place)]

    met = await _met(db, student_id)
    known = {one.question_id for one in (*candidates, *ahead)} | set(met)
    reveals = await question_gate.reveals_among(db, known)

    return choose(candidates, met, reveals, datetime.now(UTC), ahead=ahead, limit=limit, new_only=use is Use.EXAM)


async def _met(db: AsyncSession, student_id: uuid.UUID) -> dict[str, Met]:
    found = await db.execute(
        select(BankAttempt.question_id, func.max(BankAttempt.touched_at), func.max(BankAttempt.solved_at))
        .where(BankAttempt.student_id == student_id)
        .group_by(BankAttempt.question_id)
    )

    return {question_id: Met(last_at, solved_at) for question_id, last_at, solved_at in found.tuples()}


async def can_give(db: AsyncSession, student_id: uuid.UUID, book_id: str, first_page: int) -> bool:
    """Whether ``give_next`` would have a question of this lesson for the student. It records nothing."""
    left_open = await db.scalars(
        select(BankAttempt).where(
            BankAttempt.student_id == student_id,
            BankAttempt.book_id == book_id,
            BankAttempt.lesson_first_page == first_page,
            BankAttempt.finished_at.is_(None),
        )
    )
    for attempt in left_open.all():
        if await _said(db, attempt) is not None:
            return True

    return bool(await pick(db, student_id, Use.PRACTICE, lesson=(book_id, first_page)))


async def _lock_student(db: AsyncSession, student_id: uuid.UUID) -> None:
    """One request of a student at a time: two would each be given a question."""
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"s08_practice.bank:{student_id}", 0))))


async def _open_in_lesson(db: AsyncSession, student_id: uuid.UUID, lesson: BankLesson) -> BankAttempt | None:
    """The last question the student left open in the lesson. One that was withdrawn meanwhile is closed on the way."""
    found = await db.scalars(
        select(BankAttempt)
        .where(
            BankAttempt.student_id == student_id,
            BankAttempt.book_id == lesson.book_id,
            BankAttempt.lesson_first_page == lesson.first_page,
            BankAttempt.finished_at.is_(None),
        )
        .order_by(BankAttempt.touched_at.desc())
        .execution_options(populate_existing=True)
    )
    going_on = None
    for attempt in found.all():
        if await _said(db, attempt) is None:
            attempt.finished_at = datetime.now(UTC)
            attempt.version += 1
        elif going_on is None:
            going_on = attempt
    await db.flush()

    return going_on


async def _give(db: AsyncSession, student_id: uuid.UUID, one: Placed, asked_as: Literal["practice", "similar"]) -> uuid.UUID:
    """Open an attempt at the question, or go on with the one that is open."""
    now = datetime.now(UTC)
    attempt = await db.scalar(
        select(BankAttempt)
        .where(
            BankAttempt.student_id == student_id,
            BankAttempt.question_id == one.question_id,
            BankAttempt.finished_at.is_(None),
        )
        .execution_options(populate_existing=True)
    )
    if attempt is not None and await _said(db, attempt) is None:
        attempt.finished_at = now
        await db.flush()
        attempt = None
    if attempt is None:
        attempt = BankAttempt(
            student_id=student_id,
            question_id=one.question_id,
            question_version=one.version,
            activity_id=one.activity_id,
            book_id=one.book_id,
            lesson_first_page=one.lesson_first_page,
            asked_as=asked_as,
            given_at=now,
            touched_at=now,
        )
        db.add(attempt)
    else:
        attempt.touched_at = now
    await db.flush()

    return attempt.id


# --- what the student is shown ----------------------------------------------------------------------------------------


async def _said(db: AsyncSession, attempt: BankAttempt) -> Stored | None:
    """What the question says, while it may still be given. ``None`` once it may not, even to who has it open."""
    use = Use(attempt.asked_as)
    stored = await question_gate.read_usable(db, use, attempt.question_id, attempt.question_version)

    return stored if stored is not None and stored.content is not None else None


async def _require(db: AsyncSession, attempt: BankAttempt) -> Stored:
    stored = await _said(db, attempt)
    if stored is None:
        raise QuestionWithdrawnError(attempt.question_id)

    return stored


async def _hints(db: AsyncSession, attempt: BankAttempt, content: QuestionContent) -> list[HintRead]:
    found = await db.execute(
        select(HelpOpening.help, HelpOpening.opened_at).where(
            HelpOpening.student_id == attempt.student_id, HelpOpening.activity_id == attempt.activity_id
        )
    )
    opened_at = {row.help: row.opened_at for row in found}

    return [
        HintRead(level=level, text=text, opened_at=opened_at[f"hint_{level}"])
        for level, text in enumerate(content.hints, 1)
        if f"hint_{level}" in opened_at
    ]


async def _show(db: AsyncSession, attempt: BankAttempt, stored: Stored) -> BankQuestion:
    content = stored.content
    assert content is not None
    earlier = await db.scalar(
        select(BankAttempt.id)
        .where(
            BankAttempt.student_id == attempt.student_id,
            BankAttempt.question_id == attempt.question_id,
            BankAttempt.given_at < attempt.given_at,
        )
        .limit(1)
    )
    solution = None
    if attempt.solution_opened_at is not None:
        solution = BankSolution(
            label=PLATFORM_SOLUTION,
            answer=content.answer,
            steps=content.solution,
            why_wrong=[WhyWrong(option=one.id, text=one.why_wrong) for one in content.options if one.why_wrong],
            pages=stored.pages,
        )

    return BankQuestion(
        attempt_id=attempt.id,
        activity_id=attempt.activity_id,
        book_id=attempt.book_id,
        first_page=attempt.lesson_first_page,
        stem=content.stem,
        passage=content.passage,
        figure=content.figure,
        options=[BankOption(id=one.id, text=one.text) for one in content.options],
        seen_before=earlier is not None,
        hints_prepared=len(content.hints),
        hints=await _hints(db, attempt, content),
        tries=attempt.tries,
        last_option=attempt.last_option,
        correct=None if attempt.tries == 0 else attempt.last_option == content.answer,
        finished=attempt.finished_at is not None,
        solution=solution,
    )


async def _mine(db: AsyncSession, student_id: uuid.UUID, attempt_id: uuid.UUID, *, lock: bool = False) -> BankAttempt:
    """
    Raises:
        NoBankAttemptError: The student has no such attempt.
    """
    wanted = select(BankAttempt).where(BankAttempt.id == attempt_id, BankAttempt.student_id == student_id)
    if lock:
        wanted = wanted.with_for_update()
    attempt: BankAttempt | None = await db.scalar(wanted.execution_options(populate_existing=True))
    if attempt is None:
        raise NoBankAttemptError(f"no attempt {attempt_id}")

    return attempt


async def lesson_of_attempt(db: AsyncSession, student_id: uuid.UUID, attempt_id: uuid.UUID) -> tuple[str, int]:
    """
    Raises:
        NoBankAttemptError: The student has no such attempt.
    """
    attempt = await _mine(db, student_id, attempt_id)

    return attempt.book_id, attempt.lesson_first_page


async def read_attempt(db: AsyncSession, student_id: uuid.UUID, attempt_id: uuid.UUID) -> BankQuestion:
    """
    Raises:
        NoBankAttemptError: The student has no such attempt.
        QuestionWithdrawnError: The question may no longer be given.
    """
    attempt = await _mine(db, student_id, attempt_id)

    return await _show(db, attempt, await _require(db, attempt))


async def read_overview(db: AsyncSession, student_id: uuid.UUID, lesson: BankLesson) -> BankOverview:
    """How many questions the lesson has, and how many of them the student met and solved.

    Raises:
        BookNotFoundError, LessonNotFoundError: No such lesson.
    """
    await _require_lesson(db, lesson)
    usable = await question_gate.usable_in_lesson(db, Use.PRACTICE, lesson.book_id, lesson.first_page)
    met = await _met(db, student_id)
    here = [met[one.question_id] for one in usable if one.question_id in met]

    return BankOverview(
        **lesson.model_dump(include=set(BankLesson.model_fields)),
        questions=len(usable),
        tried=len(here),
        solved=sum(one.solved_at is not None for one in here),
    )


async def _require_lesson(db: AsyncSession, lesson: BankLesson) -> None:
    lessons = (await list_lessons(db, lesson.book_id)).lessons
    if lesson.first_page not in {one.first_page for one in lessons}:
        raise LessonNotFoundError(f"no lesson of {lesson.book_id} starts on {lesson.first_page}")


# --- what the student does --------------------------------------------------------------------------------------------


class _Done(BaseModel):
    """What the ledger keeps of an operation. Not the question: a repeat reads it anew, and gets nothing that was withdrawn
    in the meantime."""

    attempt_id: uuid.UUID | None


async def _once(
    db: AsyncSession,
    student_id: uuid.UUID,
    operation_id: uuid.UUID,
    action: str,
    asked: BaseModel,
    work: Callable[[], Awaitable[uuid.UUID | None]],
) -> OperationResult:
    """Do it once, and answer with the question as it stands now. ``body`` is a ``BankQuestion``, or ``None``."""

    async def done() -> _Done:
        return _Done(attempt_id=await work())

    result = await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action=f"practice.bank.{action}",
        body=asked,
        status_code=200,
        work=done,
    )
    attempt_id = result.body["attempt_id"]
    question = None if attempt_id is None else await read_attempt(db, student_id, uuid.UUID(attempt_id))

    return OperationResult(result.status_code, question and question.model_dump(mode="json"), result.replayed)


async def give_next(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: BankNext) -> OperationResult:
    """The question the student left open in the lesson, or the next one.

    Raises:
        BookNotFoundError, LessonNotFoundError: No such lesson.
        NoBankQuestionsError: The lesson has no question that may be given.
    """

    async def work() -> uuid.UUID | None:
        await _lock_student(db, student_id)
        await _require_lesson(db, asked)
        going_on = await _open_in_lesson(db, student_id, asked)
        if going_on is not None and not asked.skip:
            return going_on.id

        if going_on is not None:
            going_on.touched_at = datetime.now(UTC)
            await db.flush()
        lesson = (asked.book_id, asked.first_page)
        chosen = await pick(db, student_id, Use.PRACTICE, lesson=lesson)
        if chosen:
            return await _give(db, student_id, chosen[0], "practice")
        if not await question_gate.usable_in_lesson(db, Use.PRACTICE, *lesson):
            raise NoBankQuestionsError(f"nothing to practise on in {lesson}")

        return None

    result = await _once(db, student_id, operation_id, "next", asked, work)

    return OperationResult(result.status_code, {"question": result.body}, result.replayed)


async def give_similar(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: OnAttempt) -> OperationResult:
    """«جرّب سؤال مشابه»: another question on the same idea (D100).

    Raises:
        NoBankAttemptError: The student has no such attempt.
        NoSimilarQuestionError: There is none the student may be given now.
    """

    async def work() -> uuid.UUID:
        await _lock_student(db, student_id)
        attempt = await _mine(db, student_id, asked.attempt_id)
        chosen = await pick(db, student_id, Use.SIMILAR, like=(attempt.question_id, attempt.question_version))
        if not chosen:
            raise NoSimilarQuestionError(f"nothing like {attempt.question_id}")

        return await _give(db, student_id, chosen[0], "similar")

    return await _once(db, student_id, operation_id, "similar", asked, work)


async def _going_on(db: AsyncSession, student_id: uuid.UUID, attempt_id: uuid.UUID) -> tuple[BankAttempt, Stored]:
    await _lock_student(db, student_id)
    attempt = await _mine(db, student_id, attempt_id, lock=True)

    return attempt, await _require(db, attempt)


async def answer(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: BankAnswer, *, consented: bool
) -> OperationResult:
    """Mark one answer. The first is kept whatever comes after it (D241).

    Raises:
        NoBankAttemptError, NoBankOptionError: No such attempt or option.
        BankAttemptFinishedError: It was solved, or the solution is open.
        QuestionWithdrawnError: The question may no longer be given. Nothing is counted (D114).
    """

    async def work() -> uuid.UUID:
        attempt, stored = await _going_on(db, student_id, asked.attempt_id)
        if attempt.finished_at is not None:
            raise BankAttemptFinishedError(f"attempt {attempt.id} is finished")
        assert stored.content is not None
        if asked.option not in {one.id for one in stored.content.options}:
            raise NoBankOptionError(f"{attempt.question_id} has no option {asked.option}")

        now = datetime.now(UTC)
        correct = asked.option == stored.content.answer
        hints = len(await _hints(db, attempt, stored.content))
        if attempt.tries == 0:
            attempt.first_option, attempt.first_correct, attempt.first_with_hints = asked.option, correct, hints
            attempt.first_answered_at = now
        attempt.last_option = asked.option
        attempt.tries += 1
        attempt.touched_at = now
        if correct:
            attempt.solved_at, attempt.solved_with_hints, attempt.finished_at = now, hints, now
        attempt.version += 1
        await db.flush()
        await record_event(db, LEDGER, PRACTICE_SCORED, record_id=attempt.id, record_version=attempt.version)
        place = (attempt.book_id, attempt.lesson_first_page)
        await record(db, student_id, Act.QUESTION_ANSWERED, *place, now, consented=consented)

        return attempt.id

    return await _once(db, student_id, operation_id, "answer", asked, work)


async def open_hint(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: BankHintOpen) -> OperationResult:
    """One of the two hints, the first before the second (D96).

    Raises:
        NoBankAttemptError: The student has no such attempt.
        HintOutOfOrderError: The second was asked for before the first.
        QuestionWithdrawnError: The question may no longer be given.
    """

    async def work() -> uuid.UUID:
        attempt, stored = await _going_on(db, student_id, asked.attempt_id)
        assert stored.content is not None
        if asked.level > len(await _hints(db, attempt, stored.content)) + 1:
            raise HintOutOfOrderError(f"hint {asked.level} of {attempt.activity_id} before the first")
        await record_opening(db, student_id, attempt.activity_id, f"hint_{asked.level}", attempt.question_version)
        attempt.touched_at = datetime.now(UTC)
        await db.flush()

        return attempt.id

    return await _once(db, student_id, operation_id, "hint", asked, work)


async def open_solution(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: OnAttempt) -> OperationResult:
    """The whole solution, when the student asks for it (D93). It ends the attempt, and proves no weakness (D100).

    Raises:
        NoBankAttemptError: The student has no such attempt.
        QuestionWithdrawnError: The question may no longer be given.
    """

    async def work() -> uuid.UUID:
        attempt, stored = await _going_on(db, student_id, asked.attempt_id)
        await record_opening(db, student_id, attempt.activity_id, "solution", attempt.question_version)
        now = datetime.now(UTC)
        attempt.solution_opened_at = attempt.solution_opened_at or now
        attempt.finished_at = attempt.finished_at or now
        attempt.touched_at = now
        attempt.version += 1
        await db.flush()

        return attempt.id

    return await _once(db, student_id, operation_id, "solution", asked, work)
