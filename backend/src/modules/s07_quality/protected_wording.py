"""Finding words of a verse or a hadith in a question, so that they are never stored (D258).

They are recognised by one-way digests, never by stored wording. The whole Quran's are S10's. Those of the passages our
books quote are made outside the repository and stay there; ``docs/scripture-digests.md`` says how. A page record that
still holds marked wording can be compared with as well: its words are turned into digests while it is read.
"""

import json
import re
from collections.abc import Iterable, Iterator, Sequence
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


def page_digests(place: str, text: str, count: int) -> Iterator[bytes]:
    """Each ``count`` words of the text in a row, tied to one page (``BOOK/p010``). Prefixes and suffixes do not count."""
    words = [stem(word) for word in map(letters, ARABIC_WORD.findall(text)) if word]

    return (digest((place, *row)) for row in _in_a_row(words, count))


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
        self.digests = len(self._runs) + len(self._windows) + len(self._on_page)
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

    def in_any(self, texts: Iterable[str]) -> bool:
        return any(map(self._holds, texts))

    def may_quote_page(self, texts: Sequence[str], places: Iterable[str]) -> bool:
        """Whether two words in a row, or one word alone in quotation marks or as an option, stand in a verse or a hadith
        printed on these pages. Ordinary words do too, so a reader who looked may say that it is none."""
        alone = [one for text in texts for one in (text, *("".join(quoted) for quoted in QUOTED.findall(text)))]
        alone = [one for one in alone if len(ARABIC_WORD.findall(one)) == 1]

        return any(
            not self._on_page.isdisjoint(page_digests(place, text, count))
            for place in places
            for count, kept in ((2, texts), (1, alone))
            for text in kept
        )
