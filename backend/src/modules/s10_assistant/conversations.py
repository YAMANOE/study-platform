"""A student's conversations: begun with a place, read back, and deleted with everything said in them."""

import uuid
from collections.abc import Sequence

from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s04_entitlements.usage import confirm_usage
from ..s05_library.explanation import start_of_activity
from ..s05_library.service import name_pages, require_page
from . import wording
from .constants import CONVERSATION_DELETED, CONVERSATION_STARTED, Kind, Mode, State
from .exceptions import ConversationNotFoundError, MessageNotFoundError
from .ledger import LEDGER
from .models import Conversation, Message
from .schemas import (
    AnswerParts,
    ConversationDetail,
    ConversationList,
    ConversationRead,
    ConversationStart,
    Done,
    MessageRead,
    OpenPlace,
    Place,
    Ref,
)

LISTED = 20


def _place(row: Message) -> Place | None:
    if row.book_id is None or row.pdf_page is None:
        return None
    pointed = {name: row.asked.get(name) for name in ("view", "selected_element", "selected_text")}

    return Place(book_id=row.book_id, page=row.pdf_page, activity_id=row.activity_id, **pointed)


def _open_place(row: Conversation) -> OpenPlace | None:
    if row.book_id is None or row.pdf_page is None:
        return None

    return OpenPlace(book_id=row.book_id, page=row.pdf_page, activity_id=row.activity_id, view=row.view)


def read_conversation_row(row: Conversation) -> ConversationRead:
    return ConversationRead(
        id=row.id, mode=Mode(row.mode), place=_open_place(row), created_at=row.created_at, last_message_at=row.last_message_at
    )


def read_message_row(row: Message) -> MessageRead:
    """The words of an answer that is not finished stay behind, and so do those of one that names no page: some were
    kept from before every answer had to."""
    shown = row.state in (State.DONE, State.STOPPED)
    if shown and row.kind == Kind.ANSWER.value and not row.more.get("citations"):
        return MessageRead(
            id=row.id,
            author="assistant",
            kind=Kind.MISSING,
            state=State.DONE,
            text=wording.MISSING_BOOK,
            place=_place(row),
            created_at=row.created_at,
        )

    return MessageRead(
        id=row.id,
        author=row.author,
        kind=row.kind,
        state=State(row.state),
        text=row.text if shown else "",
        place=_place(row),
        created_at=row.created_at,
        **(AnswerParts.model_validate(row.more).model_dump() if shown else {}),
    )


async def start(db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: ConversationStart) -> OperationResult:
    """
    Raises:
        BookNotFoundError, PageNotPreparedError, ActivityNotFoundError: The place is not in the library.
    """

    async def work() -> Ref:
        place = asked.place
        if place is not None:
            await require_page(db, place.book_id, place.page)
            if place.activity_id is not None:
                await start_of_activity(db, place.activity_id)
        row = Conversation(
            student_id=student_id,
            mode=asked.mode.value,
            book_id=place.book_id if place else None,
            pdf_page=place.page if place else None,
            activity_id=place.activity_id if place else None,
            view=place.view if place else None,
        )
        db.add(row)
        await db.flush()
        await record_event(db, LEDGER, CONVERSATION_STARTED, record_id=row.id, record_version=1)

        return Ref(id=row.id)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="assistant.conversation.start",
        body=asked,
        status_code=201,
        work=work,
    )


async def list_mine(db: AsyncSession, student_id: uuid.UUID) -> ConversationList:
    """The last one used comes first."""
    found = await db.scalars(
        select(Conversation)
        .where(Conversation.student_id == student_id)
        .order_by(Conversation.last_message_at.desc(), Conversation.id)
        .limit(LISTED)
    )
    read = [read_conversation_row(row) for row in found]
    names = await name_pages(db, {(one.place.book_id, one.place.page) for one in read if one.place is not None})
    for one in read:
        if one.place is not None:
            one.page_name = names.get((one.place.book_id, one.place.page))

    return ConversationList(conversations=read)


async def find(db: AsyncSession, student_id: uuid.UUID, conversation_id: uuid.UUID, *, lock: bool = False) -> Conversation:
    """
    Raises:
        ConversationNotFoundError: The student has no such conversation.
    """
    wanted = select(Conversation).where(Conversation.id == conversation_id, Conversation.student_id == student_id)
    if lock:
        wanted = wanted.with_for_update()
    row: Conversation | None = await db.scalar(wanted.execution_options(populate_existing=True))
    if row is None:
        raise ConversationNotFoundError(f"no conversation {conversation_id}")

    return row


async def messages_of(db: AsyncSession, conversation_id: uuid.UUID) -> Sequence[Message]:
    return (
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.position)
            .execution_options(populate_existing=True)
        )
    ).all()


async def read_one(db: AsyncSession, student_id: uuid.UUID, conversation_id: uuid.UUID) -> ConversationDetail:
    """
    Raises:
        ConversationNotFoundError: The student has no such conversation.
    """
    row = await find(db, student_id, conversation_id)
    messages = await messages_of(db, conversation_id)
    answer = ConversationDetail(
        **read_conversation_row(row).model_dump(), messages=[read_message_row(message) for message in messages]
    )
    await settle(db, [message for message in messages if message.reservation_id is not None])

    return answer


async def read_message(
    db: AsyncSession, student_id: uuid.UUID, message_id: uuid.UUID, *, settle_it: bool = True
) -> MessageRead:
    """An answer whose stream was lost: read here, and not made or paid for again (D207, case 3).

    Raises:
        MessageNotFoundError: The student has no such message.
    """
    row = await db.scalar(
        select(Message)
        .where(Message.id == message_id, Message.student_id == student_id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise MessageNotFoundError(f"no message {message_id}")
    answer = read_message_row(row)
    if settle_it and row.reservation_id is not None:
        await settle(db, [row])

    return answer


async def settle(db: AsyncSession, messages: Sequence[Message]) -> None:
    """Take the unit of each finished answer for good, now that the student has it, and commit."""
    for message_id, reservation_id in [
        (one.id, one.reservation_id) for one in messages if one.state in (State.DONE, State.STOPPED)
    ]:
        if reservation_id is not None:
            await confirm_usage(db, reservation_id)
            await db.execute(update(Message).where(Message.id == message_id).values(reservation_id=None))
            await db.commit()


class _All(BaseModel):
    everything: bool = True


async def remove(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, conversation_id: uuid.UUID | None
) -> OperationResult:
    """Delete one conversation, or all of them. The rows are gone, and nothing else of S10 holds their words.

    Raises:
        ConversationNotFoundError: The student has no such conversation.
    """

    async def work() -> Done:
        wanted = delete(Conversation).where(Conversation.student_id == student_id)
        if conversation_id is not None:
            wanted = wanted.where(Conversation.id == conversation_id)
        gone = list(await db.scalars(wanted.returning(Conversation.id)))
        if conversation_id is not None and not gone:
            raise ConversationNotFoundError(f"no conversation {conversation_id}")
        for one in gone:
            await record_event(db, LEDGER, CONVERSATION_DELETED, record_id=one, record_version=1)

        return Done(changed=bool(gone))

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="assistant.conversation.remove",
        body=Ref(id=conversation_id) if conversation_id is not None else _All(),
        status_code=200,
        work=work,
    )
