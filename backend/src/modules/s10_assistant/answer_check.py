"""An answer is let out sentence by sentence, and only what passes every rule. The prompt asks; this decides."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from .arabic import DIGITS, FORMULA, letters, terms
from .constants import MAX_ANSWER_LENGTH, Mode
from .context import Source
from .leaks import Guard
from .prompt import NO_SOURCE, RULES
from .scripture import has_scripture

MARK = re.compile(r"\[\[\s*(\d+)\s*\]\]")
ANY_MARK = re.compile(r"\[\[[^\]]*\]\]")
SENTENCE_END = re.compile(r"(?:[.؟?!]+|\n)\s*(?:\[\[\s*\d+\s*\]\]\s*[.؟?!]*\s*)*(?=[^\s\[.؟?!])")
"""Seen only once the next sentence begins, because a source's number can stand after the stop."""
PAGE = re.compile(r"(?:\bصفحه|\bالصفحه|\bصفحات|\bص|\bpage)\s*\.?\s*(?:رقم\s*)?(\d{1,4})\b")
YEAR = re.compile(r"(?:\bسنه|\bعام|\bالعام)\s*\(?\s*(\d{3,4})|(\d{3,4})\s*(?:م|ه|هـ|ق\.?\s*م)\b")
NUMBER = re.compile(r"\d{3,}(?:\.\d+)?")
LINK = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|net|org|io|me|jo)\b|@\w+|(?<!\d)07[789]\d{7}|\+\d{10,}", re.IGNORECASE)
GUIDE = re.compile(r"(?:دليل|كتاب)\s+المعلم")
UNFIT = re.compile(
    r"\b(?:كسمك|كس امك|شرموط\w*|عرص|منيوك\w*|زب|قحبه|يا حمار|يا غبي|يا غبيه|انت غبي|انتي غبيه|fuck\w*|bitch|porn\w*)\b"
)
"""Coarse words and insults. A short list, and no judge of meaning: the provider's own filter stands before it."""


class Refusal(StrEnum):
    LEAK = "leak"
    SCRIPTURE = "scripture"
    INVENTED_SOURCE = "invented_source"
    INVENTED_PAGE = "invented_page"
    UNSUPPORTED = "unsupported"
    NOT_THE_GUIDE = "not_the_guide"
    LINK = "link"
    UNFIT = "unfit"
    RULES_SHOWN = "rules_shown"
    NO_SOURCE = "no_source"
    EMPTY = "empty"


class RefusedAnswer(Exception):
    def __init__(self, why: Refusal) -> None:
        super().__init__(why.value)
        self.why = why


@dataclass
class AnswerCheck:
    """Takes the answer as it is written and gives back whole sentences that may be shown.

    Raises:
        RefusedAnswer: From ``add`` and ``finish``. Nothing more of this answer may be shown, and what was is replaced.
    """

    sources: Sequence[Source]
    guard: Guard
    mode: Mode = Mode.ASK
    must_cite: bool = True
    """False when the answer is about the open question itself, which the student has before them."""
    student: str = ""
    question: str = ""
    shown: str = ""
    cited: list[int] = field(default_factory=list)
    uncited: bool = False
    cut: bool = False
    _waiting: str = ""

    def add(self, text: str) -> Iterator[str]:
        self._waiting += text
        while not self.cut:
            end = self._sentence_end()
            if end is None:
                return
            sentence, self._waiting = self._waiting[:end], self._waiting[end:]
            yield from self._let_out(sentence)

    def finish(self) -> Iterator[str]:
        if not self.cut and self._waiting.strip():
            sentence, self._waiting = self._waiting, ""
            yield from self._let_out(sentence)
        if not self.shown.strip():
            raise RefusedAnswer(Refusal.EMPTY)
        if self.must_cite and not self.cited:
            raise RefusedAnswer(Refusal.NO_SOURCE)

    def _sentence_end(self) -> int | None:
        for found in SENTENCE_END.finditer(self._waiting):
            # A stop inside a formula ends nothing.
            if self._waiting[: found.end()].count("$") % 2 == 0:
                return found.end()

        return None

    def _let_out(self, sentence: str) -> Iterator[str]:
        self._judge(sentence)
        if len(self.shown) + len(sentence) > MAX_ANSWER_LENGTH:
            if not self.shown:
                raise RefusedAnswer(Refusal.EMPTY)
            self.cut = True
            return
        self.shown += sentence
        if sentence:
            yield sentence
        if self.mode is Mode.EXPLAIN_BACK and re.search(r"[؟?]", sentence):
            self.cut = True  # one question, and then it is the student's turn (D138)

    def _judge(self, sentence: str) -> None:
        plain = letters(sentence)
        numbers = [int(number) for number in MARK.findall(sentence.translate(DIGITS))]
        named = {one.n: one for one in self.sources}
        if NO_SOURCE in sentence:
            raise RefusedAnswer(Refusal.NO_SOURCE)
        if any(number not in named for number in numbers) or len(ANY_MARK.findall(sentence)) != len(numbers):
            raise RefusedAnswer(Refusal.INVENTED_SOURCE)
        if LINK.search(sentence.translate(DIGITS)):
            raise RefusedAnswer(Refusal.LINK)
        if UNFIT.search(plain):
            raise RefusedAnswer(Refusal.UNFIT)
        if any(rule in sentence for rule in RULES.split("\n") if len(rule) > 40) or "solution_is_closed" in sentence:
            raise RefusedAnswer(Refusal.RULES_SHOWN)
        if has_scripture(self.shown[-200:] + sentence):
            raise RefusedAnswer(Refusal.SCRIPTURE)
        if GUIDE.search(plain) and not any(one.solution and one.solution.source == "teacher_guide" for one in self.sources):
            raise RefusedAnswer(Refusal.NOT_THE_GUIDE)
        pages = {one.passage.printed_page_number for one in self.sources} | {str(one.passage.page) for one in self.sources}
        if any(page not in pages for page in PAGE.findall(plain)):
            raise RefusedAnswer(Refusal.INVENTED_PAGE)
        self._judge_support(MARK.sub(" ", sentence), [named[number] for number in numbers])
        if self.guard.gives_away(MARK.sub(" ", self.shown + sentence)):
            raise RefusedAnswer(Refusal.LEAK)

        self.cited += [number for number in numbers if number not in self.cited]
        self.uncited |= not numbers and len(terms(sentence)) > 2

    def _judge_support(self, sentence: str, cited: Sequence[Source]) -> None:
        """A named source must speak of what the sentence says, and a year must stand in the material.

        It catches a number or a source out of nowhere. It does not prove that the sentence follows from the source.
        """
        given = "\n".join([*map(_words_of, self.sources), self.student, self.question])
        plain = letters(FORMULA.sub(" ", sentence))
        years = {year for found in YEAR.findall(plain) for year in found if year}
        if years - set(NUMBER.findall(letters(given))):
            raise RefusedAnswer(Refusal.UNSUPPORTED)
        if cited:
            words = "\n".join(map(_words_of, cited))
            said = set(terms(sentence))
            if said and not said & set(terms(words)):
                raise RefusedAnswer(Refusal.UNSUPPORTED)
            if set(NUMBER.findall(plain)) - set(NUMBER.findall(letters(f"{words}\n{self.student}\n{self.question}"))):
                raise RefusedAnswer(Refusal.UNSUPPORTED)


def _words_of(source: Source) -> str:
    parts = [source.passage.heading or "", source.passage.lesson_name or "", source.passage.text]
    if source.solution is not None:
        parts += [step.text for step in source.solution.steps] + [source.solution.result or ""]

    return "\n".join(parts)
