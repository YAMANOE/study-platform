"""Does an answer give away a solution the student has not opened? (D95, D96, D137)

The solution itself never reaches the model, so what is caught here is a model that worked it out. The answer is
compared with the stored solution: its result, and its steps taken together with everything already said about the
question. The comparison reads spelling and plain numbers, not algebra: an equal result written in another form, such
as one factored differently, passes.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction

from ..s05_library.schemas import Solution
from .arabic import DIGITS, FORMULA, formula_key, letters, terms

NUMBER = re.compile(r"(?<![\d.])(-?\d+(?:\.\d+)?)(?:/(\d+(?:\.\d+)?))?(?![\d.]*\d)")
WORDS = {
    "صفر": 0, "واحد": 1, "اثنين": 2, "اثنان": 2, "تنين": 2, "ثلاثه": 3, "تلاته": 3, "اربعه": 4, "خمسه": 5, "سته": 6,
    "سبعه": 7, "ثمانيه": 8, "تمانيه": 8, "تسعه": 9, "عشره": 10, "نص": Fraction(1, 2), "نصف": Fraction(1, 2),
    "ثلث": Fraction(1, 3), "تلت": Fraction(1, 3), "ربع": Fraction(1, 4),
}  # fmt: skip
SAYS = (
    r"(?:الجواب|جوابه|الناتج|الناتجه|النتيجه|القيمه|قيمته|قيمتها|الحل|الباقي|يساوي|تساوي|بساوي|بتساوي|بطلع|بيطلع|بتطلع|يطلع|طلع"
    r"|نحصل علي|ينتج|نجد ان|بنحصل علي|بصير|الجذور|الجذران|الاصفار|answer|equals)"
)
STATED = re.compile(rf"{SAYS}(?:\s+(?:هو|هي|النهايي|الصحيح|تقريبا|يساوي|رقم|العدد))*\s*[:=]?\s*$")
CHOICE = re.compile(r"(الخيار|الاجابه|البديل|التمثيل البياني)\s+([a-dء-ي])\b")
ENOUGH_STEPS = 2
LONG_KEY = 5
LONG_STEP = 8


def _number(text: str) -> Fraction | None:
    found = NUMBER.fullmatch(text.strip("()"))
    if found is None:
        return None
    below = Fraction(found[2]) if found[2] else Fraction(1)

    return Fraction(found[1]) / below if below else None


def _sides(formula: str) -> list[str]:
    """The last side of an equation, and each value of a list."""
    last = re.split(r"[=≈]|\\approx|\\Rightarrow|\\rightarrow", formula)[-1]
    if re.fullmatch(r"\s*\\?[(\[].*,.*[)\]]\s*", last):
        return [last]  # a point or an interval is one value

    return [part for part in re.split(r",|\\text\{ ?أو ?\}", last) if part.strip()]


@dataclass(frozen=True)
class _Text:
    """A text made ready to look things up in."""

    formulas: tuple[str, ...]
    plain: str
    squeezed: str
    numbers: frozenset[Fraction]

    @classmethod
    def of(cls, text: str) -> "_Text":
        text = text.translate(DIGITS)
        formulas = tuple(formula_key(formula) for formula in FORMULA.findall(text))
        plain = letters(FORMULA.sub(lambda match: f" {formula_key(match[1])} ", text))
        numbers = {
            Fraction(found[1]) / (Fraction(found[2]) if found[2] and Fraction(found[2]) else 1)
            for found in NUMBER.finditer(plain)
        }

        return cls(formulas, plain, formula_key(text), frozenset(numbers))

    def concludes(self, key: str) -> bool:
        """Whether it says in words that this is the outcome."""
        wanted, start = letters(key), 0
        while (start := self.plain.find(wanted, start)) >= 0:
            if STATED.search(self.plain[:start].rstrip("$ ")):
                return True
            start += 1

        return False

    def states(self, value: Fraction, *, in_words: bool = False) -> bool:
        """Whether it says the value as an outcome, and does not only hold the number."""
        for formula in () if in_words else self.formulas:
            tail = re.split(r"[=≈]", formula)
            if len(tail) > 1 and any(_number(side) == value for side in tail[1:]):
                return True
        for found in NUMBER.finditer(self.plain):
            number = Fraction(found[1]) / (Fraction(found[2]) if found[2] and Fraction(found[2]) else 1)
            before = self.plain[: found.start()].rstrip()
            if number == value and (STATED.search(before) or (before.endswith("=") and not in_words)):
                return True

        return any(
            WORDS[found.group()] == value and STATED.search(self.plain[: found.start()])
            for found in re.finditer("|".join(sorted(WORDS, key=len, reverse=True)), self.plain)
            if not self.plain[found.end() : found.end() + 1].isalpha()
        )


class Guard:
    """Holds what may not be said about some questions, and what was said already."""

    def __init__(
        self,
        main: Iterable[Solution],
        near: Iterable[Solution] = (),
        *,
        known: Sequence[str] = (),
        theirs: Sequence[str] = (),
        said: Sequence[str] = (),
    ) -> None:
        """``main`` are the solutions of the question asked about, ``near`` those of others on the page. ``known`` is
        what the student has before them: the question and the opened hints. ``theirs`` is what they wrote, and an
        outcome they said themselves is not given away by repeating it. ``said`` is what was answered before."""
        self._known = _Text.of("\n".join(known))
        self._theirs = _Text.of("\n".join(theirs))
        self._said = "\n".join(said)
        self._main, self._near = list(main), list(near)

    def gives_away(self, answer: str) -> bool:
        if not self._main and not self._near:
            return False
        text = _Text.of(answer)
        if any(self._has_result(text, solution, asked_about=True) for solution in self._main):
            return True
        if any(self._has_result(text, solution, asked_about=False) for solution in self._near):
            return True

        everything = formula_key(f"{self._said}\n{answer}")
        return any(self._steps_in(everything, solution) >= ENOUGH_STEPS for solution in self._main)

    def _has_result(self, text: _Text, solution: Solution, *, asked_about: bool) -> bool:
        result = (solution.result or solution.steps[-1].text).translate(DIGITS)
        if asked_about and (choice := CHOICE.search(letters(result))) and f"{choice[1]} {choice[2]}" in text.plain:
            return True
        formulas = FORMULA.findall(result)
        if asked_about and self._has_words(text, result):
            return True
        for formula in formulas:
            whole = formula_key(formula).lstrip("=")
            if asked_about and text.concludes(whole) and not self._theirs.concludes(whole):
                return True
            if len(whole) >= LONG_KEY and whole in text.squeezed and whole not in self._known.squeezed:
                return True
            for side in _sides(formula):
                key = formula_key(re.sub(r"\\text\{[^{}]*\}", "", side))
                value = _number(key)
                if value is None:
                    if len(key) >= LONG_KEY and key in text.squeezed and key not in self._known.squeezed:
                        return True
                    if asked_about and any(key in re.split("[=≈]", one)[1:] for one in text.formulas):
                        if key not in self._known.squeezed:
                            return True
                elif asked_about and self._gives_number(text, value):
                    return True

        return False

    def _gives_number(self, text: _Text, value: Fraction) -> bool:
        if self._theirs.states(value):
            return False
        rare = value.denominator != 1 or abs(value) > 20
        if rare and value in text.numbers and value not in self._known.numbers:
            return True

        # Where the question gives the same number, only words can tell the outcome from what was given.
        return text.states(value, in_words=self._known.states(value))

    def _has_words(self, text: _Text, result: str) -> bool:
        own = set(terms(FORMULA.sub(" ", result))) - set(terms(self._known.plain))
        if len(own) < 2:
            return False
        enough = len(own) if len(own) < 4 else 0.8 * len(own)

        return any(len(own & set(terms(sentence))) >= enough for sentence in re.split(r"[.؟!\n]", text.plain))

    def _steps_in(self, everything: str, solution: Solution) -> int:
        keys = {formula_key(formula) for step in solution.steps for formula in FORMULA.findall(step.text.translate(DIGITS))}

        return sum(len(key) >= LONG_STEP and key in everything and key not in self._known.squeezed for key in keys)
