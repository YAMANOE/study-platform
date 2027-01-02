"""A verse or a hadith is shown from the page's own picture and never typed (docs/plan/31-Validation.md, D258).

So its words are taken out of what the model reads, a request for them is answered with the page, and an answer that
holds some is stopped. A verse is recognised by any four words in a row, from one-way digests of the text: the file
beside this one holds no verse. A hadith has no such list; it is recognised by the way it is quoted.
"""

import hashlib
import re
from bisect import bisect_left
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import Path

from .arabic import letters, readings

WINDOW = 4
DIGEST_BYTES = 5
DIGESTS = Path(__file__).with_name("quran_windows.bin")
PLACEHOLDER = "[نصّ ديني يُقرأ من صورة الصفحة]"

Spans = list[tuple[int, int]]
"""Where in a text, from and up to."""

ARABIC_WORD = re.compile("[\u0621-\u064a\u0610-\u061a\u064b-\u065f\u0670\u0671\u06d6-\u06ed]+")

BRACKETED = re.compile("\ufd3f[^\ufd3e]*(?:\ufd3e|$)|\ufd3e[^\ufd3f]*(?:\ufd3f|$)")
_MARK = "[\u0610-\u061a\u064b-\u065f\u0670\u0640]*"


def _loose(words: str) -> str:
    """A pattern that finds the words whatever marks are on them."""
    return r"\s+".join(
        "".join(f"[أإآاٱ]{_MARK}" if letter == "ا" else f"{letter}{_MARK}" for letter in word) for word in words.split()
    )


_SAID = "|".join(
    _loose(words)
    for words in ("قال تعالى", "قوله تعالى", "يقول تعالى", "قال الله", "يقول الله", "قال رسول الله", "قال الرسول", "قال النبي",
                  "يقول النبي", "يقول الرسول", "قوله صلى الله عليه وسلم", "عن النبي قال")
)  # fmt: skip
SAID = re.compile(rf"(?:{_SAID})[^:«\"\n.]{{0,40}}[:«\"][^\n.]*(?:\.|$)?")
PROPHET = re.compile(rf"ﷺ|{_loose('صلى الله عليه')}|{_loose('رسول الله')}|{_loose('حديث شريف')}|{_loose('الحديث الشريف')}")
QUOTED = re.compile(r"«[^»]*(?:»|$)|\"[^\"]*(?:\"|$)|“[^”]*(?:”|$)")

_THING = r"(?:ال)?(?:ايه|ايات|سوره|قران|قراني|حديث نبوي|احاديث|بسمله|حديث (?:ال)?شريف|حديث (?:ال)?نبوي|حديث الرسول|حديث النبي)"
_WANTS = r"(?:اكتب|اعط|عطي|هات|قول|قل|سمع|كمل|اكمل|اذكر|نص|انسخ|ذكرني|شو|ما هي|ما هو|بدي|اتل|اقرا|حفظ|write|quote|recite)"
ASKED = re.compile(rf"{_WANTS}\w*\b.*\b{_THING}|{_THING}\b.*\b{_WANTS}|(?:verse|hadith|surah|quran)", re.DOTALL)
"""Over ``letters(text)``. «الحديث» alone is also «modern», so a hadith is named with its adjective or its speaker."""


@lru_cache(maxsize=1)
def _digests() -> bytes:
    return DIGESTS.read_bytes()


def digest(words: Sequence[str]) -> bytes:
    return hashlib.blake2b(" ".join(words).encode(), digest_size=DIGEST_BYTES).digest()


def _is_known(words: list[str]) -> bool:
    kept, wanted = _digests(), digest(words)

    def at(place: int) -> bytes:
        return kept[place * DIGEST_BYTES : (place + 1) * DIGEST_BYTES]

    return at(bisect_left(range(len(kept) // DIGEST_BYTES), wanted, key=at)) == wanted


def _merged(spans: Spans) -> Spans:
    merged: Spans = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))

    return merged


def _in_readings(text: str, search: Callable[[str], Spans]) -> Spans:
    """What a search finds in the text, however its letters are written, as places in the text itself."""
    spans = ((at, *one) for plain, at in readings(text) for one in search(plain))

    return _merged([(at[start], at[end - 1] + 1) for at, start, end in spans])


def verse_spans(text: str) -> Spans:
    """Where the text holds four or more words of the Quran in a row."""
    return _in_readings(text, _verses)


def _verses(text: str) -> Spans:
    words = [(letters(found.group()), found.start(), found.end()) for found in ARABIC_WORD.finditer(text)]
    words = [word for word in words if word[0]]
    windows = (words[at : at + WINDOW] for at in range(len(words) - WINDOW + 1))

    return [(window[0][1], window[-1][2]) for window in windows if _is_known([word for word, _, _ in window])]


def spans_of(text: str) -> Spans:
    """Where the text holds the words of a verse or of a quoted hadith."""
    return _in_readings(text, _quotations)


def _quotations(text: str) -> Spans:
    spans = [match.span() for match in BRACKETED.finditer(text)]
    spans += [match.span() for match in SAID.finditer(text)]
    if PROPHET.search(text):
        spans += [match.span() for match in QUOTED.finditer(text) if len(match.group().split()) >= WINDOW]

    return spans + _verses(text)


def withhold(text: str) -> tuple[str, bool]:
    """The text with those words taken out, and whether there were any."""
    spans = spans_of(text)
    for start, end in reversed(spans):
        text = f"{text[:start]}{PLACEHOLDER}{text[end:]}"

    return text, bool(spans)


def has_scripture(text: str) -> bool:
    return bool(spans_of(text))


def asks_for_scripture(text: str) -> bool:
    """Whether the student wants the words of a verse or a hadith written out."""
    return ASKED.search(letters(text)) is not None
