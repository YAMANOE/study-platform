import json
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...infrastructure.database.session import get_session_factory
from ...infrastructure.dependencies import AsyncSessionDep
from ..common.bodies import route_with_body_limit
from ..common.operations import OperationIdDep, run_once
from ..s01_identity.student.routes import CurrentStudentDep
from ..s01_identity.study.access import StudyUse, require_study_device
from ..s04_entitlements.access import ENDED_LONG_AGO, check_feature, require_feature
from ..s05_library.constants import BOOK_ID_MAX_LENGTH, BOOK_ID_PATTERN
from ..s09_exams.access import no_exam_running
from ..s12_agent_ops.exceptions import UNAVAILABLE, ModelUnavailableError
from ..s12_agent_ops.model.choose import chosen_model
from ..s12_agent_ops.model.port import Model
from ..s12_agent_ops.service import ASSISTANT, is_stopped, standing_of
from . import conversations, finding, held, memory, replies, rules, writing
from .constants import (
    BODY_MAX_BYTES,
    EXPLAIN_BACK_FEATURE,
    FIND_FEATURE,
    MEMORY_FEATURE,
    MESSAGE_MAX_LENGTH,
    REPLY_FEATURE,
    Mode,
    State,
)
from .exceptions import BodyTooLargeError, MessageNotFoundError, NoAnswerError
from .ledger import LEDGER
from .schemas import (
    Allowance,
    ConversationDetail,
    ConversationList,
    ConversationStart,
    Done,
    FindResult,
    HeldQuestionList,
    MemoryRead,
    MessageRead,
    MessageSend,
    Place,
    PreferenceForget,
    PreferenceWrite,
    Ref,
    Turn,
)

UNAUTHENTICATED: dict[int | str, dict[str, Any]] = {401: {"description": "Not authenticated"}}
LOCKED: dict[int | str, dict[str, Any]] = {403: {"description": "Not in the student's plan, or no consent yet"}}
CLOSED: dict[int | str, dict[str, Any]] = {
    **LOCKED,
    409: {"description": "An exam is under way, or operation id reused with different content"},
}
CHANGES: dict[int | str, dict[str, Any]] = {**CLOSED, 400: {"description": "Operation id missing or not a UUID"}}
STREAM = "text/event-stream"

router = APIRouter(
    tags=["Assistant"], responses=UNAUTHENTICATED, route_class=route_with_body_limit(BODY_MAX_BYTES, BodyTooLargeError)
)


def answer_sessions() -> async_sessionmaker[AsyncSession]:
    """Sessions for an answer, which is written after the request's own session may be gone."""
    return get_session_factory()


def model_chooser() -> Callable[[], Model]:
    """Asked only when a model is really needed, so what a rule answers needs none."""
    return chosen_model


SessionsDep = Annotated[async_sessionmaker[AsyncSession], Depends(answer_sessions)]
ChooserDep = Annotated[Callable[[], Model], Depends(model_chooser)]

ASKING = require_feature(REPLY_FEATURE)
# What a student said stays theirs to read and to delete when a plan ends (D196).
OWN_WORDS = require_feature(REPLY_FEATURE, after_end=ENDED_LONG_AGO)


@router.get("/allowance", summary="Read whether I can ask, and how much is left", dependencies=[ASKING], responses=LOCKED)
async def read_allowance(caller: CurrentStudentDep, db: AsyncSessionDep, choose: ChooserDep) -> Allowance:
    standing = await standing_of(db, caller.student.id, datetime.now(UTC))
    try:
        choose()
        available = not await is_stopped(db, ASSISTANT)
    except ModelUnavailableError:
        available = False

    return Allowance(
        available=available,
        message=None if available else UNAVAILABLE,
        replies_today=standing.replies_today,
        replies_per_day=standing.replies_per_day,
        near_limit=standing.near_limit,
        again_at=standing.next_day,
    )


@router.get(
    "/find",
    summary="Find a place in my books",
    dependencies=[require_feature(FIND_FEATURE), no_exam_running],
    responses={**CLOSED, 404: {"description": "No such book, or no record for this page"}},
)
async def find_places(
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    text: Annotated[str, Query(min_length=1, max_length=MESSAGE_MAX_LENGTH)],
    book_id: Annotated[str | None, Query(alias="book", pattern=BOOK_ID_PATTERN, max_length=BOOK_ID_MAX_LENGTH)] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
) -> FindResult:
    """By subject, page number, topic or the words of a question. No model takes part."""
    place = Place(book_id=book_id, page=page) if book_id is not None else None

    return await finding.find_places(db, caller.student.id, caller.student.grade, text, place)


@router.post(
    "/conversations",
    response_model=Ref,
    status_code=201,
    summary="Start a conversation about a place",
    dependencies=[no_exam_running, require_study_device()],
    responses={**CHANGES, 404: {"description": "No such book, page or question"}},
)
async def start_conversation(
    asked: ConversationStart, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """The assistant says nothing first (D109, D121): the conversation is empty until the student writes."""
    await check_feature(db, caller.student.id, REPLY_FEATURE)
    if asked.mode is Mode.EXPLAIN_BACK:
        await check_feature(db, caller.student.id, EXPLAIN_BACK_FEATURE)

    return (await conversations.start(db, caller.student.id, operation_id, asked)).as_response()


@router.get("/conversations", summary="List my conversations", dependencies=[OWN_WORDS, no_exam_running], responses=CLOSED)
async def list_conversations(caller: CurrentStudentDep, db: AsyncSessionDep) -> ConversationList:
    return await conversations.list_mine(db, caller.student.id)


@router.get(
    "/conversations/{conversation_id}",
    summary="Read a conversation",
    dependencies=[OWN_WORDS, no_exam_running],
    responses={**CLOSED, 404: {"description": "No such conversation of mine"}},
)
async def read_conversation(conversation_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep) -> ConversationDetail:
    """Closed while an exam runs, because an earlier answer is help too."""
    return await conversations.read_one(db, caller.student.id, conversation_id)


# Deleting asks for no plan, no consent and no particular device: it is always the student's to do.
@router.delete("/conversations/{conversation_id}", response_model=Done, summary="Delete a conversation")
async def delete_conversation(
    conversation_id: uuid.UUID, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """With everything said in it. It does not come back."""
    return (await conversations.remove(db, caller.student.id, operation_id, conversation_id)).as_response()


@router.delete("/conversations", response_model=Done, summary="Delete all my conversations")
async def delete_conversations(operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    return (await conversations.remove(db, caller.student.id, operation_id, None)).as_response()


def _event(name: str, data: Any) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageRead,
    summary="Ask, and read the answer as it is written",
    dependencies=[no_exam_running, require_study_device()],
    responses={
        **CHANGES,
        200: {"content": {STREAM: {}}, "description": "The answer whole, or as a stream for ``Accept: text/event-stream``"},
        403: {"description": "Not in the plan, no consent yet, or a limit is reached"},
        404: {"description": "No such conversation of mine, or no such place"},
        409: {"description": "An exam or another answer is under way, or operation id reused with different content"},
        503: {"description": "The assistant is off, or the model gave no answer. Nothing was charged"},
    },
)
async def send_message(
    conversation_id: uuid.UUID,
    asked: MessageSend,
    request: Request,
    operation_id: OperationIdDep,
    caller: CurrentStudentDep,
    db: AsyncSessionDep,
    sessions: SessionsDep,
    choose: ChooserDep,
) -> Response:
    """The same operation id gives the same answer and is charged once, however often it is sent (D207)."""
    student = caller.student
    await check_feature(db, student.id, REPLY_FEATURE)
    turn, to_do = await replies.begin(db, student.id, operation_id, conversation_id, asked)
    asker = rules.Asker(student.id, student.grade)
    heard = None
    if to_do:
        model, ready = await rules.decide(sessions, asker, turn, asked, choose)
        if model is not None and ready is not None:
            heard = writing.write_apart(sessions, asker, turn.answer_id, ready, model)

    if STREAM not in request.headers.get("Accept", ""):
        if heard is not None:
            async for _ in writing.listen(heard):
                pass
        answer = await _answer(sessions, student.id, turn)
        return JSONResponse(answer.model_dump(mode="json"))

    async def told() -> AsyncIterator[str]:
        yield _event("begin", turn.model_dump(mode="json"))
        if heard is not None:
            async for text in writing.listen(heard):
                yield ": still writing\n\n" if text is None else _event("text", {"text": text})
        try:
            answer = await _answer(sessions, student.id, turn, settle=False)
        except NoAnswerError as error:
            yield _event("error", {"code": error.code, **error.extra})
            return
        yield _event("end", answer.model_dump(mode="json"))
        # Reached only when the last event was taken, which is when the unit is owed (D207).
        await _answer(sessions, student.id, turn)

    # X-Accel-Buffering keeps nginx from holding the answer back until it is whole.
    headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}

    return StreamingResponse(told(), media_type=STREAM, headers=headers)


async def _answer(
    sessions: async_sessionmaker[AsyncSession], student_id: uuid.UUID, turn: Turn, *, settle: bool = True
) -> MessageRead:
    async with sessions() as db:
        answer = await conversations.read_message(db, student_id, turn.answer_id, settle_it=settle)
    if answer.state in (State.FAILED, State.PENDING):
        raise NoAnswerError(turn.answer_id)

    return answer


@router.get(
    "/messages/{message_id}",
    summary="Read one message",
    dependencies=[OWN_WORDS, no_exam_running],
    responses={**CLOSED, 404: {"description": "No such message of mine"}},
)
async def read_message(message_id: uuid.UUID, caller: CurrentStudentDep, db: AsyncSessionDep) -> MessageRead:
    """For an answer whose stream was lost. While ``state`` is ``pending`` it is still being written."""
    return await conversations.read_message(db, caller.student.id, message_id)


@router.post(
    "/messages/{message_id}/stop",
    response_model=Done,
    summary="Stop an answer where it is",
    responses={404: {"description": "No such message of mine"}},
)
async def stop_message(
    message_id: uuid.UUID, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """What was said stays (D138). «كمّل» is a new message, and the conversation goes on from there."""

    async def work() -> Done:
        if not await replies.ask_to_stop(db, caller.student.id, message_id):
            raise MessageNotFoundError(f"no message {message_id}")
        return Done(changed=True)

    return (
        await run_once(
            db,
            LEDGER,
            actor=f"student:{caller.student.id}",
            operation_id=operation_id,
            action="assistant.message.stop",
            body=Ref(id=message_id),
            status_code=200,
            work=work,
        )
    ).as_response()


@router.get(
    "/memory",
    summary="Read what the assistant remembers of me",
    dependencies=[require_feature(MEMORY_FEATURE, after_end=ENDED_LONG_AGO)],
    responses=LOCKED,
)
async def read_memory(caller: CurrentStudentDep, db: AsyncSessionDep) -> MemoryRead:
    return await memory.read(db, caller.student.id)


@router.put(
    "/memory/preferences",
    response_model=Done,
    summary="Choose how I like things explained",
    dependencies=[require_study_device(StudyUse.WRITE)],
    responses={**CHANGES, 404: {"description": "No such subject in my grade"}},
)
async def write_preference(
    asked: PreferenceWrite, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    await check_feature(db, caller.student.id, MEMORY_FEATURE)
    return (await memory.write(db, caller.student.id, caller.student.grade, operation_id, asked)).as_response()


@router.post("/memory/forget", response_model=Done, summary="Make the assistant forget")
async def forget(
    asked: PreferenceForget, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep
) -> Response:
    """Everything, a subject, or one thing. Attempts, exams and marks are not touched (D136)."""
    return (await memory.forget(db, caller.student.id, operation_id, asked)).as_response()


@router.get(
    "/held-questions",
    summary="List questions kept until their reference is mended",
    dependencies=[OWN_WORDS, no_exam_running],
    responses=CLOSED,
)
async def list_held_questions(caller: CurrentStudentDep, db: AsyncSessionDep) -> HeldQuestionList:
    """``mended`` ones can be gone back to, with the student's sheet as it was (D137)."""
    return await held.list_held(db, caller.student.id)


@router.delete("/held-questions/{held_id}", response_model=Done, summary="Let a kept question go")
async def let_go(held_id: uuid.UUID, operation_id: OperationIdDep, caller: CurrentStudentDep, db: AsyncSessionDep) -> Response:
    return (await held.let_go(db, caller.student.id, operation_id, held_id)).as_response()
