"""Deterministic page extraction: everything a PDF page states about itself, with positions. No model is involved.

Output is one ``RawPage`` per page: text-layer words, the lines of text they form ("segments"), vector drawing regions,
embedded images, the printed page number. Coordinates are page-relative, 0 to 1, origin at the top-left corner.

The Arabic text of these PDFs is stored glyph by glyph in visual (left-to-right) order. Taken as it comes it reads
backwards and lam-alef breaks; reversed per glyph it is readable, but diacritics may sit on the wrong letter. It is
therefore evidence to compare a reading with, never the reading itself.

``pdfplumber`` (MIT) and ``pypdfium2`` (Apache/BSD) are imported by the functions that need them, so the backend can
import this module without having them installed.
"""

import hashlib
import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .visibility import HiddenText, hidden_text

EXTRACTION_VERSION = "4"
RENDER_DPI = 150

Box = tuple[float, float, float, float]

_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
_WORD_GAP = 1.6
_SEGMENT_GAP = 13.0
_BAR_MAX_THICKNESS = 1.3


class RawModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RawWord(RawModel):
    index: int
    text: str = Field(description="Logical order: Arabic runs are reversed glyph by glyph from the stored visual order.")
    bbox: Box
    font: str
    size: float = Field(description="Font size in points.")
    color: str
    arabic: bool
    script: str = Field(description="base, raised (exponent) or lowered (index, limit) relative to its larger neighbour.")
    fraction: str | None = Field(description="num or den when the word stands above or under a fraction bar.")


class RawSegment(RawModel):
    index: int
    bbox: Box
    word_indices: list[int]
    text: str = Field(description="Words in logical order. Fractions are linearised as (numerator)/(denominator).")
    arabic: bool
    color: str
    bold: bool


class RawObject(RawModel):
    kind: str
    bbox: Box


class RawDrawing(RawModel):
    index: int
    bbox: Box
    kinds: dict[str, int] = Field(description="How many rect, curve, line and image objects the region holds.")
    objects: list[RawObject] = Field(description="The single objects of the region, so parts of a figure can be located.")
    furniture: bool = Field(False, description="Wholly in the top or bottom band of the sheet: header or footer decoration.")


class RawImage(RawModel):
    index: int
    bbox: Box
    pixel_width: int
    pixel_height: int


class RawPage(RawModel):
    extraction_version: str = EXTRACTION_VERSION
    source_name: str
    source_sha256: str
    pdf_page_index: int = Field(ge=1, description="Order of the sheet in the PDF file, starting at 1.")
    printed_page_number: str | None
    printed_page_number_word: int | None
    width_pt: float
    height_pt: float
    rotation: int
    image_file: str | None
    image_dpi: int | None
    words: list[RawWord]
    segments: list[RawSegment]
    drawings: list[RawDrawing]
    images: list[RawImage]
    watermark: str | None = Field(None, description="Text of a large slanted stamp over the page, left out of the words.")
    hidden_glyphs: dict[str, int] = Field(
        default={}, description="Glyphs the file holds but the page does not show, by reason. They are left out of the words."
    )


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def union_boxes(boxes: Iterable[Sequence[float]]) -> Box:
    items = list(boxes)
    if not items:
        raise ValueError("no boxes to unite")
    return (min(b[0] for b in items), min(b[1] for b in items), max(b[2] for b in items), max(b[3] for b in items))


def is_arabic(text: str) -> bool:
    return bool(_ARABIC.search(text))


def _color(value: Any) -> str:
    if value is None:
        return "none"
    parts = value if isinstance(value, (list, tuple)) else (value,)
    return ",".join(f"{float(p):.2f}" if isinstance(p, (int, float)) else str(p) for p in parts)


def _baseline(char: dict[str, Any]) -> float:
    """Distance of the glyph's baseline from the top of the sheet."""
    matrix = char.get("matrix")
    height = char.get("page_height")
    if matrix is None or height is None:
        return float(char["bottom"]) - 0.22 * float(char["size"])
    return float(height) - float(matrix[5])


def _repair_height(char: dict[str, Any]) -> None:
    """Set the glyph's top and bottom from its baseline when the font's own metrics are wrong.

    Measured on the five books (rendered ink against the PDF's box, in font sizes): the Arabic fonts declare 0.21 above
    and 0.79 below the baseline, while the ink reaches about 0.64 to 0.85 above and 0.25 to 0.43 below. Used as declared,
    every Arabic box starts in the middle of its line and hangs over the next one.
    """
    size, baseline = float(char["size"]), float(char["baseline"])
    arabic = is_arabic(char["text"])
    if arabic or baseline - float(char["top"]) < 0.6 * size:
        above, below = (0.85, 0.35) if arabic else (0.76, 0.24)
        char["top"], char["bottom"] = baseline - above * size, baseline + below * size


def _is_mark(text: str) -> bool:
    return all(unicodedata.combining(c) for c in text)


_WATERMARK_SIZE = 60.0


def _is_watermark(char: dict[str, Any]) -> bool:
    """Very large slanted glyphs across the page are a stamp such as «draft», not book text."""
    matrix = char.get("matrix") or (1, 0, 0, 1, 0, 0)
    slanted = abs(matrix[1]) > 0.1 and abs(matrix[0]) > 0.1
    return float(char["size"]) >= _WATERMARK_SIZE and slanted


def _watermark_text(chars: list[dict[str, Any]]) -> str | None:
    stamp = [c for c in chars if _is_watermark(c) and c["text"].strip()]
    return "".join(c["text"] for c in sorted(stamp, key=lambda c: (c["top"], -c["x0"]))) or None


def _without_hidden(chars: list[dict[str, Any]], hidden: HiddenText) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """The glyphs that show on the page, and how many do not, by reason. Spaces go with the glyph before them."""
    shown: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    dropped = False
    for char in chars:
        if char["text"].strip():
            reason = hidden.reason(char)
            dropped = reason is not None
            if reason is not None:
                counts[reason] = counts.get(reason, 0) + 1
        if not dropped:
            shown.append(char)
    return shown, dict(sorted(counts.items()))


def _without_overprint(chars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Outlined and shadowed titles print the same glyph several times at almost the same place. Keep one."""
    kept: list[dict[str, Any]] = []
    seen: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for char in chars:
        twins = seen.setdefault((char["text"], round(char["size"])), [])
        if any(abs(t["x0"] - char["x0"]) < 1.2 and abs(t["top"] - char["top"]) < 1.2 for t in twins):
            continue
        twins.append(char)
        kept.append(char)
    return kept


def _attach_marks(chars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Give each Arabic diacritic to the letter printed under or over it."""
    letters = [dict(c) for c in chars if c["text"].strip() and not _is_mark(c["text"])]
    arabic = [c for c in letters if is_arabic(c["text"])]
    for mark in (c for c in chars if c["text"].strip() and _is_mark(c["text"])):
        center = (mark["x0"] + mark["x1"]) / 2
        near = [c for c in arabic if abs(c["baseline"] - mark["baseline"]) < 0.7 * c["size"]]
        if not near:
            continue
        host = min(
            near,
            key=lambda c: (max(c["x0"] - center, center - c["x1"], 0.0) + abs(c["baseline"] - mark["baseline"]), c["x0"]),
        )
        host["text"] += mark["text"]
    return letters


def _words_from_chars(chars: list[dict[str, Any]], page_height: float) -> list[dict[str, Any]]:
    """Group glyphs into words: one baseline, one size, one colour, touching."""
    prepared = []
    for char in _without_overprint([c for c in chars if not _is_watermark(c)]):
        item = {**char, "page_height": page_height}
        item["baseline"] = _baseline(item)
        _repair_height(item)
        prepared.append(item)
    lines: dict[tuple[int, int, str], list[dict[str, Any]]] = {}
    for char in _attach_marks(prepared):
        key = (round(char["baseline"]), round(char["size"]), _color(char.get("non_stroking_color")))
        lines.setdefault(key, []).append(char)
    words: list[dict[str, Any]] = []
    for (_, _, color), members in lines.items():
        members.sort(key=lambda c: (c["x0"] + c["x1"]) / 2)
        current: list[dict[str, Any]] = []
        right = 0.0
        for char in members:
            touching = char["x0"] - right <= _WORD_GAP
            if current and touching and is_arabic(char["text"]) == is_arabic(current[0]["text"]):
                current.append(char)
                right = max(right, char["x1"])
                continue
            if current:
                words.append(_make_word(current, color))
            current, right = [char], char["x1"]
        if current:
            words.append(_make_word(current, color))
    return words


def _make_word(chars: list[dict[str, Any]], color: str) -> dict[str, Any]:
    arabic = any(is_arabic(c["text"]) for c in chars)
    ordered = list(reversed(chars)) if arabic else chars
    text = "".join(c["text"] for c in ordered)
    x0, top, x1, bottom = union_boxes([(c["x0"], c["top"], c["x1"], c["bottom"]) for c in chars])
    return {
        "text": text,
        "x0": x0,
        "top": top,
        "x1": x1,
        "bottom": bottom,
        "font": chars[0]["fontname"].split("+")[-1],
        "size": round(float(chars[0]["size"]), 1),
        "color": color,
        "arabic": arabic,
        "baseline": chars[0]["baseline"],
        "script": "base",
        "fraction": None,
    }


def _fraction_bars(page: Any, words: list[dict[str, Any]]) -> list[tuple[dict[str, float], list[int], list[int]]]:
    """Short horizontal rules with text directly above and directly below, both inside the rule's width."""
    found: list[tuple[dict[str, float], list[int], list[int]]] = []
    for obj in [*page.lines, *page.rects]:
        width, height = obj["x1"] - obj["x0"], obj["bottom"] - obj["top"]
        if height > _BAR_MAX_THICKNESS or not 3 <= width <= 260:
            continue
        y = (obj["top"] + obj["bottom"]) / 2
        above, below = [], []
        for index, word in enumerate(words):
            if word["arabic"] or word["x0"] < obj["x0"] - 2 or word["x1"] > obj["x1"] + 2:
                continue
            center = (word["top"] + word["bottom"]) / 2
            if center < y and -4 <= y - word["bottom"] <= 5:
                above.append(index)
            elif center > y and -4 <= word["top"] - y <= 5:
                below.append(index)
        if above and below:
            _extend_side(words, above, below, obj, above_bar=True, y=y)
            _extend_side(words, below, above, obj, above_bar=False, y=y)
            span = union_boxes([(words[i]["x0"], 0, words[i]["x1"], 0) for i in above + below])
            if span[2] - span[0] >= 0.3 * width:
                found.append(({"x0": obj["x0"], "x1": obj["x1"], "y": y}, above, below))
    unique: list[tuple[dict[str, float], list[int], list[int]]] = []
    for item in sorted(found, key=lambda f: f[0]["x1"] - f[0]["x0"], reverse=True):
        if not any(abs(item[0]["y"] - u[0]["y"]) < 1 and abs(item[0]["x0"] - u[0]["x0"]) < 1 for u in unique):
            unique.append(item)
    return unique


def _extend_side(
    words: list[dict[str, Any]], side: list[int], other: list[int], bar: dict[str, Any], *, above_bar: bool, y: float
) -> None:
    """Add the exponents, indices and inner fractions that stand further from the bar than its first row of text."""
    grown = True
    while grown:
        grown = False
        for index, word in enumerate(words):
            if index in side or index in other or word["arabic"]:
                continue
            if word["x0"] < bar["x0"] - 2 or word["x1"] > bar["x1"] + 2:
                continue
            if ((word["top"] + word["bottom"]) / 2 < y) != above_bar:
                continue
            for member in side:
                host = words[member]
                gap = max(word["x0"] - host["x1"], host["x0"] - word["x1"])
                overlap = min(word["bottom"], host["bottom"]) - max(word["top"], host["top"])
                if gap <= 6 and overlap >= 0.3 * min(word["size"], host["size"]):
                    side.append(index)
                    grown = True
                    break


def _mark_scripts(words: list[dict[str, Any]]) -> None:
    """Find exponents, indices and limits by comparing each small word with its larger neighbour."""
    math = [w for w in words if not w["arabic"]]
    for word in math:
        for host in math:
            if host["size"] < 1.2 * word["size"]:
                continue
            gap = word["x0"] - host["x1"]
            if host["size"] > 16:
                # A stretched bracket has no useful baseline: an exponent stands against its upper end.
                middle = (host["top"] + host["bottom"]) / 2
                low = (word["top"] + word["bottom"]) / 2
                close = -2 <= gap <= 3.5 and host["top"] - word["size"] <= low <= middle - 0.15 * host["size"]
                if close and host["text"][-1] in ")]|":
                    word["script"] = "raised"
                    break
                continue
            shift = host["baseline"] - word["baseline"]
            beside = -2 <= gap <= 3.5 and 1.5 <= abs(shift) <= 0.75 * host["size"]
            under = word["x0"] < host["x1"] and word["x1"] > host["x0"] and -1.1 * host["size"] <= shift <= -4
            if beside and word["fraction"] == host["fraction"]:
                word["script"] = "raised" if shift > 0 else "lowered"
                break
            if under and word["fraction"] is None and host["text"].endswith("lim"):
                word["script"] = "lowered"
                break
    grown = True
    while grown:
        grown = False
        for word in math:
            if word["script"] != "base":
                continue
            for host in math:
                second = (
                    host["script"] == "raised"
                    and word["size"] < 0.95 * host["size"]
                    and -1.5 <= word["x0"] - host["x1"] <= 2.5
                    and 0.8 <= host["baseline"] - word["baseline"] <= host["size"]
                )
                if second or (
                    host["script"] != "base"
                    and abs(host["size"] - word["size"]) < 0.3
                    and abs(host["baseline"] - word["baseline"]) < 0.6
                    and -1 <= max(word["x0"] - host["x1"], host["x0"] - word["x1"]) <= 3
                ):
                    word["script"] = host["script"]
                    grown = True
                    break


def _segments(page: Any, words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Unite words into lines, keeping fractions whole and splitting at wide gaps and at colour changes."""
    parent = list(range(len(words)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i: int, j: int) -> None:
        parent[find(i)] = find(j)

    axis = [w["baseline"] for w in words]
    bars = _fraction_bars(page, words)
    bar_text: dict[int, tuple[dict[str, float], list[int], list[int]]] = {}
    for bar, above, below in bars:
        for index in above:
            words[index]["fraction"] = "num"
        for index in below:
            words[index]["fraction"] = "den"
        members = above + below
        for index in members:
            axis[index] = bar["y"] + 0.24 * 12
            join(index, members[0])
        for index in members:
            bar_text.setdefault(index, (bar, above, below))
    _mark_scripts(words)

    order = sorted(range(len(words)), key=lambda i: words[i]["x0"])
    for position, i in enumerate(order):
        for j in order[position + 1 :]:
            a, b = words[i], words[j]
            gap = b["x0"] - a["x1"]
            if b["x0"] - a["x0"] > 320:
                break
            if gap > _SEGMENT_GAP or a["color"] != b["color"]:
                continue
            small, large = min(a["size"], b["size"]), max(a["size"], b["size"])
            tolerance = 3.2 if a["fraction"] or b["fraction"] else 2.2
            if abs(axis[i] - axis[j]) <= tolerance:
                join(i, j)
            elif gap <= 4 and not (a["arabic"] or b["arabic"]):
                # Exponents and indices are small and shifted; stretched brackets are large and shifted.
                overlap = min(a["bottom"], b["bottom"]) - max(a["top"], b["top"])
                if (small < 0.85 * large and overlap >= 0.3 * small) or overlap >= 0.75 * small:
                    join(i, j)

    groups: dict[int, list[int]] = {}
    for index in range(len(words)):
        groups.setdefault(find(index), []).append(index)
    result = []
    for members in groups.values():
        arabic = any(words[i]["arabic"] for i in members)
        result.append(
            {
                "members": members,
                "text": _linearise(members, words, bar_text, arabic),
                "arabic": arabic,
                "bbox": union_boxes([(words[i]["x0"], words[i]["top"], words[i]["x1"], words[i]["bottom"]) for i in members]),
                "color": words[members[0]]["color"],
                "bold": all("Light" not in words[i]["font"] and "Regular" not in words[i]["font"] for i in members),
            }
        )
    result.sort(key=lambda s: (round(s["bbox"][1] / 6), -s["bbox"][2]))
    return result


def _marked(word: dict[str, Any]) -> str:
    return {"raised": "^", "lowered": "_"}.get(word["script"], "") + str(word["text"])


def _linearise(
    members: list[int],
    words: list[dict[str, Any]],
    bar_text: dict[int, tuple[dict[str, float], list[int], list[int]]],
    arabic: bool,
) -> str:
    atoms: list[tuple[float, float, str, bool]] = []
    used: set[int] = set()
    for index in members:
        if index in used:
            continue
        if index in bar_text:
            _, above, below = bar_text[index]
            top = " ".join(_marked(words[i]) for i in sorted(above, key=lambda k: words[k]["x0"]))
            low = " ".join(_marked(words[i]) for i in sorted(below, key=lambda k: words[k]["x0"]))
            box = union_boxes([(words[i]["x0"], 0, words[i]["x1"], 0) for i in above + below])
            atoms.append((box[0], box[2], f"({top})/({low})", False))
            used.update(above + below)
        else:
            word = words[index]
            atoms.append((word["x0"], word["x1"], _marked(word), word["arabic"]))
            used.add(index)
    atoms.sort(key=lambda a: a[0])
    if not arabic:
        return " ".join(a[2] for a in atoms)
    runs: list[list[str]] = []
    previous: bool | None = None
    for _, _, text, is_ar in reversed(atoms):
        if is_ar or previous is not False:
            runs.append([text])
        else:
            runs[-1].insert(0, text)
        previous = is_ar
    return " ".join(" ".join(run) for run in runs)


def _curve_box(obj: dict[str, Any]) -> Box:
    """True extent of an object. pdfplumber boxes a curve by its end points only, which cuts off its bulges."""
    boxes = [(obj["x0"], obj["top"], obj["x1"], obj["bottom"])]
    last: tuple[float, float] | None = None
    for command, *points in obj.get("path") or []:
        controls: list[tuple[float, float]] = []
        if last is not None:
            if command == "c" and len(points) == 3:
                controls = [last, *points]
            elif command == "v" and len(points) == 2:
                controls = [last, last, *points]
            elif command == "y" and len(points) == 2:
                controls = [last, points[0], points[1], points[1]]
        if controls:
            for step in range(1, 12):
                t = step / 12
                weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3)
                x = sum(w * p[0] for w, p in zip(weights, controls, strict=True))
                y = sum(w * p[1] for w, p in zip(weights, controls, strict=True))
                boxes.append((x, y, x, y))
        if points:
            last = points[-1]
    return union_boxes(boxes)


def _drawing_objects(page: Any) -> list[tuple[Box, str]]:
    objects: list[tuple[Box, str]] = []
    for kind, items in (("rect", page.rects), ("curve", page.curves), ("line", page.lines), ("image", page.images)):
        for obj in items:
            x0, top, x1, bottom = _curve_box(obj)
            x0, top = max(0.0, x0), max(0.0, top)
            x1, bottom = min(float(page.width), x1), min(float(page.height), bottom)
            if x1 - x0 < 0 or bottom - top < 0:
                continue
            objects.append(((x0, top, x1, bottom), kind))
    return _without_hatching(objects, page)


def _without_hatching(objects: list[tuple[Box, str]], page: Any) -> list[tuple[Box, str]]:
    """Drop decorative hatching: many parallel slanted strokes. Its clip path is lost, so its box would be wrong."""
    slopes: dict[int, list[Box]] = {}
    for line in page.lines:
        dx, dy = line["x1"] - line["x0"], line["bottom"] - line["top"]
        if dx > 1 and dy > 1:
            slopes.setdefault(round(20 * dy / dx), []).append((line["x0"], line["top"], line["x1"], line["bottom"]))
    drop = {tuple(round(v) for v in box) for boxes in slopes.values() if len(boxes) >= 15 for box in boxes}
    return [o for o in objects if o[1] != "line" or tuple(round(v) for v in o[0]) not in drop]


def _drawing_regions(
    objects: list[tuple[Box, str]], reach: float = 3.0
) -> list[tuple[Box, dict[str, int], list[tuple[Box, str]]]]:
    """Connected components of touching objects.

    A page can hold more than 40,000 strokes, so each object is compared with all that begin to the left of it at once.
    """
    if not objects:
        return []
    import numpy as np  # noqa: PLC0415

    boxes = np.array([box for box, _ in objects], dtype=float)
    order = np.argsort(boxes[:, 0], kind="stable")
    left, top, right, bottom = boxes[order].T
    parent = list(range(len(objects)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    group = np.arange(len(objects))
    """A group that each object was put in; `find` gives the one that it has become."""
    for i in range(1, len(objects)):
        touching = (right[:i] + reach >= left[i]) & (top[i] - reach <= bottom[:i]) & (top[:i] - reach <= bottom[i])
        for other in np.unique(group[:i][touching]).tolist():
            parent[find(other)] = i
        if i % 256 == 0:  # keep the number of different groups in the array small
            known, places = np.unique(group[: i + 1], return_inverse=True)
            group[: i + 1] = np.array([find(g) for g in known.tolist()])[places]
    members_of: dict[int, list[int]] = {}
    root = {int(place): find(k) for k, place in enumerate(order.tolist())}
    for index in range(len(objects)):
        members_of.setdefault(root[index], []).append(index)
    regions = []
    for members in members_of.values():
        kinds: dict[str, int] = {}
        for index in members:
            kinds[objects[index][1]] = kinds.get(objects[index][1], 0) + 1
        regions.append((union_boxes([objects[i][0] for i in members]), kinds, [objects[i] for i in members]))
    regions.sort(key=lambda r: (r[0][1], -r[0][2]))
    return regions


def extract_pages(
    pdf_path: Path,
    page_indices: Sequence[int],
    *,
    image_dir: Path | None = None,
    dpi: int = RENDER_DPI,
    furniture_margin: float = 0.09,
) -> list[RawPage]:
    """Extract the given sheets (1-based). When ``image_dir`` is given, a PNG of each sheet is written there."""
    return list(iter_pages(pdf_path, page_indices, image_dir=image_dir, dpi=dpi, furniture_margin=furniture_margin))


def iter_pages(
    pdf_path: Path,
    page_indices: Sequence[int],
    *,
    image_dir: Path | None = None,
    dpi: int = RENDER_DPI,
    furniture_margin: float = 0.09,
) -> Iterator[RawPage]:
    """The same, one sheet at a time: what a sheet needed is given back before the next one is read."""
    import pdfplumber  # noqa: PLC0415
    import pypdfium2  # noqa: PLC0415

    sha = file_sha256(pdf_path)
    name = pdf_path.stem
    with pdfplumber.open(pdf_path) as pdf, pypdfium2.PdfDocument(str(pdf_path)) as document:
        for number in page_indices:
            page = pdf.pages[number - 1]
            width, height = float(page.width), float(page.height)
            chars, hidden = _without_hidden(page.chars, hidden_text(document, number))
            words = _words_from_chars(chars, height)
            words.sort(key=lambda w: (round(w["top"] / 6), -w["x1"] if w["arabic"] else w["x0"]))
            segments = _segments(page, words)

            objects = _drawing_objects(page)
            bars = {(round(b["x0"], 1), round(b["y"], 1)) for b, _, _ in _fraction_bars(page, words)}
            objects = [o for o in objects if (round(o[0][0], 1), round((o[0][1] + o[0][3]) / 2, 1)) not in bars]
            band = furniture_margin * height
            furniture = [o for o in objects if o[0][3] <= band or o[0][1] >= height - band]
            content = [o for o in objects if not (o[0][3] <= band or o[0][1] >= height - band)]

            def rel(box: Sequence[float], w: float = width, h: float = height) -> Box:
                return (round(box[0] / w, 5), round(box[1] / h, 5), round(box[2] / w, 5), round(box[3] / h, 5))

            printed = _printed_number(words, segments, width, height)
            image_file = None
            if image_dir is not None:
                image_file = f"{name}-p{number:03d}.png"
                render_page(pdf_path, number, image_dir / image_file, dpi=dpi)
            raw = RawPage(
                source_name=name,
                source_sha256=sha,
                pdf_page_index=number,
                printed_page_number=words[printed]["text"] if printed is not None else None,
                printed_page_number_word=printed,
                width_pt=width,
                height_pt=height,
                rotation=int(page.rotation or 0),
                watermark=_watermark_text(chars),
                hidden_glyphs=hidden,
                image_file=image_file,
                image_dpi=dpi if image_file else None,
                words=[
                    RawWord(
                        index=i,
                        text=w["text"],
                        bbox=rel((w["x0"], w["top"], w["x1"], w["bottom"])),
                        font=w["font"],
                        size=w["size"],
                        color=w["color"],
                        arabic=w["arabic"],
                        script=w["script"],
                        fraction=w["fraction"],
                    )
                    for i, w in enumerate(words)
                ],
                segments=[
                    RawSegment(
                        index=i,
                        bbox=rel(s["bbox"]),
                        word_indices=sorted(s["members"]),
                        text=s["text"],
                        arabic=s["arabic"],
                        color=s["color"],
                        bold=s["bold"],
                    )
                    for i, s in enumerate(segments)
                ],
                drawings=[
                    RawDrawing(
                        index=i,
                        bbox=rel(box),
                        kinds=kinds,
                        objects=[RawObject(kind=k, bbox=rel(b)) for b, k in items],
                        furniture=fixed,
                    )
                    for i, (box, kinds, items, fixed) in enumerate(
                        [(*r, False) for r in _drawing_regions(content)] + [(*r, True) for r in _drawing_regions(furniture)]
                    )
                ],
                images=[
                    RawImage(
                        index=i,
                        bbox=rel((m["x0"], m["top"], m["x1"], m["bottom"])),
                        pixel_width=int(m["srcsize"][0]),
                        pixel_height=int(m["srcsize"][1]),
                    )
                    for i, m in enumerate(page.images)
                ],
            )
            page.close()
            pdf.doc._cached_objs.clear()  # every decoded stream of the sheet; the file is read again where it is needed
            del page, chars, words, segments, objects, furniture, content
            yield raw
            del raw


def _printed_number(words: list[dict[str, Any]], segments: list[dict[str, Any]], width: float, height: float) -> int | None:
    """The printed number is digits alone in the bottom band of the sheet, or else in the top band.

    Digits of the content reach into the bottom band too: the denominator of the last line, a label of a figure. So a digit
    of a fraction, an exponent and a number that shares its line with other print are left out, and of the rest the one in
    the largest type wins, then the one nearest to the edge of the sheet, then the one nearest to its side or its middle
    axis. Two that are equal in all of this leave the page without a number, for a person to look at.
    """
    alone = {segment["members"][0] for segment in segments if len(segment["members"]) == 1}
    digits = [
        i
        for i, w in enumerate(words)
        if i in alone
        and w["fraction"] is None
        and w["script"] == "base"
        and re.fullmatch(r"[0-9\u0660-\u0669]{1,3}", w["text"])
    ]

    def rank(index: int, edge: float) -> tuple[float, float, float]:
        word = words[index]
        middle = (word["x0"] + word["x1"]) / 2
        aside = min(middle, width - middle, abs(middle - width / 2))
        return (-round(word["size"]), round(abs(edge - word["baseline"]) / 3), round(aside / 3))

    for band, edge in (
        ([i for i in digits if words[i]["top"] > 0.91 * height], height),
        ([i for i in digits if words[i]["bottom"] < 0.06 * height], 0.0),
    ):
        ranked = sorted(band, key=lambda i: rank(i, edge))
        if ranked:
            tied = len(ranked) > 1 and rank(ranked[0], edge) == rank(ranked[1], edge)
            return None if tied else ranked[0]
    return None


def render_page(pdf_path: Path, number: int, out: Path, *, dpi: int = RENDER_DPI, keep_stamp: bool = False) -> None:
    next(render_pages(pdf_path, [number], lambda _: out, dpi=dpi, keep_stamp=keep_stamp))


def render_pages(
    pdf_path: Path,
    numbers: Sequence[int],
    target: Callable[[int], Path],
    *,
    dpi: int = RENDER_DPI,
    keep_stamp: bool = False,
) -> Iterator[tuple[int, int]]:
    """Draw the pictures of some sheets, the file opened once. Gives each sheet with how many stamp objects were left out.

    The ministry's draft stamp is left out of the picture as it is left out of the words (see ``stamp``).
    """
    import pypdfium2  # noqa: PLC0415

    from .stamp import drop_stamp  # noqa: PLC0415

    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        for number in numbers:
            page = document[number - 1]
            dropped = 0 if keep_stamp else drop_stamp(page)
            out = target(number)
            out.parent.mkdir(parents=True, exist_ok=True)
            page.render(scale=dpi / 72).to_pil().save(out)
            page.close()
            yield number, dropped
    finally:
        document.close()
