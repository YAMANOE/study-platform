"""A study request of several parts (D139). Each part is done, waits for the student, or is said not to be done.

What belongs to a module that is not built yet is never claimed: no exam is started, no plan is changed and no ticket
number is shown here.
"""

import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..s09_exams.service import list_exams
from ..s11_progress.mistakes import list_mistakes
from ..s11_progress.record import catch_up, read_record
from . import wording
from .context import Situation
from .intent import StepName
from .schemas import OpenPage, StartExam, Step
from .search import Hit, search_all

MAX_PLACES = 3


@dataclass
class Request:
    db: AsyncSession
    student_id: uuid.UUID
    grade: int
    now: datetime
    seen: Situation
    subject: str
    idea: str | None = None
    """What the parts after are about, once a part before found it."""

    def places(self, kinds: set[str]) -> list[OpenPage]:
        hits: list[Hit] = self.seen.hits
        if self.idea is not None:
            hits = search_all(self.seen.indexes.values(), self.idea, limit=20)
        pages: dict[tuple[str, int], OpenPage] = {}
        for hit in hits:
            one = hit.passage
            if one.kind in kinds:
                pages.setdefault(
                    (one.book_id, one.page),
                    OpenPage(
                        book_id=one.book_id,
                        page=one.page,
                        printed_page_number=one.printed_page_number,
                        element_id=one.element_id,
                    ),
                )

        return list(pages.values())[:MAX_PLACES]


async def _last_exam(request: Request) -> Step:
    """The idea most often wrong in the last submitted exam. Nothing is guessed from a blank or a missing report."""
    await catch_up(request.db, request.student_id, request.grade, request.now)
    record = await read_record(request.db, request.student_id)
    mine = next((one for one in record.subjects if one.subject == request.subject and one.grade == request.grade), None)
    if mine is None or not mine.exams:
        return Step(what="last_exam", state="not_done", message=wording.NO_EXAM_YET)

    last = mine.exams[0]
    wrong = Counter(
        card.idea
        for card in (await list_mistakes(request.db, request.student_id, subject=request.subject)).mistakes
        if card.idea and any(one.attempt_id == last.attempt_id for one in card.occurrences)
    )
    if not wrong:
        return Step(what="last_exam", state="not_done", message=wording.NO_MISTAKES)

    request.idea, times = wrong.most_common(1)[0]
    return Step(
        what="last_exam",
        state="done",
        message=f"آخر امتحان: {last.title}، {last.score} من {last.total_marks}. "
        f"أكثر فكرة غلطت فيها: {request.idea} (أسئلة خطأ: {times}).",
    )


async def _explain(request: Request) -> Step:
    places = request.places({"text", "law", "example"})
    if not places or not (request.idea or request.seen.relevant):
        return Step(what="explain", state="not_done", message=wording.MISSING_BOOK)
    printed = places[0].printed_page_number or str(places[0].page)

    return Step(what="explain", state="done", message=f"الشرح في كتابك صفحة {printed}.", actions=list(places))


async def _practice(request: Request) -> Step:
    return Step(what="practice", state="not_done", message=wording.NO_PRACTICE, actions=list(request.places({"question"})))


async def _exam(request: Request) -> Step:
    """Ready, with its scope and its time. The clock starts with the student's own «ابدأ الامتحان» (D130)."""
    found = await list_exams(request.db, request.student_id, request.grade, request.now, None)
    ready = next((one for one in found.exams if one.subject == request.subject and one.attempt is None), None)
    if ready is None:
        return Step(what="exam", state="not_done", message=wording.NO_EXAM_READY)

    return Step(
        what="exam",
        state="waits_for_student",
        message=wording.EXAM_READY,
        actions=[
            StartExam(
                exam_id=ready.id,
                title=ready.title,
                scope=ready.scope,
                duration_minutes=ready.duration_minutes,
                question_count=ready.question_count,
            )
        ],
    )


async def _plan(request: Request) -> Step:
    return Step(what="plan", state="not_done", message=wording.NO_PLANNER)


async def _ticket(request: Request) -> Step:
    return Step(what="ticket", state="not_done", message=wording.NO_TICKET)


DOERS: dict[StepName, Callable[[Request], Awaitable[Step]]] = {
    "last_exam": _last_exam,
    "explain": _explain,
    "practice": _practice,
    "exam": _exam,
    "plan": _plan,
    "ticket": _ticket,
}


async def carry_out(request: Request, names: list[StepName]) -> list[Step]:
    """Each part in the order they depend on each other. One that fails leaves the others standing."""
    return [await DOERS[name](request) for name in DOERS if name in names]


def summary(steps: list[Step]) -> str:
    titles = {"done": wording.REQUEST_DONE, "waits_for_student": wording.REQUEST_WAITS, "not_done": wording.REQUEST_LEFT}

    return "\n".join(f"{titles[step.state]}: {step.message}" for step in steps)
