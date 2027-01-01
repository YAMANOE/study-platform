"""Words of a verse or a hadith typed in what is loaded: a student sees those in the page's own picture only (D258).

Looked at in every string: four words of the Quran in a row, letters and signs only its script uses, and words between
﴿ ﴾. In an element its reader marked, also words typed in place of the placeholder or beside it. A short quotation or a
hadith that nobody marked is not found.
"""

import re
from collections.abc import Iterator
from typing import Any

from ..s10_assistant.scripture import verse_spans

MARKED = re.compile(r"\[(?:QURAN|HADITH|ATHAR)\]|(?:قرآن|حديث|أثر)\s*:")
SHOWN_ALONE = re.compile(r"\[(?:QURAN|HADITH|ATHAR)\]")
"""The mark of an element that is the wording itself. The other marks also stand on a sentence that holds some."""
PLACEHOLDER = re.compile(r"\[(?:نص|كلمة|كلمات) [^\]]*\]")
SCRIPT = re.compile("[\u0671\u06dd\u06d6-\u06dc\u06de-\u06e8]")
PROPHET_QUOTED = re.compile("ﷺ[^.]*«[^»\\[]+»")
IN_BRACKETS = re.compile("\ufd3f([^\ufd3e]*)\ufd3e")
REFERENCE = re.compile(r"\([^)]*\)")
WORD = re.compile("[\u0621-\u064a\ufb50-\ufd3d\ufd40-\ufdff\ufe70-\ufefc\ue000-\uf8ff]")
GREETING = re.compile(r"الحمد لله ربّ? العالمين(?=\s*،?\s*والصلاة)")
"""How every preface opens. It is a greeting there, and no quotation."""
NOT_SHOWN = ("unresolved", "id", "parent_id")
LAYER = "text_layer"
"""The PDF's own text. Once the wording is taken out, its quotation marks stand around other words."""


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        for one in value.values() if isinstance(value, dict) else value:
            yield from _strings(one)


def typed_in(value: Any) -> str | None:
    """Why some string in the value may not be stored, or nothing."""
    for raw in _strings(value):
        text = GREETING.sub("", raw)
        if verse_spans(text):
            return "words of a verse"
        if SCRIPT.search(text):
            return "the script of the Quran"
        if any(WORD.search(PLACEHOLDER.sub("", inside)) for inside in IN_BRACKETS.findall(text)):
            return "words between the brackets of a verse"

    return None


def typed_in_element(element: dict[str, Any]) -> str | None:
    """The same for one element of a page record, whose reader may have marked it."""
    shown = {name: value for name, value in element.items() if name not in NOT_SHOWN}
    why = typed_in(shown)
    if why is None and any(map(PROPHET_QUOTED.search, _strings({**shown, LAYER: None}))):
        return "a quotation after the name of the Prophet"
    note, text = element.get("unresolved") or "", element.get("text") or ""
    if why is None and MARKED.search(note) and text:
        if not PLACEHOLDER.search(text):
            return "marked as scripture, and its words are typed"
        if SHOWN_ALONE.search(note) and WORD.search(REFERENCE.sub("", PLACEHOLDER.sub("", text))):
            return "marked as scripture, and has words beside the placeholder"

    return why
