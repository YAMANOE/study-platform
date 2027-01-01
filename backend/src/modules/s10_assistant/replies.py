"""One question and its answer, as they are stored.

1. ``begin`` writes the question and an empty answer under the operation id, and commits.
2. ``rules.decide`` answers what a rule answers. For the rest it holds a unit of S04, gets leave from S12 and builds the
   prompt.
3. ``writing.write_apart`` runs apart from the request, so a lost connection does not lose the answer, and lets out what
   was checked. Both end in ``finish`` or ``fail``.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import run_once
from . import intent
from .constants import (
    LEASE,
    MESSAGE_ANSWERED,
    MESSAGE_ASKED,
    Kind,
    State,
)
from .conversations import find
from .exceptions import AnswerInProgressError
from .ledger import LEDGER
from .models import Message
from .schemas import (
    AnswerParts,
    MessageSend,
    Turn,
)


async def begin(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, conversation_id: uuid.UUID, asked: MessageSend
) -> tuple[Turn, bool]:
    """Store the question. Answers its ids, and whether an answer is still to be made.

    Raises:
        ConversationNotFoundError: The student has no such conversation.
        AnswerInProgressError: Another answer is being written in it.
    """

    async def work() -> Turn:
        now = datetime.now(UTC)
        row = await find(db, student_id, conversation_id, lock=True)
        writing = await db.scalar(
            select(Message.id).where(
                Message.conversation_id == row.id, Message.state == State.PENDING.value, Message.begun_at > now - LEASE
            )
        )
        if writing is not None:
            raise AnswerInProgressError(writing)

        place = asked.place
        if place is not None and asked.sees.page:
            row.book_id, row.pdf_page, row.activity_id = place.book_id, place.page, place.activity_id
            row.view = place.view
        row.last_message_at = now
        last = await db.scalar(select(func.max(Message.position)).where(Message.conversation_id == row.id)) or 0
        danger = intent.in_danger(asked.text)
        extra: dict[str, Any] = {"without_memory": asked.without_memory}
        if place is not None and not danger:
            extra |= place.model_dump(include={"view", "selected_element", "selected_text"}, exclude_none=True)
        # Kept with the message whatever is switched off: the ladder is counted by it (D95), and no model is sent it.
        about = {
            "book_id": place.book_id if place else row.book_id,
            "pdf_page": place.page if place else row.pdf_page,
            "activity_id": place.activity_id if place else row.activity_id,
        }
        both: dict[str, Any] = {"conversation_id": row.id, "student_id": student_id, "operation_id": operation_id, **about}
        question = Message(
            position=last + 1,
            author="student",
            kind=Kind.SAFETY.value if danger else None,
            text="" if danger else asked.text,
            asked=extra,
            **both,
        )
        answer = Message(position=last + 2, author="assistant", state=State.PENDING.value, **both)
        db.add_all([question, answer])
        await db.flush()
        await record_event(db, LEDGER, MESSAGE_ASKED, record_id=question.id, record_version=1)

        return Turn(question_id=question.id, answer_id=answer.id)

    done = await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action=f"assistant.message.send:{conversation_id}",
        body=asked,
        status_code=200,
        work=work,
    )
    turn = Turn.model_validate(done.body)
    if not done.replayed:
        return turn, True

    # The same request again. A failed answer, or one whose program died, may be made now; a finished one is read.
    now = datetime.now(UTC)
    taken = await db.scalar(
        update(Message)
        .where(
            Message.id == turn.answer_id,
            or_(
                Message.state == State.FAILED.value,
                (Message.state == State.PENDING.value) & (Message.begun_at <= now - LEASE),
            ),
        )
        .values(state=State.PENDING.value, begun_at=now, error=None, stop_asked=False)
        .returning(Message.id)
    )
    await db.commit()
    if taken is not None:
        return turn, True
    state = await db.scalar(select(Message.state).where(Message.id == turn.answer_id))
    if state == State.PENDING.value:
        raise AnswerInProgressError(turn.answer_id)

    return turn, False


async def finish(
    db: AsyncSession,
    answer_id: uuid.UUID,
    state: State,
    kind: Kind,
    text: str,
    parts: AnswerParts,
    *,
    why: str | None = None,
    commit: bool = True,
) -> bool:
    """Write the answer down with its event. False when the student deleted the conversation meanwhile.

    ``why`` is the reason an answer was refused and this one stands in its place.
    """
    done = await db.scalar(
        update(Message)
        .where(Message.id == answer_id, Message.state == State.PENDING.value)
        .values(
            state=state.value,
            kind=kind.value,
            text=text,
            more=parts.model_dump(mode="json"),
            error=why,
            ended_at=datetime.now(UTC),
        )
        .returning(Message.id)
    )
    if done is not None:
        await record_event(db, LEDGER, MESSAGE_ANSWERED, record_id=answer_id, record_version=1)
    if commit:
        await db.commit()

    return done is not None


async def fail(db: AsyncSession, answer_id: uuid.UUID, error: str) -> None:
    """Mark the answer failed, and commit. The same operation id may try again."""
    await db.execute(
        update(Message)
        .where(Message.id == answer_id, Message.state == State.PENDING.value)
        .values(state=State.FAILED.value, error=error[:40], ended_at=datetime.now(UTC))
    )
    await db.commit()


async def ask_to_stop(db: AsyncSession, student_id: uuid.UUID, answer_id: uuid.UUID) -> bool:
    """Whether the student has such an answer. It ends before its next sentence and keeps what was said (D138)."""
    found = await db.scalar(
        update(Message)
        .where(Message.id == answer_id, Message.student_id == student_id, Message.author == "assistant")
        .values(stop_asked=True)
        .returning(Message.id)
    )

    return found is not None
