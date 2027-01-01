"""The model's answer: read as it comes, checked, let out sentence by sentence, and stored once."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime

from anyio import to_thread
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...infrastructure.config.settings import settings
from ...infrastructure.handover import hand_over
from ...infrastructure.logging import get_logger
from ..common.exceptions import DomainError
from ..s04_entitlements.usage import release_usage
from ..s09_exams.access import has_running_exam
from ..s12_agent_ops.model.port import Model, ModelError, Piece, Usage, cost_micros, most_micros
from ..s12_agent_ops.service import close_call, open_call
from . import wording
from .answer_check import AnswerCheck, Refusal, RefusedAnswer, Said
from .constants import (
    Kind,
    Mode,
    State,
)
from .context import citation_of
from .models import Message
from .replies import fail, finish
from .rules import Asker, Ready, pages, solution_button, to_the_page
from .schemas import (
    Action,
    AnswerParts,
    Citation,
    OpenHint,
)

logger = get_logger()

TRIES = 2
WAIT_FOR_NEXT = 10.0
"""Seconds of silence after which the listener is told the answer is still coming."""


@dataclass(frozen=True)
class Heard:
    """One thing told to whoever listens: a checked sentence with the places first met in it, or that it is over."""

    text: str = ""
    citations: tuple[Citation, ...] = ()
    over: bool = False


class _StoppedError(Exception):
    """The student stopped it, or an exam began."""

    def __init__(self, exam: bool) -> None:
        super().__init__("exam" if exam else "student")
        self.exam = exam


def write_apart(
    sessions: async_sessionmaker[AsyncSession], asker: Asker, answer_id: uuid.UUID, ready: Ready, model: Model
) -> "asyncio.Queue[Heard]":
    """Start writing the answer in a task of its own. Whoever reads the queue may leave; the answer is stored."""
    heard: asyncio.Queue[Heard] = asyncio.Queue()

    async def work() -> None:
        try:
            await _write(sessions, asker, answer_id, ready, model, heard)
        finally:
            heard.put_nowait(Heard(over=True))

    hand_over(work(), f"assistant answer {answer_id}")

    return heard


async def listen(heard: "asyncio.Queue[Heard]") -> AsyncIterator[Heard | None]:
    """The answer as it is let out, and ``None`` now and then while nothing comes."""
    while True:
        try:
            one = await asyncio.wait_for(heard.get(), WAIT_FOR_NEXT)
        except TimeoutError:
            yield None
            continue
        if one.over:
            return
        yield one


async def _write(
    sessions: async_sessionmaker[AsyncSession],
    asker: Asker,
    answer_id: uuid.UUID,
    ready: Ready,
    model: Model,
    heard: "asyncio.Queue[Heard]",
) -> None:
    call_id: uuid.UUID | None = ready.call_id
    usage: Usage | None = None
    first_text_at: datetime | None = None
    error: str | None = "unexpected"
    check = _new_check(ready)
    outcome: tuple[State, Kind, str, AnswerParts] | None = None
    try:
        async with asyncio.timeout(settings.MODEL_TOTAL_SECONDS):
            for attempt in range(1, TRIES + 1):
                check, first_text_at = _new_check(ready), None
                try:
                    async for piece in model.answer(ready.prompt):
                        first_text_at = first_text_at or (datetime.now(UTC) if piece.text else None)
                        usage = piece.usage or usage
                        # Apart from the event loop: working a formula out again can take a while.
                        for said in await to_thread.run_sync(_read, check, piece):
                            await _may_go_on(sessions, asker, answer_id)
                            heard.put_nowait(_heard(ready, said))
                        if check.cut:
                            break
                    break
                except ModelError as broken:
                    if not broken.temporary or check.shown or attempt == TRIES:
                        raise
                    call_id = await _try_again(sessions, asker, answer_id, ready, model, call_id, broken.kind)
            for said in await to_thread.run_sync(lambda: list(check.finish())):
                await _may_go_on(sessions, asker, answer_id)
                heard.put_nowait(_heard(ready, said))
        outcome = State.DONE, Kind.ANSWER, check.shown.strip(), _parts(ready, check)
        error = None
    except RefusedAnswer as refused:
        logger.warning(f"Assistant answer {answer_id} was stopped: {refused.why}")
        outcome = _instead(ready, refused.why)
        error = f"refused_{refused.why}"
    except _StoppedError as stopped:
        error = "exam_in_progress" if stopped.exam else None
        if not stopped.exam and check.cited:
            outcome = State.STOPPED, Kind.ANSWER, check.shown.strip(), _parts(ready, check)
    except ModelError as broken:
        error = broken.kind
    except TimeoutError:
        error = "timeout"
    except DomainError as refused_leave:
        error = refused_leave.code or "refused"

    await _store(sessions, answer_id, ready, model, call_id, usage, first_text_at, error, outcome)


def _new_check(ready: Ready) -> AnswerCheck:
    return AnswerCheck(
        sources=ready.sources,
        guard=ready.guard,
        books={*ready.seen.indexes, *ready.seen.guides},
        mode=ready.mode,
        student="\n".join([ready.seen.text, *ready.seen.writing]),
        question="\n".join(ready.seen.words),
    )


def _heard(ready: Ready, said: Said) -> Heard:
    return Heard(said.text, tuple(citation_of(ready.seen, one.n, one.source, one.part) for one in said.cited))


def _read(check: AnswerCheck, piece: Piece) -> list[Said]:
    if piece.ended == "refused":
        raise RefusedAnswer(Refusal.UNFIT)
    if piece.ended == "too_long":
        check.cut = True

    return list(check.add(piece.text)) if piece.text else []


async def _may_go_on(sessions: async_sessionmaker[AsyncSession], asker: Asker, answer_id: uuid.UUID) -> None:
    """Asked before every sentence: an exam that began, or the student's «وقّف», ends the answer there."""
    async with sessions() as db:
        if await has_running_exam(db, asker.student_id):
            raise _StoppedError(exam=True)
        stop = await db.scalar(select(Message.stop_asked).where(Message.id == answer_id))
        if stop is None or stop:
            raise _StoppedError(exam=False)


async def _try_again(
    sessions: async_sessionmaker[AsyncSession],
    asker: Asker,
    answer_id: uuid.UUID,
    ready: Ready,
    model: Model,
    call_id: uuid.UUID | None,
    why: str,
) -> uuid.UUID:
    """Close the broken call and get leave for one more, under the same limits."""
    async with sessions() as db:
        if call_id is not None:
            await close_call(db, call_id, usage=None, cost_micros=None, error=why)
        operation_id = await db.scalar(select(Message.operation_id).where(Message.id == answer_id))
        if operation_id is None:
            raise _StoppedError(exam=False)
        opened = await open_call(
            db,
            asker.student_id,
            operation_id,
            adapter=model.adapter,
            model=model.name,
            estimated_micros=most_micros(model, ready.prompt),
        )
        await db.commit()

        return opened


def _parts(ready: Ready, check: AnswerCheck) -> AnswerParts:
    citations = [citation_of(ready.seen, one.n, one.source, one.part) for one in check.cited.values()]
    kinds = {one.source == "platform" for one in citations}

    return AnswerParts(
        citations=citations,
        basis="mixed" if len(kinds) > 1 else "platform" if kinds == {True} else "book",
        cut=check.cut and ready.mode is Mode.ASK,
        memory_used=sorted(ready.used),
    )


def _instead(ready: Ready, why: Refusal) -> tuple[State, Kind, str, AnswerParts] | None:
    """What the student reads in place of an answer that was stopped. ``None`` where only trying again helps."""
    seen = ready.seen
    if why is Refusal.LEAK:
        actions: list[Action] = []
        if seen.question_ids and len(seen.hints_opened) < seen.hints_prepared:
            level = len(seen.hints_opened) + 1
            actions.append(OpenHint(activity_id=seen.question_ids[0], level=level))
        return State.DONE, Kind.LADDER, wording.STOPPED_LEAK, AnswerParts(actions=[*actions, *solution_button(seen)])
    if why is Refusal.SCRIPTURE:
        settled = to_the_page(seen)
        return State.DONE, settled.kind, settled.text, settled.parts
    if why not in (Refusal.LINK, Refusal.UNFIT, Refusal.RULES_SHOWN, Refusal.EMPTY):
        places = pages(seen, {"text", "law", "example"}) if seen.relevant else []
        return State.DONE, Kind.MISSING, wording.MISSING_BOOK, AnswerParts(actions=places)

    return None


async def _store(
    sessions: async_sessionmaker[AsyncSession],
    answer_id: uuid.UUID,
    ready: Ready,
    model: Model,
    call_id: uuid.UUID | None,
    usage: Usage | None,
    first_text_at: datetime | None,
    error: str | None,
    outcome: tuple[State, Kind, str, AnswerParts] | None,
) -> None:
    """The answer, the end of the call and their events in one transaction. A model's failure costs the student nothing."""
    async with sessions() as db:
        if call_id is not None:
            await close_call(
                db,
                call_id,
                usage=usage,
                cost_micros=cost_micros(model, usage) if usage is not None else None,
                first_text_at=first_text_at,
                error=error,
            )
        kept = False
        if outcome is not None:
            kept = await finish(db, answer_id, *outcome, why=error, commit=False)
        await db.commit()
        answered = outcome is not None and outcome[1] is Kind.ANSWER
        if not (kept and answered):
            await db.execute(update(Message).where(Message.id == answer_id).values(reservation_id=None))
            await db.commit()
            await release_usage(db, ready.reservation_id)
        if outcome is None:
            await fail(db, answer_id, error or "stopped")
