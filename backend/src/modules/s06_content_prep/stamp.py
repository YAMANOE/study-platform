"""Take the ministry's draft stamp off a page before its picture is drawn.

Some book files carry «قيد الإعداد والمراجعة» in large grey slanted letters across every page. The words of the stamp
are already left out of the raw page (``RawPage.watermark``); this does the same for the picture, so the student sees
the page clean. Only the stamp goes: an object is taken off when it holds nothing but large slanted text that spells
one of the known stamps. The file itself is never changed.
"""

import ctypes
import math
import unicodedata
from collections.abc import Iterable
from typing import Any

STAMPS = ("قيد الإعداد والمراجعة", "نسخة قيد الإعداد", "نسخة قيد الإعداد والمراجعة")
"""What the ministry prints over a page that is not final. Add a new wording here when a book shows one."""
STAMP_SIZE = 60.0
"""Points. Book text is far smaller; the stamps seen are 81 to 110."""
_SLANT = 0.2
_TATWEEL = "\u0640"

Matrix = tuple[float, float, float, float]
_IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0)


def letters(word: str) -> str:
    """The letters of a word in a fixed order, so that it is known however the file orders its glyphs."""
    plain = unicodedata.normalize("NFKC", word)
    return "".join(sorted(c for c in plain if c.isalpha() and c != _TATWEEL))


_KNOWN = [frozenset(letters(word) for word in stamp.split()) for stamp in STAMPS]


def spells_stamp(pieces: Iterable[str]) -> bool:
    """Every word in the pieces is a word of one known stamp, and every word of that stamp is there.

    The files split a stamp into words, give a word to two objects, keep the letters in drawing order, and print the
    stamp twice on some pages. So the words are compared as sets, each by its letters.
    """
    seen = frozenset(letters(word) for piece in pieces for word in piece.split())
    return bool(seen) and seen in _KNOWN


def is_stamp_writing(size: float, across: float, up: float) -> bool:
    """Large and slanted. ``across`` and ``up`` are the direction the writing runs in."""
    length = math.hypot(across, up)
    return size >= STAMP_SIZE and length > 0 and min(abs(across), abs(up)) / length > _SLANT


def drop_stamp(page: Any) -> int:
    """Take the stamp objects off an open pypdfium2 page, in memory only. Returns how many were taken off."""
    import pypdfium2.raw as pdfium_c  # noqa: PLC0415

    text_page = page.get_textpage()
    try:
        found = [o for o in page.get_objects(max_depth=1) if _is_stamp(pdfium_c, o.raw, text_page.raw)]
    finally:
        text_page.close()
    for stamp in found:
        page.remove_obj(stamp)
    return len(found)


def _is_stamp(pdfium_c: Any, raw: Any, text_page: Any) -> bool:
    """The object holds text only, all of it large and slanted, and together it spells a stamp."""
    pieces: list[str] = []
    return _gather(pdfium_c, raw, text_page, _IDENTITY, pieces) and spells_stamp(pieces)


def _gather(pdfium_c: Any, raw: Any, text_page: Any, outer: Matrix, pieces: list[str]) -> bool:
    """Collect the text of an object and of what is inside it. False as soon as something is not stamp writing."""
    kind = pdfium_c.FPDFPageObj_GetType(raw)
    own = pdfium_c.FS_MATRIX()
    pdfium_c.FPDFPageObj_GetMatrix(raw, ctypes.byref(own))
    matrix = _through((own.a, own.b, own.c, own.d), outer)
    if kind == pdfium_c.FPDF_PAGEOBJ_TEXT:
        text = _text(pdfium_c, raw, text_page)
        if not text.strip():
            return True
        size = ctypes.c_float()
        pdfium_c.FPDFTextObj_GetFontSize(raw, ctypes.byref(size))
        pieces.append(text)
        return is_stamp_writing(size.value * math.hypot(matrix[0], matrix[1]), matrix[0], matrix[1])
    if kind != pdfium_c.FPDF_PAGEOBJ_FORM:
        return False
    return all(
        _gather(pdfium_c, pdfium_c.FPDFFormObj_GetObject(raw, i), text_page, matrix, pieces)
        for i in range(pdfium_c.FPDFFormObj_CountObjects(raw))
    )


def _through(inner: Matrix, outer: Matrix) -> Matrix:
    a, b, c, d = inner
    oa, ob, oc, od = outer
    return (a * oa + b * oc, a * ob + b * od, c * oa + d * oc, c * ob + d * od)


def _text(pdfium_c: Any, raw: Any, text_page: Any) -> str:
    size = pdfium_c.FPDFTextObj_GetText(raw, text_page, None, 0)
    if size <= 2:  # noqa: PLR2004
        return ""
    buffer = (ctypes.c_ushort * (size // 2))()
    pdfium_c.FPDFTextObj_GetText(raw, text_page, buffer, size)
    return "".join(chr(unit) for unit in buffer[: size // 2 - 1])
