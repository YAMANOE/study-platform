"""Measured checks of a page record against the raw extraction of the same page.

The text layer is independent evidence of WHICH symbols are printed and how high they stand, not of their structure.
So maths is compared as counts of symbols, overall and among raised and lowered ones; a wrong nesting that uses the same
symbols at the same heights is not caught here.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from typing import Any

from pydantic import BaseModel

from .extraction import Box, RawPage
from .latex_commands import FUNCTIONS, PRINTED, SETTINGS, STRUCTURE, is_known
from .page_record import PageRecord

_FOLD = str.maketrans(
    {
        "−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-", "′": "'", "’": "'", "‘": "'", "∘": "◦", "°": "◦", "˚": "◦",
        "⋅": "·", "•": "·", "∙": "·",
        "𝜋": "π", "Π": "π", "∣": "|", "〈": "⟨", "〉": "⟩", "×": "×", "∶": ":", "“": '"', "”": '"', "∆": "Δ",
        "ϕ": "φ", "ø": "∅",
        "∛": "√", "∜": "√", "…": ".", "\u00a0": "", "\u200f": "", "\u200e": "", "⇀": "", "→": "→", "\u20d7": "",
    }
)  # fmt: skip
_IGNORED = set(" \t\n,;.:،؛؟?{}\\~⎧⎨⎩⎪⎫⎬⎭")


class LatexError(ValueError):
    pass


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.replace("˚", "°").replace("″", "''").replace("‴", "'''").replace("…", ""))
    return text.translate(_FOLD).replace("∛", "√")


_COMMAND = re.compile(r"\\([A-Za-z]+)\*?")


def unknown_commands(latex: str) -> list[str]:
    """Commands that the table of known commands does not hold, in order, each once."""
    names = (match[1] for match in _COMMAND.finditer(latex.replace(r"\\", "  ")))
    return list(dict.fromkeys("\\" + name for name in names if not is_known(name)))


def latex_symbols(latex: str) -> list[tuple[str, str]]:
    """Every printed symbol of a LaTeX string with its height: base, raised or lowered.

    A command that is not known prints nothing here; ``unknown_commands`` names it. Only braces that do not close and an
    argument that is missing raise ``LatexError``.
    """
    out: list[tuple[str, str]] = []
    braces = re.findall(r"(?<!\\)[{}]", latex.replace(r"\\", "  "))
    if braces.count("{") != braces.count("}"):
        raise LatexError(f"unbalanced braces in {latex!r}")

    def group(position: int) -> tuple[str, int]:
        while position < len(latex) and latex[position] == " ":
            position += 1
        if position >= len(latex):
            raise LatexError(f"missing argument in {latex!r}")
        if latex[position] == "{":
            depth = 0
            for end in range(position, len(latex)):
                if latex[end - 1 : end] == "\\":
                    continue
                depth += {"{": 1, "}": -1}.get(latex[end], 0)
                if depth == 0:
                    return latex[position + 1 : end], end + 1
            raise LatexError(f"unbalanced braces in {latex!r}")
        if latex[position] == "\\":
            match = re.match(r"\\[A-Za-z]+", latex[position:])
            end = position + (match.end() if match else 2)
            return latex[position:end], end
        return latex[position], position + 1

    def walk(text: str, level: str) -> None:
        out.extend((s, own if own != "base" else level) for s, own in latex_symbols(text))

    def printed(text: str) -> None:
        out.extend((c, "base") for c in _fold(text) if c not in _IGNORED)

    position = 0
    while position < len(latex):
        char = latex[position]
        if char in "^_":
            content, position = group(position + 1)
            if char == "^" and content.strip("' ") == "" and "'" in content:
                out.extend(("'", "base") for c in content if c == "'")
            else:
                walk(content, "raised" if char == "^" else "lowered")
            continue
        if char != "\\":
            printed("" if char in "&!" else char)
            position += 1
            continue
        match = _COMMAND.match(latex, position)
        if not match:
            symbol = latex[position + 1 : position + 2]
            if symbol not in ("!", ">", ":"):  # thin spaces
                printed("|" if symbol == "|" else symbol)
            position += 2
            continue
        name, position = match[1], match.end()
        if name in FUNCTIONS:
            out.extend((c, "base") for c in name)
        elif name == "sqrt":
            out.append(("√", "base"))
            if latex[position : position + 1] == "[":
                end = latex.find("]", position)
                if end < 0:
                    raise LatexError(f"the index of the root does not close in {latex!r}")
                out.extend((s, "radical_index") for s, _ in latex_symbols(latex[position + 1 : end]))
                position = end + 1
        elif name in PRINTED:
            printed(PRINTED[name])
        elif name in ("begin", "end"):
            environment, position = group(position)
            if name == "begin" and environment.startswith("array"):
                _, position = group(position)
        elif name == "not" and latex[position:].lstrip().startswith("="):
            printed("≠")
            position = latex.index("=", position) + 1
        elif name in SETTINGS:
            for _ in range(SETTINGS[name]):
                _, position = group(position)
        elif name not in STRUCTURE and latex[position : position + 1] == "{":
            # Unknown: what stands in its braces is most likely printed, so it is still compared.
            continue
    return out


_ARABIC_LETTER = re.compile(r"[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff]")


def layer_symbols(raw: RawPage, words: Iterable[int]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for index in words:
        word = raw.words[index]
        if word.arabic:
            continue
        for char in word.text:
            if _ARABIC_LETTER.match(char):
                continue
            index_of_root = char == "∛"
            for symbol in _fold(char):
                if symbol not in _IGNORED:
                    out.append((symbol, word.script))
            if index_of_root:
                out.append(("3", "radical_index"))
    return out


def text_symbols(text: str) -> list[tuple[str, str]]:
    """Symbols of a transcription: LaTeX inside dollars, and the digits and Latin letters printed outside them."""
    out: list[tuple[str, str]] = []
    for position, part in enumerate(text.split("$")):
        if position % 2:
            out.extend(latex_symbols(part))
        else:
            plain = re.sub(_ARABIC_LETTER, "", _fold(part))
            out.extend((c, "base") for c in plain if c not in _IGNORED)
    return out


class MathResult(BaseModel):
    element_id: str
    latex_symbols: int
    missing: dict[str, int]
    """In the text layer, not in the transcription."""
    extra: dict[str, int]
    """In the transcription, not in the text layer."""
    raised_differs: dict[str, int]
    text_layer: str | None
    transcription: str
    unknown_commands: list[str] = []
    """Commands the check cannot read. What they print is not compared; the rest of the element is."""
    problem: str | None = None
    """Why the maths cannot be taken apart at all, such as a brace that does not close."""

    @property
    def symbols_agree(self) -> bool:
        return not self.missing and not self.extra


_LOOSE = set('()[]«»"*!')


_LISTS_OF_TEXT = (
    "conditions", "domain", "symbols", "exceptions", "givens", "required", "axes", "visible_relations", "footnotes",
)  # fmt: skip


def maths_of(element: Any) -> list[str]:
    """Every piece of LaTeX that the element holds, in all of its printed fields."""
    names = ("text", "reason", "result", "name", "title", "legend", "scale", "label")
    parts = [getattr(element, name, None) for name in names]
    for name in _LISTS_OF_TEXT:
        parts += getattr(element, name, [])
    parts += [cell.text for cell in getattr(element, "cells", [])]
    found = [piece for part in parts if part for piece in part.split("$")[1::2]]
    latex = getattr(element, "latex", None)
    return found + ([latex] if latex and latex not in found else [])


def _label_symbols(label: str | None) -> Counter[str]:
    try:
        return Counter(s for s, _ in text_symbols(label)) if label else Counter()
    except LatexError:
        return Counter()


class LatexProblem(BaseModel):
    element_id: str
    unknown_commands: list[str]
    broken: list[str]


def check_latex(record: PageRecord) -> list[LatexProblem]:
    """Elements whose maths uses a command outside the known table, or does not close. Needs no text layer."""
    results = []
    for element in record.elements:
        unknown: list[str] = []
        broken = []
        for latex in maths_of(element):
            unknown += [name for name in unknown_commands(latex) if name not in unknown]
            try:
                latex_symbols(latex)
            except LatexError as error:
                broken.append(str(error))
        if unknown or broken:
            results.append(LatexProblem(element_id=element.id, unknown_commands=unknown, broken=broken))
    return results


def check_maths(record: PageRecord, raw: RawPage) -> list[MathResult]:
    """One result per element that holds maths and was anchored to text-layer words."""
    results = []
    for element in record.elements:
        text = " ".join(filter(None, [element.text, getattr(element, "reason", None)]))
        if element.type == "table":
            text = " ".join(c.text for c in element.cells)
        labels = [getattr(element, name, None) for name in ("printed_label", "name", "number", "label")]
        if not element.anchor_words or "$" not in text:
            continue
        layer = layer_symbols(raw, element.anchor_words)
        unknown = [name for part in text.split("$")[1::2] for name in unknown_commands(part)]
        problem = None
        try:
            written = text_symbols(text)
        except LatexError as error:
            written, problem = [], str(error)
        a, b = Counter(s for s, _ in layer), Counter(s for s, _ in written)
        # The number or label printed on the element is stored in its own field, not in the text.
        for label in labels:
            extra_label = _label_symbols(label)
            if extra_label and not extra_label - (a - b):
                b += extra_label
        missing, extra = a - b, b - a
        # A list bullet or the bracket of «a)» belongs to the numbering, not to the maths.
        for loose in _LOOSE | {"·"}:
            if missing.get(loose, 0) in (1, 2) and loose in "()·" and any(labels[2:]):
                del missing[loose]
        raised_a = Counter(s for s, level in layer if level == "raised")
        raised_b = Counter(s for s, level in written if level == "raised")
        difference = (raised_a - raised_b) + (raised_b - raised_a)
        difference.pop("◦", None)
        results.append(
            MathResult(
                element_id=element.id,
                latex_symbols=len(written),
                missing=dict(missing),
                extra=dict(extra),
                raised_differs=dict(difference),
                text_layer=element.text_layer,
                transcription=text,
                unknown_commands=list(dict.fromkeys(unknown)),
                problem=problem,
            )
        )
    return results


def skeleton(word: str) -> str:
    """Arabic letters without diacritics, tatweel or hamza seats."""
    text = unicodedata.normalize("NFKC", word)
    text = "".join(c for c in text if not unicodedata.combining(c) and c != "ـ")
    text = text.translate(str.maketrans("أإآٱىؤئی", "اااايييي")).replace("ﻻ", "لا")
    return "".join(c for c in text if "\u0621" <= c <= "\u064a")


class ArabicResult(BaseModel):
    element_id: str
    letters: int
    missing_words: list[str]
    extra_words: list[str]


def check_arabic(record: PageRecord, raw: RawPage) -> list[ArabicResult]:
    """Compare Arabic words, without diacritics, with the text layer. Word order and diacritics are not judged."""
    results = []
    for element in record.elements:
        if not element.anchor_words:
            continue
        layer = Counter(filter(None, (skeleton(raw.words[i].text) for i in element.anchor_words if raw.words[i].arabic)))
        parts = [element.text, getattr(element, "reason", None)]
        if element.type == "table":
            parts += [c.text for c in element.cells]
        text = re.sub(r"\$[^$]*\$", " ", " ".join(filter(None, parts)))
        written = Counter(filter(None, (skeleton(w) for w in re.split(r"[^\u0600-\u06ff]+|[،؛؟]", text))))
        if not layer and not written:
            continue
        labels: Counter[str] = Counter()
        for name in ("printed_label", "name", "title"):
            value = getattr(element, name, None)
            if value:
                plain = re.sub(r"\$[^$]*\$", " ", value)
                labels += Counter(filter(None, (skeleton(w) for w in re.split(r"[^\u0600-\u06ff]+", plain))))
        written += labels & (layer - written)
        missing, extra = _merge_split_words(layer - written, written - layer)
        results.append(
            ArabicResult(
                element_id=element.id,
                letters=sum(len(w) * n for w, n in layer.items()),
                missing_words=missing,
                extra_words=extra,
            )
        )
    return results


def _merge_split_words(missing: Counter[str], extra: Counter[str]) -> tuple[list[str], list[str]]:
    """Two words glued or one word split in the text layer is a spacing matter, not a letter that differs."""
    a, b = "".join(sorted("".join(missing.elements()))), "".join(sorted("".join(extra.elements())))
    if a == b:
        return [], []
    return sorted(missing.elements()), sorted(extra.elements())


class Coverage(BaseModel):
    words: float
    uncovered_words: list[str]


def _inside(point: tuple[float, float], box: Box, slack: float = 0.002) -> bool:
    return box[0] - slack <= point[0] <= box[2] + slack and box[1] - slack <= point[1] <= box[3] + slack


def is_furniture_word(raw: RawPage, index: int) -> bool:
    """The page number, and the running header printed inside the top band."""
    return index == raw.printed_page_number_word or raw.words[index].bbox[3] <= 0.066 or raw.words[index].bbox[1] >= 0.93


def coverage(record: PageRecord, raw: RawPage) -> Coverage:
    boxes = [e.bbox for e in record.elements]
    anchored = {w for e in record.elements for w in e.anchor_words}
    words = [w for w in raw.words if w.index in anchored or not is_furniture_word(raw, w.index)]
    centres = {w.index: ((w.bbox[0] + w.bbox[2]) / 2, (w.bbox[1] + w.bbox[3]) / 2) for w in words}
    missed = [w for w in words if not any(_inside(centres[w.index], b) for b in boxes)]
    return Coverage(
        words=1 - len(missed) / len(words) if words else 1.0,
        uncovered_words=[w.text for w in missed],
    )


def ink_coverage(record: PageRecord, image: Any, grid: int = 150) -> tuple[float, list[tuple[int, int]]]:
    """Share of the page's dark ink that lies inside some element, on a grid. ``image`` is a PIL image of the page.

    This is the drawing-area check: it also sees text drawn as outlines, which the text layer does not hold. Header and
    footer bands are left out. Pale backgrounds are not ink.
    """
    small = image.convert("L")
    width, height = small.size
    dark = small.point(lambda v: 255 if v < 150 else 0)
    cells = dark.resize((grid, grid * height // width), 4)  # 4: box filter, the mean of each cell
    rows = cells.size[1]
    total = inside = 0
    missed: list[tuple[int, int]] = []
    boxes = [e.bbox for e in record.elements]
    for y in range(int(0.075 * rows), int(0.93 * rows)):
        for x in range(grid):
            value = cells.getpixel((x, y))
            if value < 30:
                continue
            total += value
            if any(_inside(((x + 0.5) / grid, (y + 0.5) / rows), b, 0.006) for b in boxes):
                inside += value
            else:
                missed.append((round(1000 * x / grid), round(1000 * y / rows)))
    return (inside / total if total else 1.0), missed


def anchor_overlap(record: PageRecord, raw: RawPage) -> dict[str, float]:
    """Share of each element's own anchored word area that lies inside its box."""
    result = {}
    for element in record.elements:
        total = inside = 0.0
        for index in element.anchor_words:
            x0, y0, x1, y1 = raw.words[index].bbox
            area = (x1 - x0) * (y1 - y0)
            width = max(0.0, min(x1, element.bbox[2]) - max(x0, element.bbox[0]))
            height = max(0.0, min(y1, element.bbox[3]) - max(y0, element.bbox[1]))
            total += area
            inside += width * height
        if total:
            result[element.id] = inside / total
    return result


def foreign_words(record: PageRecord, raw: RawPage) -> dict[str, list[str]]:
    """Words that lie in an element's box but belong only to another, unrelated element. Shows boxes that spread too far."""
    owners: dict[int, set[str]] = {}
    for element in record.elements:
        for index in element.anchor_words:
            owners.setdefault(index, set()).add(element.id)
    result: dict[str, list[str]] = {}
    for element in record.elements:
        for index, ids in owners.items():
            if any(i == element.id or i.startswith(element.id + ".") or element.id.startswith(i + ".") for i in ids):
                continue
            x0, y0, x1, y1 = raw.words[index].bbox
            if _inside(((x0 + x1) / 2, (y0 + y1) / 2), element.bbox, 0.0):
                result.setdefault(element.id, []).append(raw.words[index].text)
    return result
