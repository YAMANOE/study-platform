"""Finding words of a verse or a hadith in a question, so that they are never stored (D258).

They are recognised by one-way digests, never by stored wording. The whole Quran's are S10's. Those of the passages our
books quote are made outside the repository and stay there; ``docs/scripture-digests.md`` says how. A page record that
still holds marked wording can be compared with as well: its words are turned into digests while it is read.
"""

import json
import re
from collections.abc import Iterable, Iterator, Sequence
from enum import IntEnum
from itertools import permutations
from pathlib import Path

from ..s10_assistant.arabic import letters, stem
from ..s10_assistant.scripture import ARABIC_WORD, DIGEST_BYTES, WINDOW, digest, verse_spans

MARKED = re.compile(r"\[(QURAN|HADITH|ATHAR)\]")
"""The element is the wording. ``[CONTAINS]`` marks the prose above it, whose own words may be quoted."""
MARKED_BEFORE = re.compile(r"(?:^|\| )(?:\d+ )?(?:قرآن|حديث|أثر):")
"""How the first Arabic records said it, of the whole paragraph: the wording is what stands in its quotation marks."""
QUOTED = re.compile("«([^»]*)»|\ufd3f([^\ufd3e]*)\ufd3e")
PLACEHOLDER = re.compile(r"\[(?:نص|كلمة|كلمات) [^\]]*\]")
"""What a record says in place of the wording."""
SCRIPT = re.compile("[\ufd3e\ufd3f\u06dd\u0671\u06d6-\u06dc\u06de-\u06e8]")
"""The ornate brackets, the end of a verse, and letters and signs that only the Quran's script uses."""
CHECKER_FOUND = re.compile(r"كلم(?:ة|تان|تين|ات)\s+متتالي\w*")
"""How a checker's note says that a question repeats words of a verse in a row."""
RUN = 3
"""Words in a row that count as a quotation. Two are common in ordinary prose, and are left to the checker."""
RUN_FILES = ("quran_runs3.bin", "hadith_runs3.bin", "athar_runs3.bin")
WINDOW_FILES = ("hadith_layer_windows4.bin",)
"""From the PDF's own text layer, which loses letters. Three words of it match ordinary prose, so four are asked for."""
PAGE_FILE = "page_words.bin"
"""What is printed on each page, a word and two in a row, each with its page before it."""
GLOSSARY_FILE = "glossary_words.bin"
"""The words of the page's verses that its glossary prints again in ordinary type, each with its page before it. They are the
verse's wording all the same, so one is enough, wherever it stands."""
VERSE_ONLY_FILE = "verse_only_words.bin"
"""The content words that stand in a page's verses or hadiths and nowhere in the book's own prose of that lesson, as
``word_digests``. One of them anywhere in a question is looked at by the checker."""
ENDINGS = ("كم", "كن", "نا", "وا", "هن", "ت", "ك")
PIECES = 3
"""So many different pieces of what one page prints are the passage itself, cut up."""


class Overlap(IntEnum):
    """What a question shares with the verses and hadiths printed on a page."""

    NONE = 0
    WORDS = 1
    """One or two pieces of one or two words. Everyday words do that too, so a checker who looked may say it is no quotation."""
    PASSAGE = 2
    """More than chance explains. Nobody's file clears it."""


_NOT_LETTERS = re.compile(r"[^\u0621-\u064a\s]")
_LETTERS = str.maketrans({**dict.fromkeys("اأإآءٱـ"), "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه"})


def _words(text: str) -> list[str]:
    """Without what the two ways of writing differ in: diacritics, alif, hamza, and a joined «و» or «ف»."""
    bare = (_NOT_LETTERS.sub("", word).translate(_LETTERS) for word in text.replace("\u0670", "").split())

    return [word[1:] if len(word) > 2 and word[0] in "وف" else word for word in bare if word]


def _in_a_row(words: list[str], count: int) -> Iterator[tuple[str, ...]]:
    return zip(*(words[start:] for start in range(count)), strict=False)


def _runs(words: list[str]) -> Iterator[tuple[str, ...]]:
    return _in_a_row(words, RUN)


def _windows(text: str) -> Iterator[tuple[str, ...]]:
    """As S10 makes its windows."""
    return _in_a_row([word for word in map(letters, ARABIC_WORD.findall(text)) if word], WINDOW)


def _stems(text: str) -> tuple[str, ...]:
    return tuple(stem(word) for word in map(letters, ARABIC_WORD.findall(text)) if word)


def word_digests(place: str, text: str) -> Iterator[bytes]:
    """Each word of the text, tied to one page, as its stem and as what is left when its ending is cut first."""
    for word in map(letters, ARABIC_WORD.findall(text)):
        if word:
            ending = next((one for one in ENDINGS if word.endswith(one) and len(word) - len(one) >= 3), "")
            yield digest((place, stem(word)))
            yield digest((place, "without its ending", stem(word.removesuffix(ending))))


def page_digests(place: str, text: str, count: int) -> Iterator[bytes]:
    """Each ``count`` words of the text in a row, tied to one page (``BOOK/p010``). Prefixes and suffixes do not count."""
    return (digest((place, *row)) for row in _in_a_row(list(_stems(text)), count))


def _parts(texts: Iterable[str]) -> list[str]:
    """The fields of a question, and what stands in quotation marks inside them."""
    return [part for text in texts for part in (text, *("".join(quoted) for quoted in QUOTED.findall(text))) if part]


def _joined(texts: Iterable[str]) -> Iterator[str]:
    """The end of each part with the start of each other: where a passage cut in two would meet again."""
    words = {tuple(ARABIC_WORD.findall(part)) for part in _parts(texts)}

    return (" ".join((*one[1 - WINDOW :], *other[: WINDOW - 1])) for one, other in permutations(words, 2))


def _passages(element: dict[str, str | None]) -> list[str]:
    """The wording an element of a page record still holds."""
    note, text = element.get("unresolved") or "", element["text"] or ""
    if MARKED.search(note):
        held = [text]
    elif MARKED_BEFORE.search(note):
        held = ["".join(quoted) for quoted in QUOTED.findall(text)]
    else:
        return []

    return [part for one in held for part in PLACEHOLDER.split(one) if part.strip()]


def _read(directory: Path, names: Sequence[str]) -> set[bytes]:
    found: set[bytes] = set()
    for name in names:
        content = (directory / name).read_bytes()
        if len(content) % DIGEST_BYTES:
            raise ValueError(f"{name} is not a file of digests")
        found |= {content[at : at + DIGEST_BYTES] for at in range(0, len(content), DIGEST_BYTES)}

    return found


class ProtectedWording:
    def __init__(self, passages: Iterable[str] = (), digests: Path | None = None) -> None:
        """
        Raises:
            OSError, ValueError: A file of digests is missing or is not one.
        """
        kept = [list(_runs(_words(passage))) for passage in passages]
        self._runs = _read(digests, RUN_FILES) if digests is not None else set()
        self._windows = _read(digests, WINDOW_FILES) if digests is not None else set()
        self._on_page = _read(digests, [PAGE_FILE]) if digests is not None else set()
        self._in_glossary = _read(digests, [GLOSSARY_FILE]) if digests is not None else set()
        self._verse_only = _read(digests, [VERSE_ONLY_FILE]) if digests is not None else set()
        self.digests = (
            len(self._runs) + len(self._windows) + len(self._on_page) + len(self._in_glossary) + len(self._verse_only)
        )
        self.passages = len(kept)
        self._runs |= {digest(run) for runs in kept for run in runs}

    @classmethod
    def from_files(cls, digests: Path | None, records: Path | None) -> "ProtectedWording":
        """A verse is a verse in any subject, so the records of every book are read.

        Raises:
            OSError, ValueError, KeyError: A file is missing or cannot be read.
        """
        pages = sorted(records.glob("*-p*.json")) if records is not None else []
        elements = (element for page in pages for element in json.loads(page.read_bytes())["elements"])

        return cls((passage for element in elements for passage in _passages(element)), digests)

    def _holds(self, text: str) -> bool:
        return (
            SCRIPT.search(text) is not None
            or any(digest(run) in self._runs for run in _runs(_words(text)))
            or any(digest(window) in self._windows for window in _windows(text))
            or bool(verse_spans(text))
        )

    def in_any(self, texts: Sequence[str]) -> bool:
        """Whether one of the texts holds a run of words of a verse or a hadith."""
        return any(map(self._holds, texts))

    def across(self, texts: Sequence[str]) -> bool:
        """Whether such a run goes from the end of one text to the start of another: a passage cut in two, or chance."""
        return any(map(self._holds, _joined(texts)))

    def overlap(self, texts: Sequence[str], places: Iterable[str]) -> Overlap:
        """What the fields of a question, taken together, repeat of the verses and hadiths printed on these pages."""
        parts = {words for part in _parts(texts) if (words := _stems(part))}

        whole = " ".join(texts)

        return max((self._overlap_with(parts, whole, place) for place in places), default=Overlap.NONE)

    def _overlap_with(self, parts: set[tuple[str, ...]], whole: str, place: str) -> Overlap:
        def printed(*words: str) -> bool:
            return digest((place, *words)) in self._on_page

        rows = (row for words in parts for count in (1, 2) for row in _in_a_row(list(words), count))
        if any(digest((place, *row)) in self._in_glossary for row in rows):
            return Overlap.PASSAGE

        pieces: set[tuple[str, ...]] = {words for words in parts if len(words) == 1 and printed(*words)}
        """One word counts when it is the whole option or stands in quotation marks; in a sentence, two in a row do."""
        for words in parts:
            start = 0
            for at in range(1, len(words) + 1):
                if at == len(words) or not printed(*words[at - 1 : at + 1]):
                    if at - start > 1:
                        pieces.add(words[start:at])
                    start = at
        pieces -= {(word,) for piece in pieces if len(piece) > 1 for word in piece}
        if (
            len(pieces) >= PIECES
            or any(len(piece) >= RUN for piece in pieces)
            or any(printed(one[-1], other[0]) for one, other in permutations(pieces, 2))
        ):
            return Overlap.PASSAGE

        borrowed = bool(pieces) or not self._verse_only.isdisjoint(word_digests(place, whole))

        return Overlap.WORDS if borrowed else Overlap.NONE
