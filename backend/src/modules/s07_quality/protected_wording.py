"""Finding words of a verse or a hadith in a question, so that they are never stored (D258).

The words to look for come from page records on disk, whose reader marked them. They are held in memory while a set is
read, and written nowhere. A book whose records do not carry the words cannot be compared: then only the marks of the
Quran's script and the checker's own finding are left.
"""

import json
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

MARKED = re.compile(r"\[(QURAN|HADITH|ATHAR)\]")
SCRIPT = re.compile("[\ufd3e\ufd3f\u06dd\u0671\u06d6-\u06dc\u06de-\u06e8]")
"""The ornate brackets, the end of a verse, and letters and signs that only the Quran's script uses."""
CHECKER_FOUND = re.compile(r"كلم(?:ة|تان|تين|ات)\s+متتالي\w*")
"""How a checker's note says that a question repeats words of a verse in a row."""
RUN = 3
"""Words in a row that count as a quotation. Two are common in ordinary prose, and are left to the checker."""

_NOT_LETTERS = re.compile(r"[^\u0621-\u064a\s]")
_LETTERS = str.maketrans({**dict.fromkeys("اأإآءٱـ"), "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه"})


def _words(text: str) -> list[str]:
    """Without what the two ways of writing differ in: diacritics, alif, hamza, and a joined «و» or «ف»."""
    bare = (_NOT_LETTERS.sub("", word).translate(_LETTERS) for word in text.replace("\u0670", "").split())

    return [word[1:] if len(word) > 2 and word[0] in "وف" else word for word in bare if word]


def _runs(words: list[str]) -> Iterator[tuple[str, ...]]:
    return zip(*(words[start:] for start in range(RUN)), strict=False)


class ProtectedWording:
    def __init__(self, passages: Iterable[str]) -> None:
        kept = [_words(passage) for passage in passages]
        self.passages = len(kept)
        self._runs = {run for words in kept for run in _runs(words)}

    @classmethod
    def from_records(cls, directory: Path | None, book_ids: Iterable[str]) -> "ProtectedWording":
        """The marked passages of these books' page records.

        Raises:
            OSError, ValueError, KeyError: A record cannot be read.
        """
        if directory is None:
            return cls([])
        elements = (
            element
            for book_id in sorted(book_ids)
            for path in sorted(directory.glob(f"{book_id}-p*.json"))
            for element in json.loads(path.read_bytes())["elements"]
        )

        return cls(one["text"] for one in elements if one["text"] and MARKED.search(one.get("unresolved") or ""))

    def in_any(self, texts: Iterable[str]) -> bool:
        return any(SCRIPT.search(text) or not self._runs.isdisjoint(_runs(_words(text))) for text in texts)
