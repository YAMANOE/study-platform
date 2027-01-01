"""A book cut into the pieces the assistant reads and cites, each with the page and the element it came from."""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from ..s05_library.material import MaterialBook, MaterialPage
from . import scripture

MAX_PASSAGE = 1_400
"""Characters. A longer element is cut at a sentence or a line."""


CitedKind = Literal["rule", "definition", "example", "example_step", "question", "solution", "figure", "table", "text"]
"""What a student is told a citation is."""

Box = tuple[float, float, float, float]
"""Left, top, right and bottom, in fractions of the page."""


@dataclass(frozen=True)
class Part:
    """The smallest thing of a page that can be pointed at: a step of an example and not the example."""

    element_id: str
    kind: CitedKind
    box: Box | None
    text: str


@dataclass(frozen=True)
class Passage:
    book_id: str
    page: int
    printed_page_number: str | None
    page_version: int
    element_id: str
    kind: str
    """``text``, ``law``, ``example``, ``question``, ``figure`` or ``table``."""
    heading: str | None
    lesson_name: str | None
    text: str
    """Safe to send: a verse's or a hadith's words are taken out and their place is marked."""
    has_scripture: bool
    unsettled: bool
    """The reader could not settle something in it."""
    parts: tuple[Part, ...]
    """The element first, whole, and then its own words and what it is made of."""


KINDS = {
    "paragraph": "text",
    "equation": "text",
    "definition_law": "law",
    "example": "example",
    "question": "question",
    "practice": "question",
    "figure": "figure",
    "table": "table",
}


CITED_AS: dict[str, CitedKind] = {
    "example": "example",
    "question": "question",
    "practice": "question",
    "figure": "figure",
    "table": "table",
}


def passages_of(book: MaterialBook) -> list[Passage]:
    """Everything from the first unit on. What stands before it speaks of the book and not of the subject."""
    begins = next((at for at, page in enumerate(book.pages) if page.in_a_part), 0)

    return [passage for page in book.pages[begins:] for passage in _of_page(book.id, page)]


def _of_page(book_id: str, page: MaterialPage) -> Iterator[Passage]:
    children: dict[str | None, list[Mapping[str, Any]]] = {}
    for element in page.elements:
        children.setdefault(element.get("parent_id"), []).append(element)
    loaded = {element["id"] for element in page.elements}
    heading: str | None = None
    if any(element["type"] == "heading" and "المحتويات" in (element.get("text") or "") for element in page.elements):
        return  # A list of titles answers nothing.

    for element in page.elements:
        kind = element["type"]
        if kind == "heading":
            heading = element.get("text") or heading
            continue
        # A part is read with what it belongs to, unless that is on the page before.
        if element.get("parent_id") in loaded and kind != "question":
            continue
        if kind not in KINDS and kind != "solution_step":
            continue
        text = _whole(element, children)
        if not text:
            continue
        safe, held = scripture.withhold(text)
        parts = tuple(_parts(element, children))
        for piece in _cut(safe):
            yield Passage(
                book_id=book_id,
                page=page.page,
                printed_page_number=page.printed_page_number,
                page_version=page.version,
                element_id=element["id"],
                kind=KINDS.get(kind, "example"),
                heading=heading,
                lesson_name=page.lesson_name,
                text=piece,
                has_scripture=held,
                unsettled=element.get("unresolved") is not None,
                parts=parts,
            )


def _whole(element: Mapping[str, Any], children: Mapping[str | None, list[Mapping[str, Any]]]) -> str:
    return "\n".join(_lines(element, children)).strip()


def _parts(element: Mapping[str, Any], children: Mapping[str | None, list[Mapping[str, Any]]]) -> Iterator[Part]:
    kind = _cited_as(element)
    box: Box | None = tuple(element["bbox"]) if element.get("bbox") else None
    yield Part(element["id"], kind, box, _whole(element, children))
    below = [child["bbox"][1] for child in children.get(element["id"], ()) if child.get("bbox")]
    if box is not None and below and element.get("text") and min(below) > box[1]:
        # Its own words alone, down to where the first of its parts begins.
        yield Part(element["id"], kind, (*box[:3], min(below)), element["text"])
    for child in children.get(element["id"], ()):
        if (child["type"] != "question" or element["type"] == "example") and _whole(child, children):
            yield from _parts(child, children)


def _cited_as(element: Mapping[str, Any]) -> CitedKind:
    kind = element["type"]
    if kind == "definition_law":
        named = f"{element.get('printed_label') or ''} {element.get('name') or ''}"
        return "definition" if re.search("تعريف|مفهوم", named) and not re.search("قاعد|قانون|نظري", named) else "rule"
    if kind == "solution_step":
        return "example_step"

    return CITED_AS.get(kind, "text")


def _lines(element: Mapping[str, Any], children: Mapping[str | None, list[Mapping[str, Any]]]) -> Iterator[str]:
    """The element's words and its parts'. A question's branches are passages of their own."""
    label = element.get("printed_label") or element.get("number")
    text = element.get("text") or ""
    if text and label and not text.startswith(str(label)):
        text = f"{label}: {text}"
    if element["type"] == "figure":
        text = " ".join(part for part in (element.get("title"), text, *(element.get("visible_relations") or [])) if part)
    if element["type"] == "table":
        text = _table(element)
    if text:
        yield text
    if element.get("reason"):
        yield f"({element['reason']})"
    for child in children.get(element["id"], ()):
        if child["type"] == "question" and element["type"] != "example":
            continue
        yield from _lines(child, children)
    if element.get("result"):
        yield f"الناتج: {element['result']}"


def _table(element: Mapping[str, Any]) -> str:
    rows: dict[int, list[str]] = {}
    for cell in sorted(element.get("cells") or [], key=lambda cell: (cell["row"], cell["column"])):
        rows.setdefault(cell["row"], []).append(cell.get("text") or "")

    return "\n".join(" | ".join(row) for row in rows.values())


def _cut(text: str) -> Iterator[str]:
    while len(text) > MAX_PASSAGE:
        at = max(text.rfind(mark, 0, MAX_PASSAGE) for mark in ("\n", ". ", "؛ ", "، "))
        at = at if at > MAX_PASSAGE // 2 else MAX_PASSAGE
        yield text[:at].strip()
        text = text[at:].strip()
    yield text
