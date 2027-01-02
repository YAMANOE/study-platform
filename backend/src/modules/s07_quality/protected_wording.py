"""THE check for words of a verse, a hadith or an athar in what any loader stores (D258): book pages, solutions, hints,
generated questions and exams. What it finds is not stored.

They are recognised by one-way digests, never by stored wording. The whole Quran's are S10's. Those of the passages our
books quote are made outside the repository and stay there; ``docs/scripture-digests.md`` says how. A page record that
still holds marked wording can be compared with as well: its words are turned into digests while it is read.
"""

import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import IntEnum
from hashlib import sha256
from itertools import permutations
from pathlib import Path

from ..s10_assistant.arabic import letters, readings, stem
from ..s10_assistant.scripture import ARABIC_WORD, DIGEST_BYTES, WINDOW, digest, verse_spans

SPECIALIST_SUBJECTS = {"التربية الإسلامية"}
"""Subjects whose checker has to say that a student may see a question without a specialist (D258)."""
SCRIPTURE_SUBJECTS = SPECIALIST_SUBJECTS | {"اللغة العربية", "تاريخ الأردن"}
"""Subjects whose books print verses and hadiths: nothing of them is loaded without the digests."""
MARKED = re.compile(r"\[(QURAN|HADITH|ATHAR)\]")
"""The element is the wording. ``[CONTAINS]`` marks the prose above it, whose own words may be quoted."""
MARKED_BEFORE = re.compile(r"(?:^|\| )(?:\d+ )?(?:قرآن|حديث|أثر):")
"""How the first Arabic records said it, of the whole paragraph: the wording is what stands in its quotation marks."""
QUOTED = re.compile("«([^»]*)»|\ufd3f([^\ufd3e]*)\ufd3e")
PLACEHOLDER = re.compile(r"\[(?:نص|كلمة|كلمات) [^\]]*\]")
"""What a record says in place of the wording."""
SCRIPT = re.compile("[\u06dd\u0671\u06d6-\u06dc\u06de-\u06e8]")
"""The end of a verse, and letters and signs that only the Quran's script uses."""
BRACKETS = re.compile("[\ufd3e\ufd3f]")
"""Around a verse. A page may keep them around its placeholder, and a question has no use for them."""
CHECKER_FOUND = re.compile(r"كلم(?:ة|تان|تين|ات)\s+متتالي\w*")
"""How a checker's note says that a question repeats words of a verse in a row."""
RUN = 3
"""Words in a row that count as a quotation. Two are common in ordinary prose, and are left to the checker."""
RUN_FILES = ("quran_runs3.bin", "hadith_runs3.bin", "athar_runs3.bin", "hadith_layer_runs3.bin")
WINDOW_FILES = ("hadith_layer_windows4.bin",)
"""Four in a row of what ``hadith_layer_runs3.bin`` holds three of: hadiths of the PDF's own text layer, which loses some."""
CLEARED_FILE = "cleared.jsonl"
"""Runs of words that a person looked at on the page and judged to be ordinary, one line of JSON for each id. The only
way to let one pass, and only there: ``{"id", "runs", "reason", "by"}``, with the runs as the loader named them."""
PAGE_FILE = "page_words.bin"
"""What is printed on each page, a word and two in a row, each with its page before it."""
GLOSSARY_FILE = "glossary_words.bin"
"""The words of the page's verses that its glossary prints again in ordinary type, each with its page before it. They are the
verse's wording all the same, so one is enough, wherever it stands."""
VERSE_ONLY_FILE = "verse_only_words.bin"
"""The content words that stand in a page's verses or hadiths and nowhere in the book's own prose of that lesson, as
``word_digests``. One of them anywhere in a question is looked at by the checker."""
ENDINGS = ("تان", "تين", "هما", "كما", "كم", "كن", "نا", "وا", "هن", "ت", "ك")
OPENINGS = ("", "ف", "ك", "ب", "ل", "س", "فب", "وب", "ول", "فل", "وك", "فك", "وس", "فس", "ال")
"""What may be joined to the front of a word, before the prefixes a stem loses."""
PIECES = 3
"""So many different pieces of what one page prints are the passage itself, cut up."""


class Overlap(IntEnum):
    """What a question shares with the verses and hadiths printed on a page."""

    NONE = 0
    WORDS = 1
    """One or two pieces of one or two words. Everyday words do that too, so a checker who looked may say it is no quotation."""
    PASSAGE = 2
    """More than chance explains. Nobody's file clears it."""


@dataclass(frozen=True)
class Found:
    """What a question holds of protected wording, without saying the words."""

    certain: bool = False
    """More than chance explains. Nobody's file clears it."""
    pieces: frozenset[str] = frozenset()
    """Digests of words that may be everyday language."""
    runs: frozenset[str] = frozenset()
    """Digests of a run that begins in one field and ends in another."""
    fields: frozenset[str] = frozenset()
    """The fields such a run goes between."""

    @property
    def unsure(self) -> frozenset[str]:
        """What a checker who looked may call chance."""
        return self.pieces | self.runs

    def __bool__(self) -> bool:
        return self.certain or bool(self.unsure)


_NOT_LETTERS = re.compile(r"[^\u0621-\u064a\s]")
_LETTERS = str.maketrans({**dict.fromkeys("اأإآءٱـ"), "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه"})


def _words(text: str) -> list[str]:
    """Without what the two ways of writing differ in: diacritics, alif, hamza, and a joined «و» or «ف»."""
    bare = (_NOT_LETTERS.sub("", word).translate(_LETTERS) for word in ARABIC_WORD.findall(text))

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


def _forms(place: str, text: str) -> Iterator[bytes]:
    """The digests each word of a question is looked for by, whatever is joined to its front."""
    for word in map(letters, ARABIC_WORD.findall(text)):
        for opening in OPENINGS:
            if word.startswith(opening) and len(word) - len(opening) >= 3:
                yield from word_digests(place, word.removeprefix(opening))


def page_digests(place: str, text: str, count: int) -> Iterator[bytes]:
    """Each ``count`` words of the text in a row, tied to one page (``BOOK/p010``). Prefixes and suffixes do not count."""
    return (digest((place, *row)) for row in _in_a_row(list(_stems(text)), count))


def _parts(texts: Iterable[str]) -> list[str]:
    """The fields of a question, and what stands in quotation marks inside them."""
    return [part for text in texts for part in (text, *("".join(quoted) for quoted in QUOTED.findall(text))) if part]


def _plain(texts: Iterable[str]) -> list[str]:
    return [plain for text in texts for plain, _ in readings(text)]


def _joined(fields: dict[str, str]) -> Iterator[tuple[set[str], str]]:
    """The end of each part with the start of each other: where a passage cut in two would meet again. Each with its fields."""
    parts = {tuple(ARABIC_WORD.findall(part)): name for name, text in fields.items() for part in _parts(_plain([text]))}

    return (
        ({parts[one], parts[other]}, " ".join((*one[1 - WINDOW :], *other[: WINDOW - 1])))
        for one, other in permutations(parts, 2)
    )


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


def _read_cleared(directory: Path) -> dict[str, frozenset[bytes]]:
    file = directory / CLEARED_FILE
    cleared: dict[str, frozenset[bytes]] = {}
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines() if file.exists() else [], 1):
        try:
            said = json.loads(line)
            runs = frozenset(bytes.fromhex(run) for run in said["runs"])
            complete = runs and all(isinstance(said[name], str) and said[name].strip() for name in ("id", "reason", "by"))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{CLEARED_FILE}, line {number}: not an id, its runs, a reason and a name") from error
        if not complete or any(len(run) != DIGEST_BYTES for run in runs):
            raise ValueError(f"{CLEARED_FILE}, line {number}: not an id, its runs, a reason and a name")
        cleared[said["id"]] = cleared.get(said["id"], frozenset()) | runs

    return cleared


class ProtectedWording:
    def __init__(self, passages: Iterable[str] = (), digests: Path | None = None) -> None:
        """
        Raises:
            OSError, ValueError: A file of digests is missing or is not one.
        """
        kept = [list(_runs(_words(passage))) for passage in _plain(passages)]
        self._runs = _read(digests, RUN_FILES) if digests is not None else set()
        self._windows = _read(digests, WINDOW_FILES) if digests is not None else set()
        self._on_page = _read(digests, [PAGE_FILE]) if digests is not None else set()
        self._in_glossary = _read(digests, [GLOSSARY_FILE]) if digests is not None else set()
        self._verse_only = _read(digests, [VERSE_ONLY_FILE]) if digests is not None else set()
        self._cleared = _read_cleared(digests) if digests is not None else {}
        self.digests = (
            len(self._runs) + len(self._windows) + len(self._on_page) + len(self._in_glossary) + len(self._verse_only)
        )
        self.passages = len(kept)
        self._runs |= {digest(run) for runs in kept for run in runs}
        known = (self._runs, self._windows, self._on_page, self._in_glossary, self._verse_only)
        cleared = sorted(f"{name} {run.hex()}".encode() for name, runs in self._cleared.items() for run in runs)
        self.fingerprint = sha256(b"".join(part for one in (*known, cleared) for part in (*sorted(one), b"/"))).hexdigest()
        """Of everything the words are compared with: another file may find what this one did not."""

    @classmethod
    def from_files(cls, digests: Path | None, records: Path | None) -> "ProtectedWording":
        """A verse is a verse in any subject, so the records of every book are read.

        Raises:
            OSError, ValueError, KeyError: A file is missing or cannot be read.
        """
        pages = sorted(records.glob("*-p*.json")) if records is not None else []
        elements = (element for page in pages for element in json.loads(page.read_bytes())["elements"])

        return cls((passage for element in elements for passage in _passages(element)), digests)

    def _runs_in(self, text: str, of: str) -> tuple[set[bytes], set[bytes]]:
        """Three words in a row of what the books quote, and four of a hadith of the text layer, but for those cleared."""
        cleared = self._cleared.get(of, frozenset())

        return (
            {one for run in _runs(_words(text)) if (one := digest(run)) in self._runs} - cleared,
            {one for window in _windows(text) if (one := digest(window)) in self._windows} - cleared,
        )

    def typed(self, text: str, of: str) -> str | None:
        """Why this one text may not be stored, or nothing. ``of`` is the id it belongs to: a run cleared there is let pass.

        Four words of the Quran in a row, or its script, are never cleared.
        """
        if SCRIPT.search(text):
            return "the script of the Quran"
        plain = _plain([text])
        if any(map(verse_spans, plain)):
            return "four words of the Quran in a row"
        runs = sorted({run.hex() for one in plain for some in self._runs_in(one, of) for run in some})

        return f"words of a verse, a hadith or an athar in a row ({', '.join(runs)})" if runs else None

    def look(self, fields: dict[str, str], places: Iterable[str] = (), *, of: str = "") -> Found:
        """What the named fields of one question, each alone and all together, hold of verses and hadiths. ``of`` is its id."""
        overlap, pieces = self._shared(list(fields.values()), places)
        certain = overlap is Overlap.PASSAGE or any(BRACKETS.search(text) or self.typed(text, of) for text in fields.values())
        runs: set[bytes] = set()
        between: set[str] = set()
        for names, text in _joined(fields):
            threes, fours = self._runs_in(text, of)
            # Chance makes one run of three common words now and then. Not four words in a row, and not two runs.
            certain = certain or bool(fours or verse_spans(text))
            if threes:
                runs |= threes
                between |= names

        return Found(
            certain or len(runs) > 1,
            frozenset(one.hex() for one in pieces),
            frozenset(one.hex() for one in runs),
            frozenset(between),
        )

    def in_any(self, texts: Sequence[str]) -> bool:
        """Whether one of the texts holds a run of words of a verse or a hadith."""
        return any(BRACKETS.search(text) or self.typed(text, "") for text in texts)

    def overlap(self, texts: Sequence[str], places: Iterable[str]) -> Overlap:
        """What the fields of a question, taken together, repeat of the verses and hadiths printed on these pages."""
        return self._shared(texts, places)[0]

    def _shared(self, texts: Sequence[str], places: Iterable[str]) -> tuple[Overlap, set[bytes]]:
        plain = _plain(texts)
        parts = {words for part in _parts(plain) if (words := _stems(part))}
        each = [self._overlap_with(parts, " ".join(plain), place) for place in places]

        return max((overlap for overlap, _ in each), default=Overlap.NONE), set().union(*(pieces for _, pieces in each))

    def _overlap_with(self, parts: set[tuple[str, ...]], whole: str, place: str) -> tuple[Overlap, set[bytes]]:
        def printed(*words: str) -> bool:
            return digest((place, *words)) in self._on_page

        forms = set(_forms(place, whole))
        pairs = (digest((place, *row)) for words in parts for row in _in_a_row(list(words), 2))
        if not self._in_glossary.isdisjoint(forms) or any(pair in self._in_glossary for pair in pairs):
            return Overlap.PASSAGE, set()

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
            return Overlap.PASSAGE, set()
        borrowed = {digest((place, *piece)) for piece in pieces} | (self._verse_only & forms)

        return (Overlap.WORDS if borrowed else Overlap.NONE), borrowed
