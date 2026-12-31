"""What the student is looking at, and what of the platform's own material goes with their question."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..s05_library.exceptions import ActivityNotFoundError, BookNotFoundError, PageNotPreparedError
from ..s05_library.explanation import start_of_activity
from ..s05_library.material import StoredSolution, books_of_subject, read_solutions
from ..s05_library.schemas import Solution
from ..s08_practice.evidence import solutions_opened
from ..s08_practice.hints import read_hints
from . import wording
from .arabic import terms
from .constants import MAX_SOURCES, RELEVANT, RELEVANT_WORDS, SAME_QUESTION
from .intent import pages_named
from .passages import Passage
from .private import without_private
from .schemas import Citation, Place
from .search import BookIndex, Hit, index_of, search_all

NEAR_THE_PLACE = 3
"""Passages of the open page that go along whatever was asked."""


@dataclass(frozen=True)
class Source:
    """One thing the model may read and name, by its number."""

    n: int
    passage: Passage
    solution: Solution | None = None

    def citation(self, index: BookIndex) -> Citation:
        kind = self.solution.source if self.solution else "book"
        label = None
        if self.solution is not None:
            label = self.solution.source_reference if kind == "teacher_guide" else wording.PLATFORM_SOLUTION

        return Citation(
            n=self.n,
            source=kind,
            book_id=index.id,
            book_title=index.title,
            book_kind=index.kind,
            page=self.passage.page,
            printed_page_number=self.passage.printed_page_number,
            element_id=self.passage.element_id,
            label=label,
        )


@dataclass
class Situation:
    """Everything decided about a question before any model is asked."""

    text: str
    place: Place | None
    indexes: dict[str, BookIndex]
    """The open book first, and the subject's other book after it."""
    activity: dict[str, Any] | None = None
    question_ids: list[str] = field(default_factory=list)
    """The questions asked about: the open one with its branches, or the one whose words the student copied."""
    words: list[str] = field(default_factory=list)
    """Those questions as printed, with what stands over them."""
    hits: list[Hit] = field(default_factory=list)
    """What the student's own words find."""
    about: list[Hit] = field(default_factory=list)
    """What the open question's words find: for «مش فاهم», which finds nothing."""
    solutions: dict[str, StoredSolution] = field(default_factory=dict)
    opened: set[str] = field(default_factory=set)
    near: dict[str, StoredSolution] = field(default_factory=dict)
    hints_prepared: int = 0
    hints_opened: list[str] = field(default_factory=list)
    unsettled: bool = False

    @property
    def index(self) -> BookIndex:
        return next(iter(self.indexes.values()))

    @property
    def subject(self) -> str | None:
        return self.index.title if self.indexes else None

    @property
    def closed(self) -> dict[str, StoredSolution]:
        """Solutions of the question that the student has not opened."""
        return {key: one for key, one in self.solutions.items() if key not in self.opened}

    @property
    def has_unsolved_question(self) -> bool:
        """Whether it is about a question the book leaves to the student, and not a printed example."""
        return bool(self.question_ids)

    @property
    def relevant(self) -> bool:
        """Whether the books hold something to answer from."""
        if self.place is not None and (self.place.selected_element or self.place.activity_id):
            return True
        if self.place is not None and len(set(terms(self.text, typed=True))) <= 2:
            return True  # «ليش هون؟» is about the open page

        return any(_speaks_of_it(hit) for hit in self.hits[:3])


def _speaks_of_it(hit: Hit) -> bool:
    return hit.matched >= RELEVANT or hit.words >= RELEVANT_WORDS


async def look(
    db: AsyncSession,
    student_id: uuid.UUID,
    text: str,
    place: Place | None,
    subject: tuple[str, int] | None,
    *,
    first_book: str | None = None,
) -> Situation:
    """Gather the place, the question and the pages that speak of it. ``first_book`` names a book without a page.

    Raises:
        BookNotFoundError, PageNotPreparedError, ActivityNotFoundError: The place is not in the library.
    """
    indexes: dict[str, BookIndex] = {}
    if place is not None:
        index = await index_of(db, place.book_id)
        if index is None:
            raise BookNotFoundError(f"no book {place.book_id}")
        if place.page not in index.page_versions:
            raise PageNotPreparedError(f"no record for page {place.page} of {place.book_id}")
        indexes[index.id] = index
        subject = (index.title, index.grade)
    if first_book is not None and (index := await index_of(db, first_book)) is not None:
        indexes[index.id] = index
        subject = (index.title, index.grade)
    if subject is not None:
        for book_id in await books_of_subject(db, *subject):
            if book_id not in indexes and (other := await index_of(db, book_id)) is not None:
                indexes[book_id] = other

    seen = Situation(text=text, place=place, indexes=indexes)
    if not indexes:
        return seen

    lesson = seen.index.lesson_of.get(place.page) if place is not None else None
    asked = without_private(text, mark=False)
    if place is not None and place.selected_text:
        asked = f"{asked}\n{place.selected_text}"
    seen.hits = search_all(indexes.values(), asked, lesson=lesson, limit=MAX_SOURCES * 2)
    _add_named_pages(seen)
    await _find_question(db, seen)
    if seen.words:
        own = {*seen.question_ids, seen.activity["id"] if seen.activity else None}
        found = search_all(indexes.values(), "\n".join(seen.words), lesson=lesson, limit=MAX_SOURCES * 2)
        seen.about = [hit for hit in found if hit.passage.element_id not in own and _speaks_of_it(hit)]
    await _read_ladder(db, student_id, seen)

    return seen


def _add_named_pages(seen: Situation) -> None:
    """«صفحة 45» is a page of the open book, by the number printed on it (D121)."""
    for printed in pages_named(seen.text):
        page = seen.index.by_printed.get(printed)
        if page is not None:
            named = [Hit(passage, 0.0, 1.0) for passage in seen.index.on_page(page)[:4]]
            seen.hits = named + [hit for hit in seen.hits if hit.passage not in [one.passage for one in named]]


async def _find_question(db: AsyncSession, seen: Situation) -> None:
    place = seen.place
    found: list[str] = []
    if place is not None and place.activity_id is not None:
        element = seen.index.elements.get(place.activity_id)
        if element is None or element["type"] not in ("example", "question"):
            raise ActivityNotFoundError(f"no activity {place.activity_id}")
        start = await start_of_activity(db, place.activity_id)
        seen.activity = dict(seen.index.elements.get(start, element))
        found += [start, place.activity_id]
    # A question copied into the message is that question, whatever is open.
    for hit in seen.hits[:3]:
        enough = len(set(terms(seen.text, typed=True))) >= 4
        if hit.passage.kind in ("question", "example") and enough and hit.matched >= SAME_QUESTION:
            found.append(hit.passage.element_id)
            break

    for activity_id in dict.fromkeys(found):
        book = seen.indexes[activity_id.split("/")[0]]
        seen.words += _words_over(book, activity_id)
        for key in _family(book, activity_id):
            element = book.elements[key]
            seen.words.append(element.get("text") or "")
            if element["type"] == "question" and not _in_example(book, key) and key not in seen.question_ids:
                seen.question_ids.append(key)
        figures = [one["target"] for one in book.relations if one["type"] == "uses_figure" and one["source"] == activity_id]
        seen.unsettled |= any((book.elements.get(key) or {}).get("unresolved") is not None for key in (activity_id, *figures))


def _family(book: BookIndex, activity_id: str) -> list[str]:
    found = [activity_id]
    for key in found:
        found += [one for one, element in book.elements.items() if element.get("parent_id") == key and one not in found]

    return found


def _ancestors(book: BookIndex, key: str) -> Iterable[dict[str, Any]]:
    parent = (book.elements.get(key) or {}).get("parent_id")
    while parent is not None and (element := book.elements.get(parent)) is not None:
        yield dict(element)
        parent = element.get("parent_id")


def _words_over(book: BookIndex, key: str) -> list[str]:
    return [element["text"] for element in _ancestors(book, key) if element.get("text")]


def _in_example(book: BookIndex, key: str) -> bool:
    return any(element["type"] == "example" for element in _ancestors(book, key))


async def _read_ladder(db: AsyncSession, student_id: uuid.UUID, seen: Situation) -> None:
    """What of the question's help the student opened. The rest never leaves the server."""
    beside = [hit.passage.element_id for hit in seen.hits if hit.passage.kind == "question"]
    if seen.place is not None:
        beside += [one.element_id for one in seen.index.on_page(seen.place.page) if one.kind == "question"]
    known = await read_solutions(db, {*seen.question_ids, *beside})
    seen.solutions = {key: known[key] for key in seen.question_ids if key in known}
    opened = await solutions_opened(db, student_id, list(known))
    seen.opened = {key for key in seen.solutions if key in opened}
    seen.near = {key: one for key, one in known.items() if key not in seen.solutions and key not in opened}

    if seen.question_ids:
        hints = await read_hints(db, student_id, seen.question_ids[0])
        seen.hints_prepared = hints.prepared
        seen.hints_opened = [hint.text for hint in hints.opened]


def sources_of(seen: Situation, carried: Iterable[str] = ()) -> list[Source]:
    """What the model may read, numbered, the student's place first and then what the search found.

    ``carried`` are the elements of the answer before, for «طيب وبعدين؟».
    """
    chosen: dict[tuple[str, str], Passage] = {}

    def take(passages: Iterable[Passage]) -> None:
        for passage in passages:
            if len(chosen) < MAX_SOURCES:
                chosen.setdefault((passage.element_id, passage.text[:40]), passage)

    place = seen.place
    if place is not None:
        page = seen.index.on_page(place.page)
        if place.selected_element:
            take(one for one in page if one.element_id == place.selected_element)
        own = {*seen.question_ids, place.activity_id}
        take(one for index in seen.indexes.values() for one in index.passages if one.element_id in own)
    good = [hit for hit in seen.hits if _speaks_of_it(hit)]
    take(hit.passage for hit in good[:3])
    take([hit.passage for hit in seen.about if hit.passage.kind != "question"][:3])
    if carried and not good:
        wanted = set(carried)
        take(one for index in seen.indexes.values() for one in index.passages if one.element_id in wanted)
    if place is not None:
        scored = {hit.passage: hit.score for hit in seen.hits}
        nearest = sorted((one for one in page if one.kind != "question"), key=lambda one: -scored.get(one, 0.0))
        take(nearest[:NEAR_THE_PLACE])
    take(hit.passage for hit in good)

    found = [Source(n, passage) for n, passage in enumerate(chosen.values(), 1)]
    for key in seen.question_ids:
        if key in seen.opened and (passage := question_passage(seen, key)) is not None:
            found.append(Source(len(found) + 1, passage, seen.solutions[key].content))

    return found


def question_passage(seen: Situation, key: str) -> Passage | None:
    book = seen.indexes[key.split("/")[0]]

    return next((one for one in book.passages if one.element_id == key), None)
