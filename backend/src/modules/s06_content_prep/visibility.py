"""Which glyphs of a PDF page a reader of the page cannot see, and why.

``pdfplumber`` reports every glyph the file holds and ignores clip paths, render modes and transparency. A figure cut
out of another book keeps the whole page it was cut from, so a sheet can carry thousands of words that are not printed.
PDFium knows each glyph's text object, so it is asked:

- ``clipped``: outside the clip path that is in force where the glyph is drawn (what the five books actually use);
- ``outside_page``: outside the sheet;
- ``invisible_mode``: text render mode 3 or 7; ``transparent``: fill (or stroke) without opacity; ``zero_size``;
- ``no_ink``: the finished picture is one flat colour where the glyph stands: white on white, or covered by a plain shape.

A clip path is taken as the rectangle around it, so a glyph in the cut-off corner of a round clip counts as visible. A
glyph covered by a picture or by other print is not found: something is visible there, only not this glyph.
"""

import ctypes
import math
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any

_Matrix = tuple[float, float, float, float, float, float]
_Rect = tuple[float, float, float, float]

_FILL_MODES = {0, 2, 4, 6}
_STROKE_MODES = {1, 2, 5, 6}
_INVISIBLE_MODES = {3, 7}
_MIN_SHOWN = 0.1
"""Share of a glyph's box that must lie inside the clip or the sheet for the glyph to count as visible."""
_FLAT = 6
"""Largest difference of grey levels (0 to 255) that still counts as one flat colour."""
_INK_DPI = 144
_NEAR = 0.35
"""Points between the origins that the two libraries give for one glyph."""


@dataclass(frozen=True)
class Glyph:
    x: float
    y: float
    text: str
    reason: str | None


def _intersect(a: _Rect | None, b: _Rect) -> _Rect:
    if a is None:
        return b
    return (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))


def _apply(m: _Matrix, x: float, y: float) -> tuple[float, float]:
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _compose(inner: _Matrix, outer: _Matrix) -> _Matrix:
    a, b, c, d, e, f = inner
    x, y = _apply(outer, e, f)
    return (
        outer[0] * a + outer[2] * b,
        outer[1] * a + outer[3] * b,
        outer[0] * c + outer[2] * d,
        outer[1] * c + outer[3] * d,
        x,
        y,
    )


def _address(pointer: Any) -> int:
    return ctypes.cast(pointer, ctypes.c_void_p).value or 0


def _clip_of(raw: Any, item: Any, matrix: _Matrix) -> _Rect | None:
    """The common rectangle of the item's clip paths in page space; None when nothing clips it."""
    clip = raw.FPDFPageObj_GetClipPath(item)
    if not clip:
        return None
    area: _Rect | None = None
    x, y = ctypes.c_float(), ctypes.c_float()
    for path in range(max(0, raw.FPDFClipPath_CountPaths(clip))):
        points = []
        for number in range(max(0, raw.FPDFClipPath_CountPathSegments(clip, path))):
            segment = raw.FPDFClipPath_GetPathSegment(clip, path, number)
            if segment and raw.FPDFPathSegment_GetPoint(segment, x, y):
                points.append(_apply(matrix, x.value, y.value))
        if points:
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            area = _intersect(area, (min(xs), min(ys), max(xs), max(ys)))
    return area


def _text_clips(raw: Any, page: Any) -> dict[int, tuple[Any, _Matrix, _Rect | None]]:
    """Every text object, those inside form objects included, with its way to page space and its clip rectangle."""
    result: dict[int, tuple[Any, _Matrix, _Rect | None]] = {}

    def visit(items: Iterator[Any], matrix: _Matrix, clip: _Rect | None, depth: int) -> None:
        for item in items:
            own = _clip_of(raw, item, matrix)
            area = clip if own is None else _intersect(clip, own)
            kind = raw.FPDFPageObj_GetType(item)
            if kind == raw.FPDF_PAGEOBJ_TEXT:
                result[_address(item)] = (item, matrix, area)
            elif kind == raw.FPDF_PAGEOBJ_FORM and depth < 12:
                m = raw.FS_MATRIX()
                inner = (m.a, m.b, m.c, m.d, m.e, m.f) if raw.FPDFPageObj_GetMatrix(item, m) else (1, 0, 0, 1, 0, 0)
                count = raw.FPDFFormObj_CountObjects(item)
                visit((raw.FPDFFormObj_GetObject(item, i) for i in range(count)), _compose(inner, matrix), area, depth + 1)

    top = (raw.FPDFPage_GetObject(page, i) for i in range(raw.FPDFPage_CountObjects(page)))
    visit(top, (1, 0, 0, 1, 0, 0), None, 0)
    return result


def _shown(box: _Rect, area: _Rect) -> float:
    """Share of the box inside the area. A box without area counts by its centre."""
    width, height = box[2] - box[0], box[3] - box[1]
    if width <= 0.01 or height <= 0.01:
        x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return float(area[0] <= x <= area[2] and area[1] <= y <= area[3])
    inside = _intersect(box, area)
    return max(0.0, inside[2] - inside[0]) * max(0.0, inside[3] - inside[1]) / (width * height)


def _opaque(raw: Any, item: Any, mode: int) -> bool:
    red, green, blue, alpha = (ctypes.c_uint() for _ in range(4))
    painted = []
    if mode in _FILL_MODES and raw.FPDFPageObj_GetFillColor(item, red, green, blue, alpha):
        painted.append(alpha.value)
    if mode in _STROKE_MODES and raw.FPDFPageObj_GetStrokeColor(item, red, green, blue, alpha):
        painted.append(alpha.value)
    return not painted or max(painted) > 5


def _font_name(raw: Any, item: Any) -> str:
    font = raw.FPDFTextObj_GetFont(item)
    if not font:
        return ""
    buffer = ctypes.create_string_buffer(256)
    raw.FPDFFont_GetBaseFontName(font, buffer, 256)
    return buffer.value.decode("utf-8", "replace").split("+")[-1]


def _text_boxes(
    raw: Any, clips: dict[int, tuple[Any, _Matrix, _Rect | None]], sheet: _Rect
) -> list[tuple[_Rect, str, str | None]]:
    """Box and font of every text object, and why the whole object is hidden, if it is."""
    result: list[tuple[_Rect, str, str | None]] = []
    a, b, c, d = (ctypes.c_float() for _ in range(4))
    for item, matrix, clip in clips.values():
        if not raw.FPDFPageObj_GetBounds(item, a, b, c, d):
            continue
        corners = [_apply(matrix, x, y) for x in (a.value, c.value) for y in (b.value, d.value)]
        xs, ys = [p[0] for p in corners], [p[1] for p in corners]
        box = (min(xs), min(ys), max(xs), max(ys))
        reason = "outside_page" if _shown(box, sheet) < _MIN_SHOWN else None
        if reason is None and clip is not None and _shown(box, clip) == 0:
            reason = "clipped"
        result.append((box, _font_name(raw, item), reason))
    return result


def hidden_text(document: Any, number: int) -> "HiddenText":
    """Look at sheet ``number`` (from 1) of an open ``pypdfium2.PdfDocument``."""
    import pypdfium2.raw as raw  # noqa: PLC0415

    page = document[number - 1]
    text_page = page.get_textpage()
    try:
        left, bottom, right, top = page.get_mediabox()
        crop = page.get_cropbox()
        sheet = _intersect((left, bottom, right, top), crop)
        clips = _text_clips(raw, page.raw)
        scale = _INK_DPI / 72
        # A turned page has another picture space; there the ink is not judged.
        picture = page.render(scale=scale, grayscale=True).to_pil() if not page.get_rotation() else None
        found: list[tuple[Glyph, int, bool, bool]] = []
        x, y = ctypes.c_double(), ctypes.c_double()
        a, b, c, d = (ctypes.c_double() for _ in range(4))
        for index in range(raw.FPDFText_CountChars(text_page.raw)):
            item = raw.FPDFText_GetTextObject(text_page.raw, index)
            if not item or raw.FPDFText_IsGenerated(text_page.raw, index) == 1:
                continue
            text = chr(raw.FPDFText_GetUnicode(text_page.raw, index) or 0xFFFD)
            if text.isspace():
                continue
            raw.FPDFText_GetCharOrigin(text_page.raw, index, x, y)
            raw.FPDFText_GetCharBox(text_page.raw, index, a, b, c, d)  # left, right, bottom, top
            box = (a.value, c.value, b.value, d.value)
            m = raw.FS_MATRIX()
            stretch = math.hypot(m.c, m.d) if raw.FPDFText_GetMatrix(text_page.raw, index, m) else 1.0
            clip = clips[_address(item)][2] if _address(item) in clips else None
            reason = _reason(raw, item, box, clip, sheet)
            judged = reason is None and picture is not None and box[2] - box[0] > 0.01 and box[3] - box[1] > 0.01
            # PDFium's box of an Arabic letter that shares its glyph with a vowel can miss the ink. So one letter is only
            # called unseen when a wider area is flat too, or when every letter of its text object is flat.
            em = stretch * float(raw.FPDFText_GetFontSize(text_page.raw, index))
            wide = (
                min(box[0], x.value),
                min(box[1], y.value - 0.2 * em),
                max(box[2], x.value + 0.3 * em),
                max(box[3], y.value + 0.6 * em),
            )
            flat = judged and _is_flat(picture, box, sheet, scale)
            found.append(
                (Glyph(x.value, y.value, text, reason), _address(item), flat, flat and _is_flat(picture, wide, sheet, scale))
            )
        letters: dict[int, list[bool]] = {}
        for _, owner, flat, _ in found:
            letters.setdefault(owner, []).append(flat)
        glyphs = [
            replace(glyph, reason="no_ink") if wide_flat or (len(letters[owner]) > 2 and all(letters[owner])) else glyph
            for glyph, owner, _, wide_flat in found
        ]
        return HiddenText(glyphs, _text_boxes(raw, clips, sheet))
    finally:
        text_page.close()
        page.close()


def _reason(raw: Any, item: Any, box: _Rect, clip: _Rect | None, sheet: _Rect) -> str | None:
    """Why the file itself says that the glyph is not shown."""
    if _shown(box, sheet) < _MIN_SHOWN:
        return "outside_page"
    if clip is not None and _shown(box, clip) < _MIN_SHOWN:
        return "clipped"
    mode = raw.FPDFTextObj_GetTextRenderMode(item)
    if mode in _INVISIBLE_MODES:
        return "invisible_mode"
    size = ctypes.c_float()
    if raw.FPDFTextObj_GetFontSize(item, size) and size.value == 0:
        return "zero_size"
    return None if _opaque(raw, item, mode) else "transparent"


def _is_flat(picture: Any, box: _Rect, sheet: _Rect, scale: float) -> bool:
    """Whether the finished picture of the page shows one colour in the box."""
    spot = (
        max(0, int((box[0] - sheet[0]) * scale) - 1),
        max(0, int((sheet[3] - box[3]) * scale) - 1),
        min(picture.width, int((box[2] - sheet[0]) * scale) + 2),
        min(picture.height, int((sheet[3] - box[1]) * scale) + 2),
    )
    if spot[0] >= spot[2] or spot[1] >= spot[3]:
        return False
    low, high = picture.crop(spot).getextrema()
    return bool(high - low <= _FLAT)


class HiddenText:
    """Answers for a glyph reported by ``pdfplumber`` whether, and why, it cannot be seen."""

    def __init__(self, glyphs: list[Glyph], boxes: list[tuple[_Rect, str, str | None]]) -> None:
        self._cells: dict[tuple[int, int], list[Glyph]] = {}
        for glyph in glyphs:
            self._cells.setdefault((round(glyph.x), round(glyph.y)), []).append(glyph)
        self._boxes = boxes

    def reason(self, char: dict[str, Any]) -> str | None:
        """None for a visible glyph. When the two libraries disagree about a glyph, it counts as visible."""
        matrix = char.get("matrix")
        if matrix is None:
            return None
        x, y = float(matrix[4]), float(matrix[5])
        near = [
            glyph
            for column in (-2, -1, 0, 1, 2)
            for row in (-1, 0, 1)
            for glyph in self._cells.get((round(x) + column, round(y) + row), ())
            if abs(glyph.y - y) <= _NEAR
        ]
        here = [glyph for glyph in near if abs(glyph.x - x) <= _NEAR]
        same = [glyph for glyph in here if glyph.text in char["text"]] or here
        same = same or [glyph for glyph in near if abs(glyph.x - x) <= 1.5 and glyph.text in char["text"]]
        if same:
            return None if any(glyph.reason is None for glyph in same) else same[0].reason
        # PDFium leaves out glyphs without a letter («(cid:31)»): judge them by the text objects that stand there.
        size = float(char["size"])
        spot = (x + 0.25 * size, y + 0.2 * size)
        font = str(char["fontname"]).split("+")[-1]
        reasons = [
            reason
            for box, name, reason in self._boxes
            if name == font and box[0] - 1 <= spot[0] <= box[2] + 1 and box[1] - 2 <= spot[1] <= box[3] + 2
        ]
        return reasons[0] if reasons and all(reasons) else None
