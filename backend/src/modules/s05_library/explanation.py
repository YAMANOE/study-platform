"""The explanation of an activity, built from what the book prints (D180, D253).

Nothing here is written by the platform: the steps, their reasons and the result are the page record's, in printed
order. Only the times are made up, by the rule in ``constants``.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .constants import (
    BOARD_DRAFT_VERSION,
    REASON_MS_PER_CHARACTER,
    REVIEWED,
    STEP_BASE_MS,
    STEP_MAX_MS,
    STEP_MIN_MS,
    STEP_MS_PER_SYMBOL,
    UNREVIEWED,
    UNSETTLED,
)
from .exceptions import ActivityNotFoundError
from .models import BookPage, QuestionSolution
from .schemas import ExplanationQuestion, ExplanationRead, ExplanationStep, Solution, SolutionStep

ACTIVITY_TYPES = {"example", "question"}
CONTINUES = "continues_on_next_page"
SYMBOL = re.compile(r"\\[A-Za-z]+|[^\s{}$\\]")


@dataclass(frozen=True)
class _Part:
    """What one page holds of an element that may run over several."""

    page: BookPage
    element: dict[str, Any]


class _Book:
    """The pages of one book, each read once."""

    def __init__(self, db: AsyncSession, book_id: str) -> None:
        self._db = db
        self._book_id = book_id
        self._pages: dict[int, BookPage | None] = {}

    async def page(self, pdf_page: int) -> BookPage | None:
        if pdf_page not in self._pages:
            self._pages[pdf_page] = await self._db.get(BookPage, (self._book_id, pdf_page))

        return self._pages[pdf_page]

    async def part(self, element_id: str) -> _Part | None:
        page = await self.page(_page_of(element_id))
        if page is None:
            return None

        for element in page.record["elements"]:
            if element["id"] == element_id:
                return _Part(page, element)

        return None

    async def back_to_start(self, part: _Part) -> tuple[list[_Part], bool]:
        """The parts up to this one, first page first, and whether the beginning is on a page we do not have."""
        parts = [part]
        while True:
            first = parts[0]
            previous = await self.page(first.page.pdf_page - 1)
            if previous is None:
                return parts, _starts_before_its_page(first.element)

            source = next((source for source, target in _continuations(previous) if target == first.element["id"]), None)
            found = await self.part(source) if source is not None else None
            if found is None:
                return parts, False

            parts.insert(0, found)

    async def on_to_end(self, part: _Part) -> tuple[list[_Part], bool]:
        """The parts after this one, and whether the rest is on a page we do not have."""
        parts: list[_Part] = []
        while True:
            here = parts[-1] if parts else part
            target = next((target for source, target in _continuations(here.page) if source == here.element["id"]), None)
            if target is None:
                return parts, False

            found = await self.part(target)
            if found is None or found.page.pdf_page <= here.page.pdf_page:
                return parts, True

            parts.append(found)


def _page_of(element_id: str) -> int:
    return int(element_id.split("/")[1][1:])


def _continuations(page: BookPage) -> Iterator[tuple[str, str]]:
    for relation in page.record["relations"]:
        if relation["type"] == CONTINUES:
            yield relation["source"], relation["target"]


def _starts_before_its_page(element: dict[str, Any]) -> bool:
    """Whether this is the tail of an example: first on its page, with neither a label nor a statement."""
    return (
        element["type"] == "example"
        and element["reading_order"] == 0
        and not element["text"]
        and element["printed_label"] is None
    )


async def _find_activity(book: _Book, activity_id: str) -> _Part:
    part = await book.part(activity_id)
    if part is None or part.element["type"] not in ACTIVITY_TYPES:
        raise ActivityNotFoundError(f"no activity {activity_id}")

    return part


async def start_of_activity(db: AsyncSession, activity_id: str) -> str:
    """The id of the activity where it starts, which differs when ``activity_id`` is its part on a later page.

    Other modules keep a student's work under this id, so it is the same work from either page.

    Raises:
        ActivityNotFoundError: No loaded page has such an example or question.
    """
    book = _Book(db, activity_id.split("/")[0])
    parts, _ = await book.back_to_start(await _find_activity(book, activity_id))

    return str(parts[0].element["id"])


async def read_explanation(db: AsyncSession, activity_id: str) -> ExplanationRead:
    """The board draft of an activity, or why there is none."""
    return (await read_explanation_with_pages(db, activity_id))[0]


async def read_explanation_with_pages(db: AsyncSession, activity_id: str) -> tuple[ExplanationRead, list[int]]:
    """The same, and the pages its words are printed on.

    An activity with a page missing is not shown in part (D200, S05).

    Raises:
        ActivityNotFoundError: No loaded page has such an example or question.
    """
    book = _Book(db, activity_id.split("/")[0])
    asked = await _find_activity(book, activity_id)
    before, begins_elsewhere = await book.back_to_start(asked)
    after, ends_elsewhere = await book.on_to_end(asked)
    parts = before + after
    start = str(parts[0].element["id"])

    questions, steps = _gather(parts)
    if not steps and not (begins_elsewhere or ends_elsewhere):
        return ExplanationRead(activity_id=start, status="not_prepared", not_prepared_reason="no_steps"), []

    statement, statement_elsewhere = await _statement_above(book, parts[0])
    if begins_elsewhere or ends_elsewhere or statement_elsewhere or _lacks_first_step(steps):
        return ExplanationRead(activity_id=start, status="not_prepared", not_prepared_reason="page_missing"), []

    pages = {part.page.pdf_page: part.page for part in parts}.values()
    timed = _on_the_clock(steps)
    results = [part.element["result"] for part in parts if part.element["result"]]

    shown = ExplanationRead(
        activity_id=start,
        status="board_draft",
        # Every page starts at version 1, so an activity nobody reloaded is at BOARD_DRAFT_VERSION.
        version=BOARD_DRAFT_VERSION + sum(page.version - 1 for page in pages),
        review_status=REVIEWED if all(page.review_status == REVIEWED for page in pages) else UNREVIEWED,
        duration_ms=timed[-1].end_ms,
        question=_join([part.element["text"] for part in [*statement, *parts]]) or None,
        questions=questions,
        steps=timed,
        result=results[-1] if results else None,
    )

    return shown, sorted({part.page.pdf_page for part in [*statement, *parts]})


@dataclass(frozen=True)
class WorkedOut:
    """A question in words, with the solution it is corrected against: the book's own steps, or the one loaded for it."""

    question: str
    steps: list[SolutionStep]
    result: str | None


async def read_worked_out(db: AsyncSession, activity_id: str) -> WorkedOut:
    """
    Raises:
        ActivityNotFoundError: No loaded page has such an example or question.
    """
    printed = await read_explanation(db, activity_id)
    if printed.steps:
        question = _join([printed.question or "", *(one.text for one in printed.questions)])
        steps = [SolutionStep(index=one.index, text=one.text, reason=one.reason or None) for one in printed.steps if one.text]
        return WorkedOut(question, steps, printed.result)

    book = _Book(db, activity_id.split("/")[0])
    parts, _ = await book.back_to_start(await _find_activity(book, activity_id))
    above, _ = await _statement_above(book, parts[0])
    stored = await db.scalar(select(QuestionSolution.content).where(QuestionSolution.activity_id == parts[0].element["id"]))
    solution = Solution.model_validate(stored) if stored is not None else None

    return WorkedOut(
        _join([part.element["text"] for part in [*above, *parts]]),
        (solution.steps or solution.platform_explanation or []) if solution else [],
        solution.result if solution else None,
    )


async def _statement_above(book: _Book, part: _Part) -> tuple[list[_Part], bool]:
    """The parts printed above a question that belong to it, outermost first, and whether some are on a missing page."""
    above: list[_Part] = []
    missing = False
    while part.element["parent_id"] is not None:
        parent = await book.part(part.element["parent_id"])
        if parent is None:
            break

        parts, begins_elsewhere = await book.back_to_start(parent)
        above = parts + above
        missing = missing or begins_elsewhere
        part = parts[0]

    return above, missing


def _join(texts: list[str]) -> str:
    """One statement from its pieces. A page that repeats the piece before it adds nothing."""
    kept: list[str] = []
    for text in texts:
        if text and text not in kept:
            kept.append(text)

    return " ".join(kept)


def _elements_under(part: _Part) -> list[dict[str, Any]]:
    """The element's children, and theirs, in reading order."""
    parent_of = {element["id"]: element["parent_id"] for element in part.page.record["elements"]}

    def is_under(element_id: str) -> bool:
        seen = set()
        while (parent := parent_of.get(element_id)) is not None and parent not in seen:
            if parent == part.element["id"]:
                return True
            seen.add(parent)
            element_id = parent

        return False

    return sorted(
        (element for element in part.page.record["elements"] if is_under(element["id"])),
        key=lambda element: element["reading_order"],
    )


@dataclass(frozen=True)
class _Step:
    element: dict[str, Any]
    question_id: str | None


def _gather(parts: list[_Part]) -> tuple[list[ExplanationQuestion], list[_Step]]:
    """The numbered questions and the steps under an activity, in printed order.

    A question that runs onto the next page is one question, known by the id it starts with.
    """
    start_of: dict[str, str] = {}
    for part in parts:
        for source, target in _continuations(part.page):
            start_of[target] = start_of.get(source, source)

    questions: dict[str, ExplanationQuestion] = {}
    steps: list[_Step] = []
    whole = parts[0].element
    for part in parts:
        for element in _elements_under(part):
            if element["type"] == "question":
                question_id = start_of.get(element["id"], element["id"])
                known = questions.get(question_id)
                questions[question_id] = ExplanationQuestion(
                    id=question_id,
                    number=known.number if known else element["number"],
                    text=_join([known.text, element["text"]]) if known else element["text"],
                    result=element["result"] or (known.result if known else None),
                )
            elif element["type"] == "solution_step":
                owner = element["parent_id"]
                if owner == part.element["id"]:
                    question_id = whole["id"] if whole["type"] == "question" else None
                else:
                    question_id = start_of.get(owner, owner)
                steps.append(_Step(element, question_id))

    return list(questions.values()), steps


def _lacks_first_step(steps: list[_Step]) -> bool:
    """Whether some solution starts after its first step, so its beginning is on a page we do not have."""
    first: dict[str | None, int] = {}
    for step in steps:
        first.setdefault(step.question_id, step.element["step_number"])

    return any(number != 1 for number in first.values())


def step_duration_ms(text: str, reason: str | None) -> int:
    """How long a step stays on the board, by the rule in ``constants``."""
    wanted = STEP_BASE_MS + STEP_MS_PER_SYMBOL * len(SYMBOL.findall(text)) + REASON_MS_PER_CHARACTER * len(reason or "")

    return min(max(wanted, STEP_MIN_MS), STEP_MAX_MS)


def _on_the_clock(steps: list[_Step]) -> list[ExplanationStep]:
    timed = []
    now = 0
    for index, step in enumerate(steps, start=1):
        element = step.element
        end = now + step_duration_ms(element["text"], element["reason"])
        timed.append(
            ExplanationStep(
                id=element["id"],
                question_id=step.question_id,
                index=index,
                text=element["text"],
                reason=element["reason"],
                unresolved=UNSETTLED if element["unresolved"] is not None else None,
                start_ms=now,
                end_ms=end,
            )
        )
        now = end

    return timed
