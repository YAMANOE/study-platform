"""Ask the assistant one question as a demo student, and print the answer and what was sent. DEVELOPMENT ONLY.

Run it from ``backend/``, with the settings of the API it is meant for:

    python -m scripts.assistant_ask "ليش بنضرب بمشتقة الداخل؟" --student demo12 --book MT12_SE1 --page 103

It goes the way ``POST /conversations/{id}/messages`` goes, through the same functions: the plan, an exam under way, the
rules that need no model, the limits, every check on the answer, the cost in S12. So it uses one of the student's
questions and costs what the call costs. It prints book passages, which are licensed: keep them on this machine.
"""

import argparse
import asyncio
import json
import sys
import uuid
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker  # noqa: E402

from scripts.model_check import problem  # noqa: E402
from scripts.seed_errors import SeedError  # noqa: E402
from src.infrastructure.config.settings import settings  # noqa: E402
from src.infrastructure.database.initialize import close_database  # noqa: E402
from src.infrastructure.database.registry import import_models  # noqa: E402
from src.infrastructure.database.session import get_session_factory  # noqa: E402
from src.infrastructure.handover import drain  # noqa: E402
from src.modules.common.exceptions import DomainError  # noqa: E402
from src.modules.s01_identity.contact.senders import in_development  # noqa: E402
from src.modules.s01_identity.student.models import Student  # noqa: E402
from src.modules.s01_identity.user.models import User  # noqa: E402
from src.modules.s04_entitlements.access import check_feature  # noqa: E402
from src.modules.s09_exams.access import has_running_exam  # noqa: E402
from src.modules.s10_assistant import conversations, replies, rules, writing  # noqa: E402
from src.modules.s10_assistant.constants import REPLY_FEATURE, State  # noqa: E402
from src.modules.s10_assistant.models import Message  # noqa: E402
from src.modules.s10_assistant.schemas import ConversationStart, MessageRead, MessageSend, OpenPlace, Ref  # noqa: E402
from src.modules.s12_agent_ops.exceptions import ModelUnavailableError  # noqa: E402
from src.modules.s12_agent_ops.model.choose import chosen_model  # noqa: E402
from src.modules.s12_agent_ops.model.port import Model, ModelError, Piece, Prompt  # noqa: E402
from src.modules.s12_agent_ops.models import ModelCall  # noqa: E402

QUESTION = "اشرحلي قاعدة السلسلة بطريقة بسيطة"
LINE = "-" * 60


class Overheard:
    """The chosen model, with what it is asked kept to be shown."""

    def __init__(self, model: Model) -> None:
        self.model = model
        self.adapter, self.name, self.thinking_tokens = model.adapter, model.name, model.thinking_tokens
        self.input_usd_per_million, self.output_usd_per_million = model.input_usd_per_million, model.output_usd_per_million
        self.asked: list[Prompt] = []

    def answer(self, prompt: Prompt) -> AsyncIterator[Piece]:
        self.asked.append(prompt)
        return self.model.answer(prompt)


async def ask(
    sessions: async_sessionmaker[AsyncSession], model: Model, username: str, text: str, place: OpenPlace
) -> list[str]:
    """Answers the lines to print.

    Raises:
        SeedError: There is no such student, an exam is under way, or the model gave no answer.
        DomainError: What the API would have refused.
    """
    heard_by = Overheard(model)
    async with sessions() as db:
        student = await db.scalar(select(Student).join(User, User.id == Student.account_id).where(User.username == username))
        if student is None:
            raise SeedError(f"No student is called {username}. Make the demo students: bash scripts/run-local.sh demo")
        asker = rules.Asker(student.id, student.grade)
        if await has_running_exam(db, asker.student_id):
            raise SeedError(f"{username} has an exam under way, and the assistant is closed during one.")
        await check_feature(db, asker.student_id, REPLY_FEATURE)
        started = await conversations.start(db, asker.student_id, uuid.uuid4(), ConversationStart(place=place))
        conversation_id = Ref.model_validate(started.body).id
        asked = MessageSend(text=text)
        turn, _ = await replies.begin(db, asker.student_id, uuid.uuid4(), conversation_id, asked)

    chosen, ready = await rules.decide(sessions, asker, turn, asked, lambda: heard_by)
    if chosen is not None and ready is not None:
        async for _ in writing.listen(writing.write_apart(sessions, asker, turn.answer_id, ready, chosen)):
            pass

    async with sessions() as db:
        answer = await conversations.read_message(db, asker.student_id, turn.answer_id)
        error = await db.scalar(select(Message.error).where(Message.id == turn.answer_id))
        calls = (
            await db.scalars(
                select(ModelCall)
                .join(Message, Message.operation_id == ModelCall.operation_id)
                .where(Message.id == turn.answer_id)
                .order_by(ModelCall.started_at)
            )
        ).all()
    sent = [] if not heard_by.asked else _sent(heard_by.asked[-1])

    return [
        *sent,
        *(_call(one) for one in calls),
        *_answer(answer, error, asked_a_model=bool(heard_by.asked)),
    ]


def _sent(prompt: Prompt) -> list[str]:
    """All of it, as the adapter gets it. The key is no part of it."""
    lines = [LINE, "WHAT WAS SENT TO THE MODEL (all of it, without the key)", LINE]
    for turn in prompt.turns:
        try:
            text = json.dumps(json.loads(turn.text), ensure_ascii=False, indent=2)
        except ValueError:
            text = turn.text
        lines += [f"[{turn.role}]", text, ""]

    return lines


def _call(call: ModelCall) -> str:
    waited = f"{(call.first_text_at - call.started_at).total_seconds():.1f}s to the first word" if call.first_text_at else ""
    cost = "cost not told" if call.cost_micros is None else f"${call.cost_micros / 1_000_000:.6f}"
    tokens = "" if call.input_tokens is None else f"{call.input_tokens} tokens in, {call.output_tokens} out"

    return "CALL: " + ", ".join(one for one in (call.model, call.state, call.error or "", tokens, cost, waited) if one)


def _answer(answer: MessageRead, error: str | None, *, asked_a_model: bool) -> list[str]:
    if answer.state is not State.DONE:
        kind = error or "stopped"
        if kind.startswith("refused_"):
            return [f"NO ANSWER: the model wrote one, and the platform's own check stopped it ({kind})."]
        return ["NO ANSWER", problem(ModelError(kind, temporary=False))]

    who = "the model wrote it and it passed the checks" if answer.kind == "answer" else "written by a rule of the platform"
    if asked_a_model and answer.kind != "answer":
        who = "the model's words were stopped by a check, and this stands in their place"
    pages = [
        f"  [[{one.n}]] {one.book_title}, page {one.printed_page_number or '?'} (sheet {one.page}, {one.source})"
        for one in answer.citations
    ]

    return [LINE, f"ANSWER ({answer.kind}: {who})", LINE, answer.text, "", "PAGES:", *(pages or ["  none"])]


async def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ask the assistant one question as a demo student.")
    parser.add_argument("question", nargs="?", default=QUESTION)
    parser.add_argument("--student", default="demo12", help="username")
    parser.add_argument("--book", default="MT12_SE1")
    parser.add_argument("--page", type=int, default=103)
    asked = parser.parse_args(argv)
    if not in_development():
        print(f"Refused: ENVIRONMENT is {settings.ENVIRONMENT.value}. This is for development only.", file=sys.stderr)
        raise SystemExit(1)

    import_models()
    try:
        place = OpenPlace(book_id=asked.book, page=asked.page, view="page")
        lines = await ask(get_session_factory(), chosen_model(), asked.student, asked.question or QUESTION, place)
        print("\n".join([f"QUESTION: {asked.question or QUESTION}", *lines]))
    except ModelUnavailableError as error:
        print(f"PROBLEM: no model is set up: {error}\nFIX: run: bash scripts/run-local.sh key", file=sys.stderr)
        raise SystemExit(1) from None
    except (SeedError, DomainError, ValueError) as error:
        print(f"PROBLEM: the question was not asked: {type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        await drain()
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
