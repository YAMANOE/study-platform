"""Checks of a page record that need no mathematics: dates, terms in two languages, and boxes a finger must hit.

They were done by hand for the history book. None of them judges whether a date or a term is TRUE, only whether the page
agrees with itself and whether the record kept what is printed.
"""

import re
from typing import Any

from pydantic import BaseModel

from .checks import maths_of
from .extraction import Box, RawPage
from .page_record import PageRecord

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_HIJRI = r"(\d{1,4})\s*(?:هـ?)?\s*(?:[-–—]\s*(\d{1,4})\s*)?ه(?:ـ|\b)"
_GREGORIAN = r"(\d{3,4})\s*م?\s*(?:[-–—]\s*(\d{3,4})\s*)?م(?![\u0621-\u064a])"
_PAIR = re.compile(rf"(?<!\d){_HIJRI}\s*[/،,\-–(]?\s*{_GREGORIAN}")
_PAIR_TURNED = re.compile(rf"(?<!\d){_GREGORIAN}\s*[/،,\-–(]?\s*{_HIJRI}")
_ARABIC_WORD = re.compile(r"[\u0621-\u064a]{2,}")
_LATIN_WORD = re.compile(r"(?<![A-Za-z])(?:[A-Za-z][a-z'’\-]{2,}|[A-Z]{3,})(?![A-Za-z])")
"""Words as people write them: some Arabic fonts have a text layer of mixed Latin letters («SC’G»)."""


def _new_year(hijri: int) -> int:
    """Julian day of 1 Muharram in the tabular calendar; sighting may move it by a day or two."""
    return (11 * hijri + 3) // 30 + 354 * (hijri - 1) + 1948440


def _gregorian_year(day: int) -> int:
    """Year in the calendar that is used today; before 1582 the Julian year differs only in the first days of January."""
    a = day + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    m = (5 * (c - 1461 * d // 4) + 2) // 153
    return 100 * b + d - 4800 + m // 10


def gregorian_years(hijri: int) -> tuple[int, int]:
    """First and last Gregorian year that a Hijri year touches."""
    return _gregorian_year(_new_year(hijri)), _gregorian_year(_new_year(hijri + 1) - 1)


class DatePair(BaseModel):
    element_id: str
    printed: str
    hijri: int
    gregorian: int
    possible: tuple[int, int]
    """The Gregorian years that the Hijri year touches."""

    @property
    def agrees(self) -> bool:
        return self.possible[0] <= self.gregorian <= self.possible[1]


def _texts(element: Any) -> list[str]:
    parts = [element.text, getattr(element, "reason", None), getattr(element, "title", None), getattr(element, "legend", None)]
    parts += [cell.text for cell in getattr(element, "cells", [])]
    return [p for p in parts if p]


def check_dates(record: PageRecord) -> list[DatePair]:
    """Every «15هـ / 636م», and both ends of «132 – 656 هـ / 750 – 1258 م»."""
    pairs = []
    for element in record.elements:
        for text in _texts(element):
            plain = text.translate(_DIGITS).replace("$", "")
            # On a time line one pair follows another, so the usual order is taken out before the turned one is looked for.
            for rest, pattern, turned in ((plain, _PAIR, False), (_PAIR.sub(" ; ", plain), _PAIR_TURNED, True)):
                for match in pattern.finditer(rest):
                    first, second = match.groups()[:2], match.groups()[2:]
                    hijri, gregorian = (second, first) if turned else (first, second)
                    for h, g in zip(hijri, gregorian, strict=True):
                        if h and g:
                            pairs.append(
                                DatePair(
                                    element_id=element.id,
                                    printed=match[0].strip(),
                                    hijri=int(h),
                                    gregorian=int(g),
                                    possible=gregorian_years(int(h)),
                                )
                            )
    return pairs


class TermProblem(BaseModel):
    element_id: str | None
    problem: str


def check_terms(record: PageRecord, raw: RawPage) -> list[TermProblem]:
    """A term printed in two languages must be recorded with both.

    Latin words of the page that no element holds, and, under a heading «المصطلحات», a line that has one language while
    others there have two.
    """
    problems = []
    written = " ".join(t for e in record.elements for t in [*_texts(e), *maths_of(e), getattr(e, "name", None) or ""])
    kept = {w.casefold() for w in _LATIN_WORD.findall(re.sub(r"\\[a-zA-Z]+", " ", written))}
    glued = re.sub(r"[^a-z]", "", re.sub(r"\\(?=[a-z])", "", written.casefold()))
    owners = {w: e.id for e in record.elements for w in e.anchor_words}
    for word in raw.words:
        if word.arabic:
            continue
        for latin in _LATIN_WORD.findall(word.text):
            if latin.casefold() not in kept and re.sub(r"[^a-z]", "", latin.casefold()) not in glued:
                problems.append(TermProblem(element_id=owners.get(word.index), problem=f"printed but not recorded: {latin}"))
    by_id = {e.id: e for e in record.elements}
    for element in record.elements:
        if element.type != "heading" or not re.search(r"المصطلحات|مصطلحات", element.text):
            continue
        terms = [by_id[i] for i in element.governs if i in by_id and by_id[i].text]
        both = [bool(_ARABIC_WORD.search(t.text)) and bool(_LATIN_WORD.search(t.text)) for t in terms]
        if any(both):
            problems += [
                TermProblem(element_id=t.id, problem="a term in one language, beside terms in two")
                for t, full in zip(terms, both, strict=True)
                if not full
            ]
    return problems


class PartOverlap(BaseModel):
    first: str
    second: str
    of_smaller: float
    """Share of the smaller box that the other one covers."""
    alike: float
    """Common area over united area. Near 1, a finger cannot choose between the two."""


def _area(box: Box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def part_overlaps(record: PageRecord, least: float = 0.1) -> list[PartOverlap]:
    """Pairs of tappable parts of one figure whose boxes share at least ``least`` of the smaller box, the worst first."""
    figures: dict[str, list[Any]] = {}
    for element in record.elements:
        if element.type == "figure_part" and element.parent_id:
            figures.setdefault(element.parent_id, []).append(element)
    found = []
    for parts in figures.values():
        for n, one in enumerate(parts):
            for two in parts[n + 1 :]:
                a, b = one.bbox, two.bbox
                common = _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))
                share = common / min(_area(a), _area(b))
                if share >= least:
                    alike = common / (_area(a) + _area(b) - common)
                    found.append(PartOverlap(first=one.id, second=two.id, of_smaller=round(share, 3), alike=round(alike, 3)))
    return sorted(found, key=lambda o: -o.alike)
