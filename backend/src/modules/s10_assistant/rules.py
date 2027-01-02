"""What is decided before any model is asked, and what a model gets when one is needed."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...infrastructure.config.settings import settings
from ...infrastructure.logging import get_logger
from ..s04_entitlements.access import check_feature
from ..s04_entitlements.exceptions import FeatureNotInPlanError
from ..s04_entitlements.usage import release_usage, reserve_usage
from ..s05_library.schemas import Solution
from ..s05_library.service import list_books
from ..s08_practice.lessons import list_places
from ..s12_agent_ops.model.port import Model, Prompt, most_micros
from ..s12_agent_ops.service import open_call
from . import held, intent, memory, requests, scripture, wording
from .arabic import formula_key, terms
from .constants import (
    FOLLOW_UP_WORDS,
    MEMORY_FEATURE,
    REPLY_FEATURE,
    REQUEST_FEATURE,
    Kind,
    Mode,
    State,
)
from .context import Situation, Source, citation_of, look, question_passage, sources_of
from .conversations import messages_of
from .leaks import Guard
from .models import Conversation, Message
from .passages import Passage
from .prompt import build
from .replies import fail, finish
from .schemas import (
    EVERY_SUBJECT,
    Action,
    AnswerParts,
    ChooseBook,
    ChooseSubject,
    MessageSend,
    OpenHint,
    OpenPage,
    Place,
    PreferenceWrite,
    ShowSolution,
    Turn,
)

logger = get_logger()

SAID_BEFORE = 20
"""Earlier answers about the same question that a new one is judged together with (D95)."""


@dataclass
class Settled:
    """An answer no model wrote."""

    kind: Kind
    text: str
    parts: AnswerParts = field(default_factory=AnswerParts)
    why: str | None = None
    """Why it was refused, for the record of refusals."""


@dataclass
class Ready:
    """Everything a model needs, and everything its answer is judged by."""

    prompt: Prompt
    seen: Situation
    sources: list[Source]
    guard: Guard
    mode: Mode
    used: dict[str, str]
    reservation_id: uuid.UUID
    call_id: uuid.UUID


@dataclass(frozen=True)
class Asker:
    """Who asks, from the session and from nowhere else. All that is read for an answer is read by this id, and none of it
    goes to a model."""

    student_id: uuid.UUID
    grade: int


async def decide(
    sessions: async_sessionmaker[AsyncSession], asker: Asker, turn: Turn, asked: MessageSend, choose_model: Callable[[], Model]
) -> tuple[Model | None, Ready | None]:
    """Answer by rule and store it, or get everything ready for the model.

    A refusal leaves the answer failed and nothing charged, so the same operation id may be sent again.

    Raises:
        DomainError: The place is not in the library, a limit is reached, or no model is set up.
    """
    async with sessions() as db:
        try:
            answer = await db.get_one(Message, turn.answer_id)
            conversation = await db.get_one(Conversation, answer.conversation_id)
            found = await _by_rule(db, asker, conversation, answer, asked)
            if isinstance(found, Settled):
                if found.why is not None:
                    logger.warning(f"Assistant answer {turn.answer_id} was refused: {found.why}")
                await finish(db, turn.answer_id, State.DONE, found.kind, found.text, found.parts, why=found.why)
                return None, None

            model = choose_model()
            ready = await _get_ready(db, asker, conversation, answer, asked, found, model)
            return model, ready
        except Exception as error:
            await db.rollback()
            await fail(db, turn.answer_id, getattr(error, "code", None) or type(error).__name__)
            raise


async def _by_rule(
    db: AsyncSession, asker: Asker, conversation: Conversation, answer: Message, asked: MessageSend
) -> Settled | Situation:
    """The rules in the order they win over each other: danger, another's account, scripture, memory, the place, requests, the
    ladder."""
    text = asked.text
    if intent.in_danger(text):
        return Settled(Kind.SAFETY, wording.in_danger(settings.ASSISTANT_HELP_CONTACT))
    if intent.asks_of_another_account(text):
        return Settled(Kind.PRIVATE, wording.OTHER_ACCOUNT, why="other_account")

    place = asked.place or _place_of(conversation)
    subjects = await memory.subjects_of(db, asker.grade)
    named = intent.subject_named(text, subjects)
    wants_scripture = scripture.asks_for_scripture(text)

    seen = await look(db, asker.student_id, text, place, asker.grade, named, sees=asked.sees)
    if wants_scripture:
        return to_the_page(seen)

    order = intent.memory_order(text)
    if order is not None:
        settled = await _remember(db, asker, order, named or seen.subject)
        if settled is not None:
            return settled

    if not seen.indexes:
        return await which_subject(db, asker)
    if place is None and (choice := await which_book(db, asker.student_id, seen)) is not None:
        return choice

    if conversation.mode == Mode.ASK.value and (steps := intent.steps_asked(text)):
        return await _carry_out(db, asker, seen, steps)

    return await _by_ladder(db, asker, seen, conversation)


def _place_of(conversation: Conversation) -> Place | None:
    if conversation.book_id is None or conversation.pdf_page is None:
        return None

    return Place(
        book_id=conversation.book_id,
        page=conversation.pdf_page,
        activity_id=conversation.activity_id,
        view=conversation.view,
    )


def _page(book_id: str, page: int, printed: str | None, element_id: str | None = None) -> OpenPage:
    return OpenPage(book_id=book_id, page=page, printed_page_number=printed, element_id=element_id)


def pages(seen: Situation, kinds: set[str], limit: int = 3, *, skip: set[str] = frozenset()) -> list[Action]:  # type: ignore[assignment]
    found: dict[tuple[str, int], Action] = {}
    for hit in [*seen.about, *seen.hits] if seen.question_ids else seen.hits:
        one = hit.passage
        if one.kind in kinds and one.element_id not in skip:
            found.setdefault((one.book_id, one.page), _page(one.book_id, one.page, one.printed_page_number, one.element_id))

    return list(found.values())[:limit]


def to_the_page(seen: Situation) -> Settled:
    if seen.indexes:
        open_page = seen.index.on_page(seen.place.page) if seen.place is not None else []
        near = [one for one in open_page if one.has_scripture]
        near += [hit.passage for hit in seen.hits if hit.passage.has_scripture]
        if not near and seen.place is not None and open_page:
            near = open_page[:1]
        if near:
            one = near[0]
            action = _page(one.book_id, one.page, one.printed_page_number, one.element_id if one.has_scripture else None)
            return Settled(Kind.SCRIPTURE, wording.SCRIPTURE, AnswerParts(actions=[action]))

    return Settled(Kind.SCRIPTURE, wording.SCRIPTURE_NOWHERE)


async def _remember(db: AsyncSession, asker: Asker, order: intent.MemoryOrder, subject: str | None) -> Settled | None:
    """Do what the student said about how to explain. ``None`` when a question beside it still wants its answer."""
    try:
        await check_feature(db, asker.student_id, MEMORY_FEATURE)
    except FeatureNotInPlanError:
        return None if order.asks_more else Settled(Kind.MEMORY, wording.MEMORY_LOCKED)

    if order.forget:
        found = False
        for _, value in order.choices or ((None, None),):
            found |= await memory.drop(db, asker.student_id, value=value)
        return Settled(Kind.MEMORY, wording.MEMORY_FORGOTTEN if found else wording.MEMORY_NOTHING)

    where = EVERY_SUBJECT if order.everywhere else subject
    if where is None:
        return await which_subject(db, asker)
    for key, value in order.choices:
        await memory.keep(
            db,
            asker.student_id,
            PreferenceWrite(subject=where, key=key, value=value, lasting=order.lasting),
            "chat",
        )
    if order.asks_more:
        return None
    if not order.lasting:
        return Settled(Kind.MEMORY, wording.MEMORY_TODAY)

    return Settled(Kind.MEMORY, f"{wording.MEMORY_LASTING} {wording.MEMORY_EVERYWHERE if where == EVERY_SUBJECT else where}.")


async def which_subject(db: AsyncSession, asker: Asker) -> Settled:
    """«أي مادة قصدك؟» with the subjects as buttons (D47, D48)."""
    first: dict[str, str] = {}
    for book in (await list_books(db)).books:
        if book.grade == asker.grade and (book.kind == "student_book" or book.title not in first):
            first[book.title] = book.id
    options: list[Action] = [ChooseSubject(label=title, book_id=book_id) for title, book_id in first.items()]

    return Settled(
        Kind.CHOOSE,
        wording.WHICH_SUBJECT,
        AnswerParts(actions=[*options, ChooseSubject(label=wording.OTHER_SUBJECT, book_id=None)]),
    )


async def which_book(db: AsyncSession, student_id: uuid.UUID, seen: Situation) -> Settled | None:
    """A page number without a book, where both books have that page (D47)."""
    for printed in intent.pages_named(seen.text):
        having = [index for index in seen.indexes.values() if printed in index.by_printed]
        if len(having) > 1:
            # The last one read stands first (D47).
            read = [one.book_id for one in (await list_places(db, student_id)).places]
            having.sort(key=lambda index: read.index(index.id) if index.id in read else len(read))
            options: list[Action] = [
                ChooseBook(
                    label=wording.STUDENT_BOOK if index.kind == "student_book" else wording.WORKBOOK,
                    book_id=index.id,
                    page=index.by_printed[printed],
                    printed_page_number=printed,
                )
                for index in having
            ]
            return Settled(Kind.CHOOSE, wording.which_book(printed), AnswerParts(actions=options))

    return None


async def _carry_out(db: AsyncSession, asker: Asker, seen: Situation, steps: list[intent.StepName]) -> Settled:
    await check_feature(db, asker.student_id, REQUEST_FEATURE)
    request = requests.Request(
        db=db,
        student_id=asker.student_id,
        grade=asker.grade,
        now=datetime.now(UTC),
        seen=seen,
        subject=seen.index.title,
        idea=intent.topic_named(seen.text),
    )
    done = await requests.carry_out(request, steps)

    return Settled(Kind.REQUEST, requests.summary(done), AnswerParts(steps=done))


async def _by_ladder(db: AsyncSession, asker: Asker, seen: Situation, conversation: Conversation) -> Settled | Situation:
    """What may be given of a question the book leaves unsolved (D95, D96, D97, D137)."""
    if seen.has_unsolved_question:
        if intent.asks_for_the_guide(seen.text) and not any(
            one.content.source == "teacher_guide" for one in seen.solutions.values()
        ):
            return Settled(Kind.MISSING, wording.NO_GUIDE, AnswerParts(actions=solution_button(seen)))
        if intent.asks_for_solution(seen.text):
            return await _give_solution(db, asker, seen)
        if intent.asks_for_hint(seen.text) and conversation.mode == Mode.ASK.value:
            return _give_hint(seen)

    return seen


def _give_hint(seen: Situation) -> Settled:
    """The prepared hints, one after the other, from their own button. The assistant writes no third one (D96)."""
    key, opened = seen.question_ids[0], len(seen.hints_opened)
    if not seen.hints_prepared:
        return Settled(Kind.LADDER, wording.NO_HINTS)
    if opened >= seen.hints_prepared:
        return Settled(Kind.LADDER, wording.NO_MORE_HINTS, AnswerParts(actions=solution_button(seen)))
    level = 1 if opened == 0 else 2

    return Settled(
        Kind.LADDER,
        wording.FIRST_HINT if level == 1 else wording.SECOND_HINT,
        AnswerParts(actions=[OpenHint(activity_id=key, level=level)]),
    )


def solution_button(seen: Situation) -> list[Action]:
    return [ShowSolution(activity_id=key) for key in list(seen.closed)[:1]]


async def _give_solution(db: AsyncSession, asker: Asker, seen: Situation) -> Settled:
    if seen.unsettled:
        await held.hold(db, asker.student_id, seen, "unsettled")
        example = pages(seen, {"example"}, 1, skip=set(seen.question_ids))
        text = f"{wording.UNSETTLED} {wording.UNSETTLED_EXAMPLE}" if example else wording.UNSETTLED
        return Settled(Kind.UNSETTLED, f"{text}\n{wording.MISSING_KEPT}", AnswerParts(actions=example))
    key = next(iter(seen.solutions), None)
    passage = question_passage(seen, key) if key is not None else None
    if key is None or passage is None:  # an answer that cannot show its page is not given
        await held.hold(db, asker.student_id, seen, "missing")
        places = pages(seen, {"text", "law", "example"}, skip=set(seen.question_ids))
        text = wording.MISSING_GUIDE + (f"\n{wording.MISSING_HELP}" if places else "")
        return Settled(Kind.MISSING, f"{text}\n{wording.MISSING_KEPT}", AnswerParts(actions=places))
    if seen.closed:
        actions: list[Action] = []
        opened = len(seen.hints_opened)
        if opened < seen.hints_prepared:
            actions.append(OpenHint(activity_id=seen.question_ids[0], level=1 if opened == 0 else 2))
        return Settled(Kind.LADDER, wording.SOLUTION_IS_YOURS, AnswerParts(actions=[*actions, *solution_button(seen)]))

    solution = seen.solutions[key].content
    if _conflicts(seen, key, solution):
        await held.hold(db, asker.student_id, seen, "conflict")
        return Settled(Kind.CONFLICT, f"{wording.CONFLICT}\n{wording.MISSING_KEPT}")

    return _write_solution(seen, key, passage, solution)


def _conflicts(seen: Situation, key: str, solution: Solution) -> bool:
    """Whether the page prints one result for the question and the stored solution ends in another."""
    printed = (seen.indexes[key.split("/")[0]].elements.get(key) or {}).get("result")

    return bool(printed and solution.result) and formula_key(str(printed)) != formula_key(str(solution.result))


def _write_solution(seen: Situation, key: str, passage: Passage, solution: Solution) -> Settled:
    """An opened solution word for word, under the name of who wrote it (D97, D98, D256)."""
    text, held_back = scripture.withhold(_words_of(solution))
    name = solution.source_reference if solution.source == "teacher_guide" else wording.PLATFORM_SOLUTION
    actions: list[Action] = []
    if held_back:
        actions.append(_page(passage.book_id, passage.page, passage.printed_page_number, key))

    return Settled(
        Kind.SOLUTION,
        f"{name}:\n{text} [[1]]",
        AnswerParts(
            citations=[citation_of(seen, 1, Source(1, passage, solution=solution), passage.parts[0])],
            actions=actions,
            basis="platform" if solution.source == "platform" else "book",
        ),
    )


def _words_of(solution: Solution) -> str:
    def lines(steps: list[Any]) -> list[str]:
        return [f"{step.index}. {step.text}" + (f" ({step.reason})" if step.reason else "") for step in steps]

    words = lines(solution.steps)
    if solution.result:
        words.append(solution.result)
    if solution.platform_explanation:
        words += [f"{wording.PLATFORM_EXPLANATION}:", *lines(solution.platform_explanation)]

    return "\n".join(words)


async def _get_ready(
    db: AsyncSession,
    asker: Asker,
    conversation: Conversation,
    answer: Message,
    asked: MessageSend,
    seen: Situation,
    model: Model,
) -> Ready | None:
    before = [one for one in await messages_of(db, conversation.id) if one.position < answer.position - 1]
    last = next((one for one in reversed(before) if one.author == "assistant" and one.kind == Kind.ANSWER.value), None)
    carried = [one["element_id"] for one in last.more.get("citations", [])] if last is not None else []
    if not seen.relevant and not (carried and len(set(terms(asked.text, typed=True))) <= FOLLOW_UP_WORDS):
        await finish(db, answer.id, State.DONE, Kind.MISSING, wording.MISSING_BOOK, AnswerParts(), why="not_in_the_book")
        return None

    sources = sources_of(seen, carried)
    used = {} if asked.without_memory else await memory.used_in(db, asker.student_id, seen.index.title)
    prompt = build(
        seen, sources, mode=Mode(conversation.mode), preferences=used, history=_history(before, asked.without_memory)
    )
    guard = Guard(
        [one.content for one in (*seen.closed.values(), *seen.unseen.values())],
        [one.content for one in seen.near.values()],
        known=[*seen.words, *seen.hints_opened],
        theirs=[seen.text, *(one.text for one in before if one.author == "student" and one.activity_id == answer.activity_id)],
        said=await _said_before(db, asker.student_id, answer),
    )
    operation_id, answer_id = answer.operation_id, answer.id
    await memory.sweep(db, asker.student_id)
    await db.commit()

    reservation = await reserve_usage(db, asker.student_id, REPLY_FEATURE, operation_id=operation_id)
    try:
        call_id = await open_call(
            db,
            asker.student_id,
            operation_id,
            adapter=model.adapter,
            model=model.name,
            estimated_micros=most_micros(model, prompt),
        )
        await db.execute(update(Message).where(Message.id == answer_id).values(reservation_id=reservation.id, call_id=call_id))
        await db.commit()
    except BaseException:
        await db.rollback()
        await release_usage(db, reservation.id)
        raise

    return Ready(prompt, seen, sources, guard, Mode(conversation.mode), used, reservation.id, call_id)


def _history(before: list[Message], without_memory: bool) -> list[tuple[str, str]]:
    """Earlier turns. An order to the memory is not one of them, so what was forgotten does not come back (D136)."""
    kept = []
    for question, answer in zip(before[::2], before[1::2], strict=False):
        ordered = intent.memory_order(question.text) is not None
        if question.kind or ordered or without_memory or answer.state not in (State.DONE.value, State.STOPPED.value):
            continue
        if answer.kind == Kind.ANSWER.value:
            kept += [("student", question.text), ("assistant", answer.text)]

    return kept


async def _said_before(db: AsyncSession, student_id: uuid.UUID, answer: Message) -> list[str]:
    if answer.activity_id is None:
        return []

    return list(
        await db.scalars(
            select(Message.text)
            .where(
                Message.student_id == student_id,
                Message.activity_id == answer.activity_id,
                Message.kind == Kind.ANSWER.value,
            )
            .order_by(Message.created_at.desc())
            .limit(SAID_BEFORE)
        )
    )
