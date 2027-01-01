"""Finding the place in the books: BM25 over the passages, kept in memory for each book.

A book is a few hundred passages, so an index of its own is small, exact and needs no service. An index is thrown away
when the library's stamp for the book changes.
"""

import asyncio
import math
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable, Collection, Iterable, Sequence
from dataclasses import dataclass

from anyio import to_thread
from sqlalchemy.ext.asyncio import AsyncSession

from ..s05_library.material import MaterialBook, Stamp, guide_stamp, material_stamp, read_guide, read_material
from .arabic import terms
from .passages import Passage, passages_of

K1 = 1.2
B = 0.6
KIND_WEIGHT = {"law": 1.25, "question": 0.8, "figure": 0.9}
"""A rule in its box answers «what is» and «how». A question repeats the words of what it asks about, and the student
looks for what answers it."""
SAME_LESSON = 1.15
"""For the lesson the student is in: with two equal matches theirs comes first."""


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float
    matched: float
    """The part of the question's weight found in the passage, from 0 to 1."""
    words: int = 0
    """How many different words of the question it holds."""


class BookIndex:
    def __init__(self, book: MaterialBook) -> None:
        self.id, self.title, self.kind, self.grade = book.id, book.title, book.kind, book.grade
        self.passages = passages_of(book)
        self.by_printed = {page.printed_page_number: page.page for page in reversed(book.pages) if page.printed_page_number}
        self.lesson_of = {page.page: page.lesson_name for page in book.pages}
        self.page_versions = {page.page: page.version for page in book.pages}
        self.elements = {element["id"]: element for page in book.pages for element in page.elements}
        self.relations = [relation for page in book.pages for relation in page.relations]
        self.size_of = {page.page: page.size for page in book.pages}
        self.children: dict[str, list[str]] = defaultdict(list)
        for key, element in self.elements.items():
            if element.get("parent_id") is not None:
                self.children[element["parent_id"]].append(key)
        self._on_page: dict[int, list[Passage]] = defaultdict(list)
        self._of_element: dict[str, list[Passage]] = defaultdict(list)
        for passage in self.passages:
            self._on_page[passage.page].append(passage)
            self._of_element[passage.element_id].append(passage)
        self._postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self._lengths: list[int] = []
        for number, passage in enumerate(self.passages):
            counted = Counter(terms(passage.text) + terms(f"{passage.heading or ''} {passage.lesson_name or ''}"))
            self._lengths.append(sum(counted.values()))
            for term, times in counted.items():
                self._postings[term].append((number, times))
        self._average = sum(self._lengths) / max(len(self._lengths), 1) or 1.0

    def _weight(self, term: str) -> float:
        having = len(self._postings.get(term, ()))

        return math.log(1 + (len(self.passages) - having + 0.5) / (having + 0.5))

    def search(self, question: str, *, lesson: str | None = None, limit: int = 8) -> list[Hit]:
        asked = set(terms(question, typed=True))
        if not asked:
            return []

        scores: dict[int, float] = defaultdict(float)
        matched: dict[int, float] = defaultdict(float)
        words: dict[int, int] = defaultdict(int)
        # Pieces of a formula count together about as much as one word.
        shares = {term: 0.25 if term.startswith("~") else 1.0 for term in asked}
        whole = sum(self._weight(term) * shares[term] for term in asked)
        for term in asked:
            weight = self._weight(term) * shares[term]
            for number, times in self._postings.get(term, ()):
                length = self._lengths[number] / self._average
                scores[number] += weight * times * (K1 + 1) / (times + K1 * (1 - B + B * length))
                matched[number] += weight
                words[number] += term[0] not in "~="
        for number in scores:
            passage = self.passages[number]
            scores[number] *= KIND_WEIGHT.get(passage.kind, 1.0)
            if lesson is not None and passage.lesson_name == lesson:
                scores[number] *= SAME_LESSON
        best = sorted(scores, key=lambda number: (-scores[number], number))[:limit]

        return [Hit(self.passages[number], scores[number], matched[number] / whole, words[number]) for number in best]

    def on_page(self, page: int) -> list[Passage]:
        return self._on_page.get(page, [])

    def of_element(self, element_id: str) -> list[Passage]:
        return self._of_element.get(element_id, [])


_kept: dict[str, tuple[Stamp, BookIndex]] = {}
_building: dict[str, asyncio.Lock] = {}


async def index_of(db: AsyncSession, book_id: str) -> BookIndex | None:
    """The book's index, built again when the book changed. ``None`` when there is no such book or no page of it."""
    return await _index(db, book_id, material_stamp, read_material)


async def index_of_guide(db: AsyncSession, guide_id: str) -> BookIndex | None:
    """The same, for a teacher's guide."""
    return await _index(db, guide_id, guide_stamp, read_guide)


async def _index(
    db: AsyncSession,
    book_id: str,
    stamp_of: Callable[[AsyncSession, str], Awaitable[Stamp]],
    read: Callable[[AsyncSession, str], Awaitable[MaterialBook | None]],
) -> BookIndex | None:
    stamp = await stamp_of(db, book_id)
    if not stamp[0]:
        return None
    kept = _kept.get(book_id)
    if kept is not None and kept[0] == stamp:
        return kept[1]

    async with _building.setdefault(book_id, asyncio.Lock()):
        kept = _kept.get(book_id)
        if kept is not None and kept[0] == stamp:
            return kept[1]
        book = await read(db, book_id)
        if book is None:
            return None
        built = await to_thread.run_sync(BookIndex, book)
        _kept[book_id] = (stamp, built)

        return built


def search_all(indexes: Iterable[BookIndex], question: str, *, lesson: str | None = None, limit: int = 8) -> list[Hit]:
    found = [hit for index in indexes for hit in index.search(question, lesson=lesson, limit=limit)]

    return sorted(found, key=lambda hit: -hit.score)[:limit]


def pages_of(hits: Sequence[Hit], limit: int = 5) -> list[tuple[str, int]]:
    """The pages of the hits, the best first, each once."""
    seen: dict[tuple[str, int], None] = {}
    for hit in hits:
        seen.setdefault((hit.passage.book_id, hit.passage.page), None)

    return list(seen)[:limit]


def forget(book_ids: Collection[str] = ()) -> None:
    """Drop kept indexes; all of them when none is named. For tests."""
    for book_id in list(book_ids or _kept):
        _kept.pop(book_id, None)
