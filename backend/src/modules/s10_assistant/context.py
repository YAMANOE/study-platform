"""What the student is looking at, and what of the platform's own material goes with their question."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from ..s05_library.exceptions import ActivityNotFoundError, BookNotFoundError, PageNotPreparedError
from ..s05_library.explanation import start_of_activity
from ..s05_library.material import StoredSolution, books_of_subject, guides_of_subject, read_solutions
from ..s05_library.schemas import Solution
from ..s05_library.versions import widths_of
from ..s08_practice.evidence import solutions_opened
from ..s08_practice.exceptions import NoSheetError
from ..s08_practice.hints import read_hints
from ..s08_practice.service import read_sheet
from . import wording
from .arabic import terms
from .constants import MAX_FROM_GUIDES, MAX_SOURCES, RELEVANT, RELEVANT_WORDS, SAME_QUESTION
from .intent import pages_named
from .passages import Part, Passage
from .private import without_private
from .schemas import Citation, Picture, Place, Sees
from .search import BookIndex, Hit, index_of, index_of_guide, search_all

NEAR_THE_PLACE = 3
"""Passages of the open page that go along whatever was asked."""
EVERYTHING = Sees()


@dataclass(frozen=True)
class Source:
    """One thing the model may read and name, by its number."""

    n: int
    passage: Passage
    origin: Literal["book", "teacher_guide"] = "book"
    solution: Solution | None = None

    @property
    def kind(self) -> Literal["book", "teacher_guide", "platform"]:
        """Whose words they are. The platform's own solution is never called the book's or the guide's (D137)."""
        return self.solution.source if self.solution else self.origin

    @property
    def text(self) -> str:
        """All that a sentence citing it may rest on: what its cutting shows, and so not the heading over it."""
        words = [self.passage.text]
        if self.solution is not None:
            words += [f"{step.text} {step.reason or ''}" for step in self.solution.steps] + [self.solution.result or ""]

        return "\n".join(words)


@dataclass
class Situation:
    """Everything decided about a question before any model is asked."""

    text: str
    place: Place | None
    indexes: dict[str, BookIndex]
    """The student's own: the open book first, and the subject's other book after it."""
    guides: dict[str, BookIndex] = field(default_factory=dict)
    """The teacher's guides of the subject. Read beside the books, and never opened as one."""
    activity: dict[str, Any] | None = None
    question_ids: list[str] = field(default_factory=list)
    """The questions asked about: the open one with its branches, or the one whose words the student copied."""
    words: list[str] = field(default_factory=list)
    """Those questions as printed, with what stands over them."""
    hits: list[Hit] = field(default_factory=list)
    """What the student's own words find."""
    about: list[Hit] = field(default_factory=list)
    """What the open question's words find: for «مش فاهم», which finds nothing."""
    from_guides: list[Hit] = field(default_factory=list)
    """What the guides say of it, where it may be used."""
    solutions: dict[str, StoredSolution] = field(default_factory=dict)
    opened: set[str] = field(default_factory=set)
    near: dict[str, StoredSolution] = field(default_factory=dict)
    unseen: dict[str, StoredSolution] = field(default_factory=dict)
    """Closed solutions of the open question when the student hid it. They still must not be given away."""
    writing: list[str] = field(default_factory=list)
    """The lines the student typed on the sheet of the question."""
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

        return bool(self.from_guides) or any(_speaks_of_it(hit) for hit in self.hits[:3])


def _speaks_of_it(hit: Hit) -> bool:
    return hit.matched >= RELEVANT or hit.words >= RELEVANT_WORDS


async def look(
    db: AsyncSession,
    student_id: uuid.UUID,
    text: str,
    place: Place | None,
    grade: int,
    subject: str | None,
    *,
    first_book: str | None = None,
    sees: Sees = EVERYTHING,
) -> Situation:
    """Gather the place, the question and the pages that speak of it, all from books of the student's grade.

    ``first_book`` names a book without a page. What ``sees`` switches off is left out, and only the guard against giving
    a solution away still knows which question is open.

    Raises:
        BookNotFoundError, PageNotPreparedError, ActivityNotFoundError: The place is not in the library.
    """
    indexes: dict[str, BookIndex] = {}
    hidden = place.activity_id if place is not None and not (sees.page and sees.question) else None
    if place is not None and not sees.page:
        first_book, place = place.book_id, None
    if place is not None and not sees.question:
        place = place.model_copy(update={"activity_id": None, "selected_element": None, "selected_text": None, "view": "page"})
    if place is not None:
        index = await index_of(db, place.book_id)
        if index is None:
            raise BookNotFoundError(f"no book {place.book_id}")
        if place.page not in index.page_versions:
            raise PageNotPreparedError(f"no record for page {place.page} of {place.book_id}")
        if index.grade == grade:
            indexes[index.id], subject = index, index.title
        else:
            place = None
    if first_book is not None and (index := await index_of(db, first_book)) is not None and index.grade == grade:
        indexes[index.id], subject = index, index.title
    guides: dict[str, BookIndex] = {}
    if subject is not None:
        for book_id in await books_of_subject(db, subject, grade):
            if book_id not in indexes and (other := await index_of(db, book_id)) is not None:
                indexes[book_id] = other
        for guide_id in await guides_of_subject(db, subject, grade):
            if (guide := await index_of_guide(db, guide_id)) is not None:
                guides[guide_id] = guide

    seen = Situation(text=text, place=place, indexes=indexes, guides=guides)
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
    await _read_ladder(db, student_id, seen, hidden)
    seen.from_guides = _from_the_guides(seen)
    if sees.writing and place is not None and place.activity_id is not None:
        try:
            seen.writing = (await read_sheet(db, student_id, place.activity_id)).typed
        except NoSheetError:
            pass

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
        found += [one for one in book.children.get(key, ()) if one not in found]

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


async def _read_ladder(db: AsyncSession, student_id: uuid.UUID, seen: Situation, hidden: str | None) -> None:
    """What of the question's help the student opened. The rest never leaves the server."""
    beside = [hit.passage.element_id for hit in seen.hits if hit.passage.kind == "question"]
    if seen.place is not None:
        beside += [one.element_id for one in seen.index.on_page(seen.place.page) if one.kind == "question"]
    behind: set[str] = set()
    if hidden is not None and (book := seen.indexes.get(hidden.split("/")[0])) is not None:
        behind = {*_family(book, await start_of_activity(db, hidden)), hidden}
    known = await read_solutions(db, {*seen.question_ids, *beside, *behind})
    seen.solutions = {key: known[key] for key in seen.question_ids if key in known}
    opened = await solutions_opened(db, student_id, list(known))
    seen.opened = {key for key in seen.solutions if key in opened}
    closed = {key: one for key, one in known.items() if key not in seen.solutions and key not in opened}
    seen.unseen = {key: one for key, one in closed.items() if key in behind}
    seen.near = {key: one for key, one in closed.items() if key not in behind}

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
        own = [*([place.activity_id] if place.activity_id else []), *seen.question_ids]
        take(one for key in own for index in seen.indexes.values() for one in index.of_element(key))
    good = [hit for hit in seen.hits if _speaks_of_it(hit)]
    take(hit.passage for hit in good[:3])
    take([hit.passage for hit in seen.about if hit.passage.kind != "question"][:3])
    take(hit.passage for hit in seen.from_guides)
    if carried and not good:
        take(one for key in dict.fromkeys(carried) for index in seen.indexes.values() for one in index.of_element(key))
    if place is not None:
        scored = {hit.passage: hit.score for hit in seen.hits}
        nearest = sorted((one for one in page if one.kind != "question"), key=lambda one: -scored.get(one, 0.0))
        take(nearest[:NEAR_THE_PLACE])
    take(hit.passage for hit in good)

    found = [
        Source(n, passage, "teacher_guide" if passage.book_id in seen.guides else "book")
        for n, passage in enumerate(chosen.values(), 1)
    ]
    for key in seen.question_ids:
        if key in seen.opened and (passage := question_passage(seen, key)) is not None:
            found.append(Source(len(found) + 1, passage, solution=seen.solutions[key].content))

    return found


def _from_the_guides(seen: Situation) -> list[Hit]:
    """What the teacher's guides say of it. None while a solution is closed: a guide holds the answers (D95, D97)."""
    if seen.has_unsolved_question and (seen.closed or not seen.solutions) or seen.unseen:
        return []
    asked = "\n".join([without_private(seen.text, mark=False), *seen.words])
    hits = search_all(seen.guides.values(), asked, limit=MAX_FROM_GUIDES)

    return [hit for hit in hits if _speaks_of_it(hit)]


def citation_of(seen: Situation, n: int, source: Source, part: Part) -> Citation:
    """What the student is shown of a place: the part cut out of the page's own picture, or a guide's page by name."""
    passage = source.passage
    index = (seen.guides if source.origin == "teacher_guide" else seen.indexes)[passage.book_id]
    size = index.size_of[passage.page]
    label = wording.TEACHER_GUIDE if source.kind == "teacher_guide" else None
    if source.solution is not None:
        label = source.solution.source_reference if source.kind == "teacher_guide" else wording.PLATFORM_SOLUTION

    return Citation(
        n=n,
        source=source.kind,
        book_id=index.id,
        book_title=index.title,
        book_kind=index.kind,
        page=passage.page,
        printed_page_number=passage.printed_page_number,
        element_id=part.element_id,
        kind="solution" if source.solution is not None else part.kind,
        label=label,
        picture=Picture(region=part.box, width=size[0], height=size[1], image_widths=widths_of(size[0]))
        if size is not None and part.box is not None
        else None,
    )


def question_passage(seen: Situation, key: str) -> Passage | None:
    book = seen.indexes[key.split("/")[0]]

    return next(iter(book.of_element(key)), None)
