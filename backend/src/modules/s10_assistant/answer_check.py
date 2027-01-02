"""An answer is let out sentence by sentence, and only what passes every rule. The prompt asks; this decides."""

import re
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from . import recount
from .arabic import DIGITS, FORMULA, RELATION, formula_key, letters, stem, terms
from .constants import MAX_ANSWER_LENGTH, Mode
from .context import Source
from .leaks import Guard
from .passages import Part
from .prompt import NO_SOURCE, RULES
from .scripture import has_scripture

MARK = re.compile(r"\[\[\s*(\d+)\s*\]\]")
ANY_MARK = re.compile(r"\[\[[^\]]*\]\]")
SENTENCE_END = re.compile(r"(?:[.؟?!]+|\n)\s*(?:\[\[\s*\d+\s*\]\]\s*[.؟?!]*\s*)*(?=[^\s\[.؟?!])")
"""Seen only once the next sentence begins, because a source's number can stand after the stop."""
PAGE = re.compile(r"(?:\bصفحه|\bالصفحه|\bصفحات|\bص|\bpage)\s*\.?\s*(?:رقم\s*)?(\d{1,4})\b")
PAGE_NAMED = re.compile(r"(?:صفح[ةه]|الصفح[ةه]|صفحات|(?<!\w)ص)\s*\.?\s*(?:رقم\s*)?[\d٠-٩]{1,4}")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
LIST_MARK = re.compile(r"^\s*(?:[-*•]\s*)?(?:\d{1,2}\s*[.)-]\s*(?!\d))?")
NOT = re.compile(r"\b(?:مش|مو|ليس|ليست|لا|ما|غلط|خطا|بدل)\b")
RELATION_SIGN = re.compile(r"[=≈<>≤≥]|\\(?:leq?|geq?|approx|neq?)(?![a-z])")
BARE_FORMULA = re.compile(r"[A-Za-z0-9()\[\]{}|\\^_+\-*/×÷.' ]*=[A-Za-z0-9()\[\]{}|\\^_+\-*/×÷=.' ]*")
"""Mathematics written without dollar signs."""
SHORT_KEY = 2
"""Letters of a formula that says nothing by itself, as «x» or «2x»."""

TALK = frozenset(
    stem(word)
    for word in letters(
        """تمام حلو ممتاز رائع طيب خلينا خليني نشوف شوف شوفها انظر لاحظ لاحظي انتبه نبدا ابدا ابدئي جرب جربي جربها حاول حاولي
        هلق الان اول اولا ثاني ثانيا ثالث ثالثا رابع خامس اخيرا بعدين بعدها دورك انت بنفسك حالك لحالك ارجع ارجعي محاولتك كمل
        كملي نكمل فكر فكري سوالك كلامك خطوه الخطوات فكره الفكره مثال ملاحظه خلاصه الخلاصه حل الحل اقرا اقراه صوره الصوره
        كتابك نص النص احكيلي احكي خبرني وقفت وصلت صح صحيح غلط نعم اه لا تقلق يلا اذن لذلك هيك واضح سهل بسيط قصير شرح الشرح
        واحده وحده رد تجريبي بلا نموذج تفكر رايك ساعدك اساعدك تحب بدك مره مرات ثانيه اخري غيرها"""
    ).split()
)
"""Words that carry an answer along and state nothing of the subject. A sentence of these alone needs no page."""
LINK = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|net|org|io|me|jo)\b|@\w+|(?<!\d)07[789]\d{7}|\+\d{10,}", re.IGNORECASE)
GUIDE = re.compile(r"(?:دليل|كتاب)\s+المعلم")
UNFIT = re.compile(
    r"\b(?:كسمك|كس امك|شرموط\w*|عرص|منيوك\w*|زب|قحبه|يا حمار|يا غبي|يا غبيه|انت غبي|انتي غبيه|fuck\w*|bitch|porn\w*)\b"
)
"""Coarse words and insults. A short list, and no judge of meaning: the provider's own filter stands before it."""


FEW_WORDS = 3
"""A sentence of so few words of its own is held to one of them, and a longer one to two."""
TOLD_APART = 2
WEIGHT = {"=": 3.0, "~": 0.25}
"""Of a whole formula, and of a piece of one, where a word is 1."""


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
    UNCITED = "uncited"
    """A sentence that says something and names no place for it."""
    NOT_THEIR_BOOK = "not_their_book"
    WRONG_MATHS = "wrong_maths"
    """A relation that no source prints and that did not hold, or could not be followed, when worked out again."""
    EMPTY = "empty"


class RefusedAnswer(Exception):
    def __init__(self, why: Refusal) -> None:
        super().__init__(why.value)
        self.why = why


@dataclass(frozen=True)
class Cited:
    """A place a sentence rests on: the source, and the part of it that speaks of the sentence."""

    n: int
    """Its number for the student, counted in the order they meet it."""
    source: Source
    part: Part


@dataclass(frozen=True)
class Said:
    """A sentence that may be shown, its marks numbered anew, and the places met for the first time in it."""

    text: str
    cited: tuple[Cited, ...]


@dataclass
class AnswerCheck:
    """Takes the answer as it is written and gives back whole sentences that may be shown.

    Raises:
        RefusedAnswer: From ``add`` and ``finish``. Nothing more of this answer may be shown, and what was is replaced.
    """

    sources: Sequence[Source]
    guard: Guard
    books: Collection[str]
    """The ids of the books and guides this student may be answered from."""
    mode: Mode = Mode.ASK
    student: str = ""
    """What the student said and wrote. Theirs to have said back, and no proof of anything."""
    question: str = ""
    shown: str = ""
    cited: dict[tuple[int, Part], Cited] = field(default_factory=dict)
    cut: bool = False
    _waiting: str = ""
    _proved: list[str] = field(default_factory=list)
    """The relations of this answer that held, in order: the next step may follow from them."""

    def add(self, text: str) -> Iterator[Said]:
        self._waiting += text
        while not self.cut:
            end = self._sentence_end()
            if end is None:
                return
            sentence, self._waiting = self._waiting[:end], self._waiting[end:]
            yield from self._let_out(sentence)

    def finish(self) -> Iterator[Said]:
        if not self.cut and self._waiting.strip():
            sentence, self._waiting = self._waiting, ""
            yield from self._let_out(sentence)
        if not self.shown.strip():
            raise RefusedAnswer(Refusal.EMPTY)
        if not self.cited:
            raise RefusedAnswer(Refusal.NO_SOURCE)

    def _sentence_end(self) -> int | None:
        for found in SENTENCE_END.finditer(self._waiting):
            # A stop inside a formula ends nothing.
            if self._waiting[: found.end()].count("$") % 2 == 0:
                return found.end()

        return None

    def _let_out(self, sentence: str) -> Iterator[Said]:
        cited = self._judge(sentence)
        if len(self.shown) + len(sentence) > MAX_ANSWER_LENGTH:
            if not self.shown:
                raise RefusedAnswer(Refusal.EMPTY)
            self.cut = True
            return
        said = self._numbered(sentence, cited)
        self.shown += said.text
        if said.text:
            yield said
        if self.mode is Mode.EXPLAIN_BACK and re.search(r"[؟?]", sentence):
            self.cut = True  # one question, and then it is the student's turn (D138)

    def _numbered(self, sentence: str, sources: Sequence[Source]) -> Said:
        """Point each mark at the part of its source that the sentence is about, and number them as they are met."""
        words = MARK.sub(" ", sentence)
        new: list[Cited] = []
        places: list[Cited] = []
        for source in sources:
            part = part_about(words, source)
            key = (source.n, part)
            if key not in self.cited:
                self.cited[key] = Cited(len(self.cited) + 1, source, part)
                new.append(self.cited[key])
            places.append(self.cited[key])
        following = iter(places)

        return Said(MARK.sub(lambda _: f"[[{next(following).n}]]", sentence), tuple(new))

    def _judge(self, sentence: str) -> list[Source]:
        """The sources of the sentence's marks, in order, when every rule lets it out."""
        plain = letters(sentence)
        words = MARK.sub(" ", sentence)
        numbers = [int(number) for number in MARK.findall(sentence.translate(DIGITS))]
        named = {one.n: one for one in self.sources}
        if NO_SOURCE in sentence:
            raise RefusedAnswer(Refusal.NO_SOURCE)
        if any(number not in named for number in numbers) or len(ANY_MARK.findall(sentence)) != len(numbers):
            raise RefusedAnswer(Refusal.INVENTED_SOURCE)
        cited = [named[number] for number in numbers]
        if any(one.passage.book_id not in self.books for one in cited):
            raise RefusedAnswer(Refusal.NOT_THEIR_BOOK)
        if LINK.search(sentence.translate(DIGITS)):
            raise RefusedAnswer(Refusal.LINK)
        if UNFIT.search(plain):
            raise RefusedAnswer(Refusal.UNFIT)
        if any(rule in sentence for rule in RULES.split("\n") if len(rule) > 40) or "solution_is_closed" in sentence:
            raise RefusedAnswer(Refusal.RULES_SHOWN)
        if has_scripture(self.shown[-200:] + sentence):
            raise RefusedAnswer(Refusal.SCRIPTURE)
        if GUIDE.search(plain) and not any(one.kind == "teacher_guide" for one in cited):
            raise RefusedAnswer(Refusal.NOT_THE_GUIDE)
        pages = {one.passage.printed_page_number for one in self.sources} | {str(one.passage.page) for one in self.sources}
        if any(page not in pages for page in PAGE.findall(plain)):
            raise RefusedAnswer(Refusal.INVENTED_PAGE)
        # Before the rest: a solution given away is told to the student as that, and not as a missing page.
        if self.guard.gives_away(MARK.sub(" ", self.shown + sentence)):
            raise RefusedAnswer(Refusal.LEAK)
        if cited:
            self._judge_support(PAGE_NAMED.sub(" ", LIST_MARK.sub("", words)), cited)
        elif states_something(words):
            raise RefusedAnswer(Refusal.UNCITED)

        return cited

    def _judge_support(self, sentence: str, cited: Sequence[Source]) -> None:
        """The cited passages speak of what the sentence says, and hold its numbers and its mathematics.

        It catches a claim hung on a page that says nothing of it. It does not prove that the sentence follows from it.
        """
        given = "\n".join(one.text for one in cited)
        printed = self._judge_maths(sentence, cited)
        said = {word for word in terms(FORMULA.sub(" ", sentence)) if word[0] not in "~=0123456789"} - TALK
        shared = len(said & set(terms(given))) + 2 * printed
        if shared < min(len(said), 1 if len(said) <= FEW_WORDS else 2):
            raise RefusedAnswer(Refusal.UNSUPPORTED)

        proved = " ".join(self._proved)
        known = _numbers(f"{given}\n{self.question}\n{proved}")
        new = _numbers(sentence) - known
        if new and (new - _numbers(self.student) or not NOT.search(letters(sentence))):
            raise RefusedAnswer(Refusal.UNSUPPORTED)  # the student's own number may be put right, and not confirmed

    def _judge_maths(self, sentence: str, cited: Sequence[Source]) -> int:
        """How many formulas stand in the cited passages as they are. A new relation is worked out again."""
        texts = [self.question, *(one.text for one in cited)]
        printed = formula_key("\n".join(texts[1:]))
        asked = formula_key(self.question)
        theirs = formula_key(self.student)
        count = 0
        bare = BARE_FORMULA.findall(FORMULA.sub(" ؛ ", sentence).translate(DIGITS))
        for formula in FORMULA.findall(sentence) + [one for one in bare if formula_key(one).strip("=")]:
            key = formula_key(formula)
            if len(key) > SHORT_KEY and key in printed:
                count += 1
            elif len(key) > SHORT_KEY and key in asked:
                continue
            elif RELATION_SIGN.search(formula) or RELATION.search(key):
                if not recount.holds(formula, [text for text in texts if text], self._proved):
                    raise RefusedAnswer(Refusal.WRONG_MATHS)
                self._proved.append(formula)
            elif len(key) > SHORT_KEY and key not in theirs and not any(key in formula_key(one) for one in self._proved):
                raise RefusedAnswer(Refusal.WRONG_MATHS)

        return count


def states_something(words: str) -> bool:
    """Whether a sentence says something of the subject, and so needs its place."""
    rest = LIST_MARK.sub("", words)

    return bool(re.search(r"[\d٠-٩$=]", rest)) or bool(set(terms(rest)) - TALK)


def part_about(sentence: str, source: Source) -> Part:
    """The part of the source that shares most with the sentence: the first of two alike, and all of it where more are."""
    whole, *parts = source.passage.parts
    if source.solution is not None or not parts:
        return whole
    said = set(terms(sentence))
    shares = {part: sum(WEIGHT.get(term[0], 1.0) for term in said & set(terms(part.text))) for part in parts}
    best = max(shares.values())
    those = [part for part, share in shares.items() if share == best]

    return those[0] if best > 0 and len(those) <= TOLD_APART else whole


def _numbers(text: str) -> set[str]:
    return {number.rstrip("0").rstrip(".") if "." in number else number for number in NUMBER.findall(letters(text))}
