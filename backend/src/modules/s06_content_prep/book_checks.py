"""Checks of a whole book: do its page records fit together? Nothing here changes a record.

A finding is a place to look at. What a printed page itself leaves out, such as a number on the cover, is found too.
"""

import re
from collections import Counter
from collections.abc import Iterator, Sequence
from typing import Any

from pydantic import BaseModel

from .page_record import PageRecord, RelationType

_LETTERS = {"latin": "abcdefghijklmnopqrstuvwxyz", "arabic": "أبجدهوزحطيكلمنسعفصقرشتثخذضظغ"}


class Finding(BaseModel):
    check: str
    page: int | None
    detail: str


def _ranges(pages: Sequence[int]) -> str:
    """``3, 5-9`` for a list of page numbers."""
    parts: list[list[int]] = []
    for page in sorted(set(pages)):
        if parts and page == parts[-1][1] + 1:
            parts[-1][1] = page
        else:
            parts.append([page, page])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in parts)


def check_pages(records: Sequence[PageRecord], page_count: int | None) -> Iterator[Finding]:
    """Every sheet once, all from one file."""
    numbers = Counter(r.page.pdf_page_index for r in records)
    for page, times in sorted(numbers.items()):
        if times > 1:
            yield Finding(check="page twice", page=page, detail=f"{times} records")
    last = page_count or max(numbers, default=0)
    if missing := [n for n in range(1, last + 1) if n not in numbers]:
        yield Finding(check="page missing", page=None, detail=f"no record of {len(missing)} sheets: {_ranges(missing)}")
    if beyond := [n for n in numbers if n > last]:
        yield Finding(check="page beyond the book", page=None, detail=_ranges(beyond))
    versions = Counter(r.page.file_version for r in records)
    if len(versions) > 1:
        for version, _ in versions.most_common()[1:]:
            odd = [r.page.pdf_page_index for r in records if r.page.file_version == version]
            yield Finding(
                check="another PDF file", page=None, detail=f"sheets {_ranges(odd)} were read from file {version[:12]}"
            )


def check_printed_numbers(records: Sequence[PageRecord]) -> Iterator[Finding]:
    """The printed number is the sheet number plus one fixed difference."""
    digits = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    printed = {r.page.pdf_page_index: (r.page.printed_page_number or "").translate(digits) for r in records}
    shifts = Counter(int(n) - page for page, n in printed.items() if n.isdecimal())
    if not shifts:
        yield Finding(check="printed number", page=None, detail="no page has one")
        return
    shift = shifts.most_common(1)[0][0]
    for page, number in sorted(printed.items()):
        if number and (not number.isdecimal() or int(number) != page + shift):
            yield Finding(check="printed number", page=page, detail=f"printed {number}, expected {page + shift}")
    if without := [p for p, n in printed.items() if not n]:
        yield Finding(check="printed number", page=None, detail=f"none on sheets {_ranges(without)}")


def check_sections(records: Sequence[PageRecord]) -> Iterator[Finding]:
    """The same unit or lesson has one name and one range, and stands on every page of the range."""
    declared: dict[tuple[str, str | None, str | None], list[tuple[int, Any]]] = {}
    on_page: dict[int, set[tuple[str, str | None]]] = {}
    for record in records:
        page = record.page.pdf_page_index
        kinds = on_page.setdefault(page, set())
        for section in record.sections:
            kinds.add((section.kind, section.number))
            declared.setdefault((section.kind, section.parent, section.number), []).append((page, section))
            if section.kind == "lesson" and ("unit", section.parent) not in kinds:
                yield Finding(
                    check="lesson without its unit", page=page, detail=f"lesson {section.number} of unit {section.parent}"
                )
    lessons: dict[int, list[str]] = {}
    for (kind, parent, number), places in declared.items():
        title = f"{kind} {number}" + (f" of unit {parent}" if parent else "")
        for field, what in (("name", "names"), ("starts_on_page", "first pages"), ("ends_on_page", "last pages")):
            by_value: dict[Any, list[int]] = {}
            for page, section in places:
                by_value.setdefault(getattr(section, field), []).append(page)
            stated = {v: p for v, p in by_value.items() if v is not None}
            if len(stated) > 1 or (field == "name" and len(by_value) > 1):
                values = "; ".join(f"{v} on {_ranges(p)}" for v, p in by_value.items())
                yield Finding(check=f"section with several {what}", page=None, detail=f"{title}: {values}")
            elif stated and None in by_value and field == "starts_on_page":
                yield Finding(
                    check="section range not on every page",
                    page=None,
                    detail=f"{title}: not given on {_ranges(by_value[None])}",
                )
        starts = [s.starts_on_page for _, s in places if s.starts_on_page is not None]
        ends = [s.ends_on_page for _, s in places if s.ends_on_page is not None]
        there = {page for page, _ in places}
        if starts and ends:
            inside = [p for p in range(min(starts), max(ends) + 1) if p in on_page]
            if absent := [p for p in inside if p not in there]:
                yield Finding(check="section missing on a page of its range", page=None, detail=f"{title}: {_ranges(absent)}")
            if outside := [p for p in there if not min(starts) <= p <= max(ends)]:
                yield Finding(check="section outside its range", page=None, detail=f"{title}: {_ranges(outside)}")
        else:
            holes = [p for p in range(min(there), max(there) + 1) if p in on_page and p not in there]
            if holes:
                yield Finding(check="section missing between its pages", page=None, detail=f"{title}: {_ranges(holes)}")
        if kind == "lesson":
            for page in there:
                lessons.setdefault(page, []).append(title)
    for page, titles in sorted(lessons.items()):
        if len(titles) > 1:
            yield Finding(check="two lessons on one page", page=page, detail=" and ".join(titles))


def _key(element_id: str) -> str:
    return element_id.rpartition("/")[2]


def _looks_continued(element: Any, children: list[Any]) -> bool:
    """An example whose steps, or whose parts, do not begin with the first one."""
    if element.type != "example":
        return False
    steps = [c.step_number for c in children if c.type == "solution_step"]
    parts = [p[1] for c in children if c.type == "question" and c.number and (p := _place(c.number))]
    return bool(steps and min(steps) > 1) or bool(parts and min(parts) > 1)


def check_continuations(records: Sequence[PageRecord]) -> Iterator[Finding]:
    """What a page says goes on is there on the next page, and what begins in the middle was announced on the page before."""
    pages = {r.page.pdf_page_index: r for r in records}
    for page, record in sorted(pages.items()):
        following = pages.get(page + 1)
        for relation in record.relations:
            if relation.type is not RelationType.CONTINUES_ON_NEXT_PAGE:
                continue
            source = next((e for e in record.elements if e.id == relation.source), None)
            if following is None:
                yield Finding(check="continues on a page without a record", page=page, detail=_key(relation.source))
                continue
            target = next((e for e in following.elements if e.id == relation.target), None)
            if target is None:
                yield Finding(
                    check="continuation not found",
                    page=page,
                    detail=f"{_key(relation.source)}: page {page + 1} has no such element",
                )
            elif source is not None and source.type != target.type:
                yield Finding(
                    check="continuation of another type",
                    page=page,
                    detail=f"{_key(relation.source)}: {source.type}, then {target.type}",
                )
        announced = {
            r.target
            for r in (pages[page - 1].relations if page - 1 in pages else [])
            if r.type is RelationType.CONTINUES_ON_NEXT_PAGE
        }
        roots = {t.rpartition("/")[2].split(".")[0] for t in announced}
        for element in record.elements:
            children = [e for e in record.elements if e.parent_id == element.id]
            if element.parent_id is None and _looks_continued(element, children) and _key(element.id) not in roots:
                yield Finding(
                    check="begins in the middle, not announced",
                    page=page,
                    detail=f"{_key(element.id)}: no first step or part here, and page {page - 1} does not announce it",
                )


def _place(number: str) -> tuple[str, int] | None:
    """Kind of numbering and position in it: 7 is (digits, 7), b is (latin, 2)."""
    number = number.strip(" ().-ـ").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    if number.isdecimal():
        return "digits", int(number)
    for kind, letters in _LETTERS.items():
        if len(number) == 1 and number.lower() in letters:
            return kind, letters.index(number.lower()) + 1
    return None


def check_numbering(records: Sequence[PageRecord]) -> Iterator[Finding]:
    """Questions are counted without a gap or a repeat, inside each block and from page to page.

    A block (a practice, or an example with parts) begins at 1, or goes on from the question before it in the same lesson, as
    exercises under new headings do. A question that is printed on two pages has the same key on both.
    """
    last_of: dict[str, tuple[str, int, str]] = {}
    """Kind, number and key of the last question of each block that goes on, by the key of the block."""
    lesson: Any = None
    in_lesson: dict[str, int] = {}
    before = 0
    for record in sorted(records, key=lambda r: r.page.pdf_page_index):
        page = record.page.pdf_page_index
        here = [(s.kind, s.parent, s.number) for s in record.sections]
        if here != lesson or page != before + 1:
            in_lesson = {}
        if page != before + 1:
            last_of = {}
        lesson, before = here, page
        kinds = {e.id: e.type for e in record.elements}
        parents = {e.id: e.parent_id for e in record.elements}
        for element in sorted(record.elements, key=lambda e: e.reading_order):
            # «2. المفردات» is a group that carries a number of its own beside the questions 1 and 3.
            group = re.match(r"\s*(\d{1,2})[.)]\s", element.text) if element.type == "practice" and element.parent_id else None
            printed = element.number if element.type == "question" else group[1] if group else None
            if not printed:
                continue
            owner = element.parent_id
            # Groups under one block («أجد كلًّا ممّا يأتي») share its numbering.
            while owner and kinds[owner] == "practice" and parents[owner] and kinds.get(parents[owner] or "") == "practice":
                owner = parents[owner]
            place, key = _place(printed), _key(element.id)
            if place is None:
                yield Finding(check="question number not read", page=page, detail=f"{key}: {printed}")
                continue
            kind, number = place
            block = _key(owner) if owner else ""
            # Exercises of a lesson are counted together; the parts of an example, or of a question, on their own.
            alone = bool(owner) and kinds[owner or ""] != "practice"
            allowed = {1} if block not in last_of else set()
            if block in last_of and last_of[block][0] == kind:
                allowed.add(last_of[block][1] + 1)
                if last_of[block][2] == key:
                    allowed.add(last_of[block][1])
            if not alone and kind in in_lesson:
                allowed.add(in_lesson[kind] + 1)
            if block in last_of and last_of[block][0] != kind:
                allowed.add(1)
            if number not in allowed:
                wanted = " or ".join(str(n) for n in sorted(allowed))
                name = block or "questions outside a block"
                yield Finding(check="question numbering", page=page, detail=f"{name}: {printed} at {key}, expected {wanted}")
            last_of[block] = (kind, number, key)
            if not alone:
                in_lesson[kind] = number
        going_on = {_key(r.source).split(".")[0] for r in record.relations if r.type is RelationType.CONTINUES_ON_NEXT_PAGE}
        last_of = {b: p for b, p in last_of.items() if b and b.split(".")[0] in going_on}


def check_ids(records: Sequence[PageRecord]) -> Iterator[Finding]:
    ids = Counter(e.id for r in records for e in r.elements)
    for element, times in ids.items():
        if times > 1:
            yield Finding(check="id twice", page=None, detail=f"{element}: {times} times")
    known = set(ids)
    pages = {f"{r.page.source_name}/p{r.page.pdf_page_index:03d}" for r in records}
    for record in records:
        for relation in record.relations:
            if relation.type is RelationType.CONTINUES_ON_NEXT_PAGE or relation.target in known:
                continue
            if re.sub(r"/[^/]*$", "", relation.target) in pages:
                yield Finding(
                    check="relation to nothing",
                    page=record.page.pdf_page_index,
                    detail=f"{relation.type} from {_key(relation.source)} to {relation.target}",
                )


def check_book(records: Sequence[PageRecord], page_count: int | None = None) -> list[Finding]:
    """Every finding, in the order of the checks."""
    ordered = sorted(records, key=lambda r: r.page.pdf_page_index)
    return [
        *check_pages(ordered, page_count),
        *check_printed_numbers(ordered),
        *check_sections(ordered),
        *check_continuations(ordered),
        *check_numbering(ordered),
        *check_ids(ordered),
    ]
