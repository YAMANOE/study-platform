"""Where a page of a book may open, so that nothing of ours lies on its print (D253, D255, D257).

The web cuts the picture of a page at rows without ink and puts the buttons of each example part and question there.
Which rows those are is in the pixels, so it is worked out here, once for a picture and its record. Every number that
comes out is a fraction of the page, like the boxes of the record.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, NamedTuple

import numpy as np
from numpy.typing import NDArray

from .page_record import is_derivation

Element = dict[str, Any]
Mask = NDArray[np.bool_]
Pixels = NDArray[np.uint8]

VERSION = 1
"""Part of what a stored layout is known by. Raise it whenever the same page would come out otherwise."""

PRINTED = 232
"""A pixel darker than this in some channel is print."""
TINTED = 249
"""And than this, a pale box. The page opens through one only where nothing else is near."""
WORDS = 140
"""And than this, a printed word, whatever picture is behind it."""
STEADY = 12
"""Two pixels one above the other with less between them are one colour."""
FRAME_WIDTH = 5
"""In pixels. The side of a frame is no wider, and may cross an opening."""
LEAST_OPENING = 4
"""Rows. Between two lines of print there is at least this much, or they count as one."""

FAR = 0.08
"""An opening further than this from its question seems to belong to another one."""
TALL = 0.12
"""Questions one under the other that share an opening are together no taller than this."""
LEAST_COLUMN = 0.28
GUTTER = 4
"""Pixels between two columns, at least."""
CROSSED = 4
"""Changes down the space between two columns: the top and the bottom line of a frame."""

ARABIC = re.compile("[\u0621-\u064a]")
CONTENTS_HEAD = re.compile("^الصفحة[\u064b-\u0652]?$")
"""Over the page numbers in some books, with «الموضوع» over the titles: a line to read, and none to press."""
CONTENTS_UNIT = re.compile("^الو\u064e?حدة[\u064b-\u0652]?\\s")
CONTENTS_LESSON = re.compile("^الدرس[\u064b-\u0652]?\\s")


class Run(NamedTuple):
    """Blank rows, the first and the last."""

    top: int
    bottom: int


class Box(NamedTuple):
    left: float
    top: float
    right: float
    bottom: float


class Region(NamedTuple):
    """A part of the page in whole pixels. The last row and the last column are outside it."""

    left: int
    top: int
    right: int
    bottom: int


@dataclass
class Row:
    """Things to work on with no blank line between them. They share an opening above and one below."""

    units: list[Element]
    top: float
    bottom: float
    left: int
    right: int
    above: Run = Run(0, 0)
    below: Run = Run(0, 0)


@dataclass
class Split:
    """Where no blank row goes across, and each column opens on its own."""

    top: int
    bottom: int
    columns: "list[tuple[Region, list[Row | Split]]]"


@dataclass
class Page:
    elements: list[Element]
    width: int
    height: int
    darkest: Pixels
    printed: Mask = field(init=False)
    tinted: Mask = field(init=False)
    children: dict[str | None, list[Element]] = field(default_factory=lambda: defaultdict(list))

    def __post_init__(self) -> None:
        self.printed = self.darkest < PRINTED
        self.tinted = self.darkest < TINTED
        for element in self.elements:
            self.children[element["parent_id"]].append(element)

    def box(self, element: Element) -> Box:
        left, top, right, bottom = element["bbox"]

        return Box(left * self.width, top * self.height, right * self.width, bottom * self.height)

    def is_unit(self, element: Element) -> bool:
        """Whether it has the two buttons: every question and every example, but not one that others stand inside."""
        return (
            element["type"] in ("question", "example")
            and not is_derivation(element)
            and not any(child["type"] == "question" for child in self.children[element["id"]])
        )

    def is_print(self, element: Element) -> bool:
        """Whether its box holds print and nothing but itself: not what others stand inside, nor a part of a figure."""
        return element["type"] == "figure" or (element["type"] != "figure_part" and not self.children[element["id"]])

    def holds_units(self, element: Element) -> bool:
        return any(self.is_unit(child) or self.holds_units(child) for child in self.children[element["id"]])


def lay_out(pixels: Pixels, record: dict[str, Any]) -> dict[str, Any]:
    """The openings of a page beside its questions, and the pieces it is read in on a phone.

    ``pixels`` is the page's picture, height by width by three channels. The answer is a ``PageLayout`` of the library,
    with ``contents`` beside it: the printed lines of a contents page, empty on any other.
    """
    height, width, _ = pixels.shape
    elements = sorted(record["elements"], key=lambda element: element["reading_order"])
    page = Page([one for one in elements if one["bbox"] is not None], width, height, pixels.min(axis=2))
    opener = _Opener(page, pixels)
    rows = opener.open_page()

    return {
        "rows": [_described(page, opener.frames, one) for one in rows],
        "parts": _parts(page, _flat(rows)),
        "figures": _figures(page, opener.blank, _flat(rows)),
        "contents": _contents(page),
    }


def _runs(marks: Mask) -> list[Run]:
    """The stretches of true values: the first and the last index of each."""
    edges = np.flatnonzero(np.diff(np.concatenate(([False], marks, [False]))))

    return [Run(int(start), int(end) - 1) for start, end in zip(edges[::2], edges[1::2], strict=True)]


def _any(marks: Mask, axis: int) -> Mask:
    """Which rows (axis 1) or columns (axis 0) hold a true value."""
    return np.asarray(marks.any(axis=axis), bool)


def _flat(rows: list[Row | Split]) -> list[Row]:
    return [
        row
        for one in rows
        for row in ([one] if isinstance(one, Row) else [row for _, inside in one.columns for row in _flat(inside)])
    ]


class _Opener:
    """Finds the openings: across the page first, and where that leaves one far from its question, in its column."""

    def __init__(self, page: Page, pixels: Pixels) -> None:
        self.page = page
        self.frames = _frame_columns(page.tinted)
        self.blank = self._blank(Region(0, 0, page.width, page.height))
        self._pixels = pixels
        self._changes: Mask | None = None

    @property
    def changes(self) -> Mask:
        """Where a pixel differs from the one under it. Few pages need it."""
        if self._changes is None:
            signed = self._pixels.astype(np.int16)
            self._changes = np.zeros((self.page.height, self.page.width), bool)
            self._changes[:-1] = (np.abs(signed[1:] - signed[:-1]) > STEADY).any(axis=2)

        return self._changes

    def open_page(self) -> list[Row | Split]:
        page = self.page
        units = sorted(
            (one for one in page.elements if page.is_unit(one)),
            key=lambda one: (round(one["bbox"][1], 2), one["bbox"][0]),
        )
        whole = Region(0, 0, page.width, page.height)
        rows = self._rows(units, self.blank, whole)
        found: list[Row | Split] = []
        for index, row in enumerate(rows):
            before = rows[index - 1].below if index else None
            after = rows[index + 1].above if index + 1 < len(rows) else None
            zone = Region(
                0,
                sum(row.above) // 2 if before == row.above else row.above.top,
                page.width,
                (sum(row.below) // 2 if after == row.below else row.below.bottom) + 1,
            )
            found += self._improved([row], zone, depth=2) if self._is_poor(row) else [row]

        return found

    def _is_poor(self, row: Row) -> bool:
        away = max(row.top - row.above.bottom, row.below.top - row.bottom)
        crowded = _share_columns(row.units, 0.05) and (len(row.units) > 2 or row.bottom - row.top > TALL * self.page.height)

        return crowded or away > FAR * self.page.height

    def _cost(self, rows: list[Row | Split]) -> float:
        """How far the openings are from their questions, all of them together."""
        total = 0.0
        for row in _flat(rows):
            for unit in row.units:
                box = self.page.box(unit)
                total += max(box.top - row.above.bottom, 0) + max(row.below.top - box.bottom, 0)

        return total

    def _improved(self, rows: list[Row], zone: Region, depth: int) -> list[Row | Split]:
        units = [unit for row in rows for unit in row.units]
        best: list[Row | Split] = [*rows]
        cost = self._cost(best)
        # Through a coloured box, between two of its lines: the box goes on through the opening.
        through = self._rows(units, self._steady(zone), zone)
        if self._cost([*through]) < cost * 0.8:
            best, cost = [*through], self._cost([*through])
        if depth == 0 or not any(self._is_poor(row) for row in _flat(best)):
            return best

        for middle in self._gutters(zone, units):
            columns: list[tuple[Region, list[Row | Split]]] = []
            for left, right in ((zone.left, middle), (middle, zone.right)):
                column = zone._replace(left=left, right=right)
                own = [one for one in units if left <= (self.page.box(one).left + self.page.box(one).right) / 2 < right]
                inside = self._rows(own, self._blank(column), column)
                poor = any(self._is_poor(row) for row in inside)
                columns.append((column, self._improved(inside, column, depth - 1) if poor else [*inside]))
            option: list[Row | Split] = [Split(zone.top, zone.bottom, columns)]
            # A page in one piece is worth something too.
            if self._cost(option) < cost * 0.6:
                best, cost = option, self._cost(option)

        return best

    def _blank(self, region: Region) -> list[Run]:
        """The runs of a region without ink. One may hold the side of a frame and nothing else."""
        tinted = self.page.tinted[region.top : region.bottom, region.left : region.right]
        frames = self.frames[region.left : region.right]
        count = tinted.sum(axis=1)
        clear = count == 0
        for y in np.flatnonzero((count > 0) & (count <= 2 * FRAME_WIDTH)):
            clear[y] = _is_open(tinted, int(y))

        found = []
        for top, bottom in _runs(clear):
            if bottom - top + 1 < LEAST_OPENING:
                continue
            # The end of a letter in the run: its rows belong to the print, and the longest clean stretch is left.
            clean = ~_any(tinted[top : bottom + 1][:, ~frames], axis=1)
            if not clean.any():
                continue
            start, end = max(_runs(clean), key=lambda run: run.bottom - run.top)
            enough = min(8, max(1, (bottom - top) // 2))
            run = Run(top + start, top + end) if end - start + 1 >= enough else Run(top, bottom)
            found.append(Run(run.top + region.top, run.bottom + region.top))

        return found

    def _steady(self, region: Region) -> list[Run]:
        """The runs of a region whose rows are all alike, whatever is on them: paper, colour, the sides of a box.

        Not inside anything printed: between two lines of a drawing the rows are alike too.
        """
        changes = self.changes[region.top : region.bottom, region.left : region.right]
        # A line of dots down the side of a box, with nothing near it, is a frame like any other.
        often = _any(changes, axis=0)
        ignored = np.zeros(often.shape, bool)
        for run in _runs(often):
            near = often[max(0, run.top - 8) : run.top].any() or often[run.bottom + 1 : run.bottom + 9].any()
            if run.bottom - run.top < 9 and not near and changes[:, run.top : run.bottom + 1].any(axis=1).mean() > 0.2:
                ignored[run.top : run.bottom + 1] = True
        alike = ~_any(changes[:, ~ignored], axis=1)
        for element in self.page.elements:
            box = self.page.box(element)
            if self.page.is_print(element) and box.left < region.right - 2 and box.right > region.left + 2:
                alike[max(int(box.top) + 4 - region.top, 0) : max(int(box.bottom) - 3 - region.top, 0)] = False

        return [
            # The row under the last one is alike too.
            Run(run.top + region.top, run.bottom + region.top)
            for run in _runs(alike)
            if run.bottom - run.top + 1 >= LEAST_OPENING
        ]

    def _gutters(self, zone: Region, units: list[Element]) -> list[int]:
        """Where a zone can fall into two columns: nothing printed stands across, but for a line of a frame."""
        page = self.page
        crossed = self.changes[zone.top : zone.bottom, zone.left : zone.right].sum(axis=0)
        solid, apart = np.zeros(page.width, bool), np.ones(page.width, bool)
        for element in page.elements:
            box = page.box(element)
            if page.is_print(element) and box.top < zone.bottom - 2 and box.bottom > zone.top + 2:
                solid[int(box.left) + 6 : max(int(box.right) - 6, 0)] = True
        for unit in units:
            box = page.box(unit)
            apart[int(box.left) + 6 : max(int(box.right) - 6, 0)] = False
        found: dict[tuple[int, int], list[int]] = defaultdict(list)
        apart = apart[zone.left : zone.right]
        clear = apart & ~solid[zone.left : zone.right]
        # A margin is no column: there is print on both sides.
        inked = np.flatnonzero(_any(page.tinted[zone.top : zone.bottom, zone.left : zone.right], axis=0))
        first, last = (int(inked[0]), int(inked[-1])) if len(inked) else (0, 0)
        # First the ones that not even a line of a frame crosses. Last the ones where a box of the record says there is
        # print and the picture shows none.
        for turn, free in enumerate(((crossed == 0) & clear, (crossed <= CROSSED) & clear, (crossed <= CROSSED) & apart)):
            for run in sorted(_runs(free), key=lambda run: run.top - run.bottom):
                if run.bottom - run.top + 1 < GUTTER:
                    break
                middle = zone.left + sum(run) // 2
                if not zone.left + first < middle < zone.left + last:
                    continue
                sides: list[list[Element]] = [[], []]
                for unit in units:
                    box = page.box(unit)
                    if box.left < middle - 6 and box.right > middle + 6:
                        break
                    sides[int((box.left + box.right) / 2 >= middle)].append(unit)
                else:
                    widths = (middle - zone.left, zone.right - middle)
                    if all(not own or width >= LEAST_COLUMN * page.width for own, width in zip(sides, widths, strict=True)):
                        found[turn, len(sides[0])].append(middle)

        # The widest are enough, of those that leave the same questions on each side.
        return list(dict.fromkeys(middle for alike in found.values() for middle in alike[:3]))

    def _rows(self, units: list[Element], blank: list[Run], region: Region) -> list[Row]:
        page = self.page
        rows: list[Row] = []
        for unit in units:
            box = page.box(unit)
            last = rows[-1] if rows else None
            if last is None or (
                box.top > last.bottom
                and any(min(run.bottom, box.top + 3) - max(run.top, last.bottom - 3) >= 1 for run in blank)
            ):
                rows.append(Row([unit], box.top, box.bottom, region.left, region.right))
            else:
                last.units.append(unit)
                last.top, last.bottom = min(last.top, box.top), max(last.bottom, box.bottom)

        first, foot = Run(region.top, region.top), Run(region.bottom - 1, region.bottom - 1)
        for row in rows:
            row.above = next((run for run in reversed(blank) if run.top <= row.top), first)
            row.below = next((run for run in blank if run.bottom >= row.bottom - 3), None) or (
                self._least_ink(row.bottom, region) if region.right - region.left == page.width else foot
            )

        return rows

    def _least_ink(self, bottom: float, region: Region) -> Run:
        """Where nothing is blank down to the foot: the row with the least ink right under the words."""
        printed = self.page.printed[:, region.left : region.right]
        near = range(max(int(bottom) - 2, 0), min(int(bottom) + 14, region.bottom))
        y = min(near, key=lambda row: (int(printed[row].sum()), row), default=region.bottom - 1)

        return Run(y, y)


def _passes(tinted: Mask, y: int, run: Run, around: int = 14) -> bool:
    """Whether the ink goes on above and below, as the side of a frame does and the end of a letter does not."""
    over, under = tinted[max(0, y - around) : y], tinted[y + 1 : y + 1 + around]
    part = slice(run.top, run.bottom + 1)

    return all(len(side) > 0 and side[:, part].any(axis=1).mean() > 0.25 for side in (over, under))


def _is_open(tinted: Mask, y: int) -> bool:
    runs = _runs(tinted[y])

    return (
        len(runs) <= 2
        and all(run.bottom - run.top < FRAME_WIDTH for run in runs)
        and all(_passes(tinted, y, run) for run in runs)
    )


def _frame_columns(tinted: Mask) -> Mask:
    """The columns the long thin lines of the page stand in, and the outer margin."""
    height, width = tinted.shape
    beside = np.pad(tinted, ((0, 0), (6, 6)))
    thin = tinted & ~(beside[:, :-12] | beside[:, 12:])
    longest = np.zeros(width, int)
    current = np.zeros(width, int)
    for row in thin[round(0.08 * height) : round(0.92 * height)]:
        current = np.where(row, current + 1, 0)
        longest = np.maximum(longest, current)
    kept = np.zeros(width, bool)
    kept[int(0.86 * width) :] = True
    for column in np.flatnonzero(longest > 60).tolist():
        kept[max(0, column - 3) : column + 4] = True

    return kept


def _described(page: Page, frames: Mask, one: Row | Split) -> dict[str, Any]:
    if isinstance(one, Split):
        return {
            "top": _fraction(one.top, page.height),
            "bottom": _fraction(one.bottom, page.height),
            # From the right, as the page is read.
            "columns": [
                {
                    "left": _fraction(region.left, page.width),
                    "right": _fraction(region.right, page.width),
                    "rows": [_described(page, frames, inside) for inside in rows],
                }
                for region, rows in reversed(one.columns)
            ],
        }

    stacked = _share_columns(one.units, 0.05)
    units = sorted(one.units, key=lambda unit: unit["bbox"][1 if stacked else 0])
    # The side of an example's frame, where it crosses the opening: the buttons stay inside it.
    edge = max((one.left + one.right) / 2, max(page.box(unit).right for unit in units) - 0.06 * page.width)
    lines = [
        int(column)
        for run in (one.above, one.below)
        for column in np.flatnonzero((page.tinted[run.top : run.bottom + 1].mean(axis=0) * frames) > 0.3)
        if edge < column < one.right
    ]

    return {
        "above": [_fraction(y, page.height) for y in one.above],
        "below": [_fraction(y, page.height) for y in one.below],
        "frame": _fraction(min(lines), page.width) if lines else None,
        "stacked": stacked,
        "units": [unit["id"] for unit in units],
    }


def _share_columns(units: list[Element], overlap: float) -> bool:
    return any(
        min(one["bbox"][2], other["bbox"][2]) - max(one["bbox"][0], other["bbox"][0]) > overlap
        for index, one in enumerate(units)
        for other in units[index + 1 :]
    )


def _fraction(value: float, whole: int) -> float:
    return round(float(value) / whole, 5)


@dataclass
class _Part:
    """A piece of the page as it is read larger, one under the other."""

    box: Box | None
    top: float
    side: str
    unit: str | None = None


def _parts(page: Page, rows: list[Row]) -> list[dict[str, Any]]:
    """The pieces of the page in reading order. Each is a part of the same picture (D255)."""
    figures = [page.box(one) for one in page.elements if one["type"] == "figure"]
    parts: list[_Part] = []
    done = set()

    def side_of(element: Element) -> str:
        if element["type"] == "figure":
            return "middle"
        return "right" if ARABIC.search(element["text"] or "") else "left"

    def walk(element: Element) -> None:
        if element["id"] in done:
            return
        done.add(element["id"])
        box = page.box(element)
        if page.is_unit(element):
            parts.append(_Part(_crop(page, figures, box), box.top, side_of(element), element["id"]))
            return
        inner = [child for child in page.children[element["id"]] if page.is_unit(child) or page.holds_units(child)]
        if not inner:
            own = element["type"] == "figure"
            parts.append(_Part(_crop(page, [] if own else figures, box), box.top, side_of(element)))
            return
        # Of what holds questions, only its first lines: each question comes on its own.
        first = min(page.box(child).top for child in inner)
        if first - box.top > 10:
            cuts = [row.above.bottom for row in rows if box.top + 12 < row.above.bottom <= first + 3 and row.bottom > first]
            floor = max(cuts) if cuts else int(first - 3)
            words = box._replace(bottom=min(floor, first - 3))
            parts.append(_Part(_crop(page, figures, words, floor), box.top, side_of(element)))
        for child in sorted(inner, key=lambda one: (round(one["bbox"][1], 2), one["bbox"][0])):
            walk(child)

    ids = {element["id"] for element in page.elements}
    for element in page.elements:
        if element["type"] != "figure_part" and element["parent_id"] not in ids:
            walk(element)

    # A figure is read just before the words beside it.
    for figure in [part for part in parts if part.side == "middle" and part.box and not part.unit]:
        parts.remove(figure)
        after = (
            index
            for index, part in enumerate(parts)
            if part.box and figure.box and part.top > figure.top - 0.02 * page.height and part.box.right > figure.box.right
        )
        parts.insert(next(after, len(parts)), figure)

    return [
        {
            "box": [
                _fraction(part.box.left, page.width),
                _fraction(part.box.top, page.height),
                _fraction(part.box.right, page.width),
                _fraction(part.box.bottom, page.height),
            ],
            "side": part.side,
            "unit": part.unit,
        }
        for part in parts
        if part.box
        and (part.unit or not any(_covers(other.box, part.box) for other in parts if other.box and other is not part))
    ]


def _is_within_another(part: _Part, parts: list[_Part]) -> bool:
    return any(_covers(other.box, part.box) for other in parts if other.box and part.box and other is not part)


def _covers(outer: Box, inner: Box, slack: int = 9) -> bool:
    return (
        inner.left >= outer.left - slack
        and inner.top >= outer.top - slack
        and inner.right <= outer.right + slack
        and inner.bottom <= outer.bottom + slack
        and _area(outer) > _area(inner)
    )


def _area(box: Box) -> float:
    return (box.right - box.left) * (box.bottom - box.top)


def _crop(page: Page, figures: list[Box], box: Box, floor: int | None = None) -> Box | None:
    """The print in a box and no more: past a figure beside it, and with the letters that stick out of it whole."""
    printed = page.printed
    for figure in figures:
        beside = min(box.bottom, figure.bottom) - max(box.top, figure.top) > 6
        if not beside or not (box.left < figure.right - 4 and figure.left - 4 < box.right):
            continue
        at_left = (figure.left + figure.right) / 2 < (box.left + box.right) / 2
        start, end = (box.left, min(box.right, figure.right + 4)) if at_left else (max(box.left, figure.left - 4), box.right)
        lost = printed[int(box.top) : int(box.bottom), int(start) : int(end)].copy()
        lost[max(0, int(figure.top - box.top) - 8) : max(0, int(figure.bottom - box.top) + 8)] = False
        if lost.sum() > 40:
            # The words go on under the figure: both are shown together.
            box = Box(
                min(box.left, figure.left),
                min(box.top, figure.top),
                max(box.right, figure.right),
                max(box.bottom, figure.bottom),
            )
        else:
            box = box._replace(left=end) if at_left else box._replace(right=start)

    left, top, right, bottom = (max(round(value), 0) for value in box)
    inside = printed[top:bottom, left:right]
    if not inside.any():
        return None
    rows, columns = np.flatnonzero(inside.any(axis=1)), np.flatnonzero(inside.any(axis=0))
    left, right = left + int(columns[0]), left + int(columns[-1]) + 1
    top, bottom = top + int(rows[0]), top + int(rows[-1]) + 1
    for _ in range(16):
        grown = (left, top, right, bottom)
        if top > 0 and printed[top - 1, left:right].any():
            top -= 1
        if bottom < (floor or page.height) and printed[bottom, left:right].any():
            bottom += 1
        if left > 0 and printed[top:bottom, left - 1].any():
            left -= 1
        if right < page.width and printed[top:bottom, right].any():
            right += 1
        if grown == (left, top, right, bottom):
            break

    return Box(max(left - 6, 0), max(top - 6, 0), min(right + 6, page.width), min(bottom + 6, page.height))


def _figures(page: Page, blank: list[Run], rows: list[Row]) -> list[dict[str, Any]]:
    """The figures whose parts have names, and where the page opens under each for the list of them."""
    found = []
    for element in page.elements:
        if element["type"] != "figure" or not page.children[element["id"]]:
            continue
        bottom = page.box(element).bottom
        run = next((run for run in blank if run.bottom >= bottom - 3), Run(page.height - 1, page.height - 1))
        found.append({"id": element["id"], "cut": _fraction(sum(run) / 2, page.height)})

    return found


def _contents(page: Page) -> list[dict[str, Any]]:
    """The printed lines of a contents page: every row of its tables, and a unit's name where it stands over one.

    Empty unless every table line ends in a page number.
    """
    tables = [one for one in page.elements if one["type"] == "table"]
    lines: list[dict[str, Any]] = []
    for table in tables:
        rows: dict[int, list[Element]] = defaultdict(list)
        for cell in table["cells"]:
            rows[cell["row"]].append(cell)
        texts = [[cell["text"].strip() for cell in sorted(rows[at], key=lambda cell: cell["column"])] for at in sorted(rows)]
        headed = 1 if texts and CONTENTS_HEAD.match(texts[0][-1]) else 0
        if not all(len(words) > 1 and words[-1].isdecimal() for words in texts[headed:]):
            return []
        for box, words in list(zip(_lines_of(page, page.box(table), len(texts)), texts, strict=True))[headed:]:
            lines.append(_contents_line(page, box, words[:-1], words[-1]))
    if not lines:
        return []
    for element in page.elements:
        text = (element["text"] or "").strip()
        if element["type"] == "heading" and CONTENTS_UNIT.match(text):
            lines.append(_contents_line(page, page.box(element), [text], None))

    return sorted(lines, key=lambda line: line["words"][1])


def _lines_of(page: Page, box: Box, count: int) -> list[Box]:
    """The lines of a table, told apart by the widest blanks between them."""
    top, bottom = max(int(box.top) - 4, 0), min(int(box.bottom) + 4, page.height)
    inked = _any(page.darkest[top:bottom, int(box.left) : int(box.right) + 1] < WORDS, axis=1)
    blanks = sorted(_runs(~inked), key=lambda run: run.top)
    inside = [run for run in blanks if run.top > 0 and run.bottom < len(inked) - 1]
    widest = sorted(sorted(inside, key=lambda run: run.top - run.bottom)[: count - 1])
    if len(widest) < count - 1:
        step = (bottom - top) / count
        return [Box(box.left, top + step * at, box.right, top + step * (at + 1)) for at in range(count)]
    edges = [Run(-1, -1), *widest, Run(len(inked), len(inked))]
    found = []
    for before, after in pairwise(edges):
        own = np.flatnonzero(inked[before.bottom + 1 : after.top]) + before.bottom + 1
        first, last = (int(own[0]), int(own[-1])) if len(own) else (before.bottom + 1, after.top)
        found.append(Box(box.left, top + first, box.right, top + last + 1))

    return found


def _contents_line(page: Page, box: Box, words: list[str], number: str | None) -> dict[str, Any]:
    text = " ".join(words)
    kind = "unit" if CONTENTS_UNIT.match(text) else "lesson" if CONTENTS_LESSON.match(text) else "part"
    label, title = None, text
    if kind != "part":
        label = words[0] if len(words) > 1 else " ".join(text.split()[:2])
        title = text[len(label) :].strip() or text
    leader = _leader(page, box) if number is not None else None

    return {
        "kind": kind,
        "label": label,
        "title": title,
        "printed_page_number": number,
        "words": [
            _fraction(leader[1] if leader else box.left, page.width),
            _fraction(box.top, page.height),
            _fraction(box.right, page.width),
            _fraction(box.bottom, page.height),
        ],
        "number": [_fraction(box.left, page.width), _fraction(leader[0], page.width)] if leader else None,
    }


def _leader(page: Page, box: Box) -> tuple[int, int] | None:
    """Where the dots between a line's page number and its words begin and end, when it has them."""
    dark = page.darkest[int(box.top) : int(box.bottom), int(box.left) : int(box.right) + 1] < WORDS
    pieces = _runs(_any(dark, axis=0))
    dots = [
        run.bottom - run.top < FRAME_WIDTH and int(dark[:, run.top : run.bottom + 1].any(axis=1).sum()) <= FRAME_WIDTH
        for run in pieces
    ]
    # Long enough to be no full stop.
    stretch = max(_runs(np.array(dots, bool)), key=lambda run: run.bottom - run.top, default=Run(0, 0))
    if stretch.bottom - stretch.top < 5 or stretch.top == 0 or stretch.bottom == len(pieces) - 1:
        return None

    return int(box.left) + pieces[stretch.top - 1].bottom + 1, int(box.left) + pieces[stretch.bottom + 1].top
