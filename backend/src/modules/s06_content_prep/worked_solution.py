"""Follow a printed solution line by line and say of each line whether it holds.

The question of every line is: is this relation true of what the statement gives? So the statement and the lines before are
turned into constraints on the letters, sample values that satisfy them are computed ("worlds"), and the printed relation is
evaluated there. ``x^2+y^2=4`` gives points on the circle, and ``dy/dx=-x/y`` is compared with the slope that the circle
itself has there; no step is compared only with the step before it when the statement says more.

Three answers: ``holds``, ``does not hold``, ``cannot check`` with the reason. A line that brings something new (a formula, a
value read from a drawing, a chosen number) is not an error: it cannot be checked, and the lines after it are followed from
it. ``does not hold`` is said only of a relation whose letters were all tied down before; it still means "look at the page".
"""

import itertools
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .maths_value import MathsSyntaxError, parse_maths
from .quantity_lines import BAD, NO_UNIT, OK, Quantities
from .quantity_text import has_unit
from .solution_letters import POWER_OF_TEN, World, compare, is_real, rounding, same, value_of
from .solution_relations import Relation, relations_of, split
from .solution_worlds import DIGITS, WHOLE, Constraint, Worlds

_ARABIC = re.compile(r"[\u0621-\u064a]")


class Verdict(StrEnum):
    HOLDS = "holds"
    FAILS = "does not hold"
    UNCHECKED = "cannot check"


@dataclass(frozen=True)
class LineResult:
    key: str
    verdict: Verdict
    reason: str = ""
    claims: int = 0
    """Relations of the line that were compared."""
    has_maths: bool = True


@dataclass
class _Answer:
    verdict: Verdict
    reason: str = ""


_ROUNDED = re.compile(rf"\s*-?\d*\.\d+(?:{POWER_OF_TEN})?\s*(?:\^\{{?\\circ\}}?|\\text\{{.*\}})?\s*")
"""One decimal number: with ``=`` before it, it may still be rounded."""
_NAMED = re.compile(r"^(\\?[a-zA-Z]+(?:_\{?\w+\}?)?)('*)\(\s*(\\theta|[a-zA-Z])\s*\)$")
_AT = re.compile(r"(?:\\left\.)?(.*?)(?:\\right)?\|_(?:\{(.*?)\}|([a-z]=\d))\s*$", re.DOTALL)


# --- one solution ----------------------------------------------------------------------------------------------------------


class Solution(Worlds):
    """Feed the statement with ``give`` and then the lines, in printed order, with ``follow``.

    Two readers follow every solution in which a unit is printed. This class drops units and knows equations, functions and
    derivatives; ``Quantities`` knows units and named quantities. A line with a unit, and every line of a solution whose
    statement ties letters to quantities, is judged by the second one alone: a number that agrees says nothing of its unit.
    """

    def __init__(self, everything: list[str], quantities: Quantities | None = None) -> None:
        super().__init__(everything)
        self.quantities = quantities or Quantities()
        self._units = any(has_unit(m) for text in everything for m in re.findall(r"\$([^$]*)\$", text))
        self._seen = 0
        """How many of the numbers seen so far were printed before the line that is being judged."""
        self._unit_before = False
        """The line before was judged with its units."""

    # --- the statement

    def give(self, text: str) -> None:
        """Take the relations of a statement, a given or a reason as true."""
        self.give_quantities(text)
        for maths in re.findall(r"\$([^$]*)\$", text):
            for relation in relations_of(maths):
                try:
                    self._take_as_given(relation)
                except Exception:  # what cannot be read in a statement is simply not known
                    continue

    def give_quantities(self, text: str) -> None:
        """Take only the quantities that a text gives, such as the record's own ``givens``."""
        pieces = re.findall(r"\$([^$]*)\$", text)
        self._units |= any(has_unit(piece) for piece in pieces)
        if self._units:
            self.quantities.give(text, [r for piece in pieces for r in _relations(piece)])

    def give_choices(self, text: str) -> None:
        """Remember only the values that a text gives to letters: «عندما x=2»."""
        for maths in re.findall(r"\$([^$]*)\$", text):
            for relation in relations_of(maths) if "=" in maths else []:
                if (
                    len(relation.signs) == 1
                    and re.fullmatch(r"\\?[a-zA-Z]+(?:_\d)?|\\frac\{d.*|\(.*\)", relation.sides[0])
                    and _ARABIC.search(text)
                ):
                    try:
                        self._remember_choice([self._side(s) for s in relation.sides])
                    except Exception:
                        continue

    def _take_as_given(self, relation: Relation) -> None:
        letters = self.state.letters
        if not relation.signs:
            value = self._side(relation.sides[0])
            if isinstance(value, tuple) and len(value) == 2 and all(v.is_number for v in value):
                for name, part in zip(("x", "y"), value, strict=True):
                    self.state.chosen.setdefault(name, []).append(part)
            elif not isinstance(value, tuple):
                if value.is_number:
                    letters.saw(value)
                elif not value.is_Symbol:
                    self.state.expressions.append(value)
            return
        if any(sign not in ("=", r"\approx") for sign in relation.signs):
            values = [self._side(s) for s in relation.sides]
            self.state.inequality = [(values, relation.signs)]
            self.state.conditions += [
                (a, sign, b) for a, sign, b in zip(values, relation.signs, values[1:], strict=False) if sign != r"\neq"
            ]
            return
        if self._define(relation.sides[0], relation.sides[1]):
            return
        before = list(letters.numbers)
        sides = [self._side(s) for s in relation.sides]
        if any(isinstance(s, tuple) for s in sides):
            return
        self._remember_choice(sides)
        if self._is_choice(sides):
            letters.numbers = before if letters.numbers == before else letters.numbers
            return
        for one, two in zip(sides, sides[1:], strict=False):
            self._constrain([one - two], given=True)
            self.state.previous = {str(s) for s in (one - two).free_symbols}

    def _is_choice(self, sides: list[Any]) -> bool:
        return len(sides) == 2 and sides[0].is_Symbol and sides[1].is_number and not str(sides[0]).startswith("d")

    def _remember_choice(self, sides: list[Any]) -> None:
        pairs = list(zip(sides, sides[1:], strict=False))
        for one, two in list(pairs):
            if isinstance(one, tuple) and isinstance(two, tuple):  # (h, k)=(3, -4)
                pairs += zip(one, two, strict=False)
        for one, two in pairs:
            if not isinstance(one, tuple) and not isinstance(two, tuple) and one.is_Symbol and two.is_number:
                values = self.state.chosen.setdefault(str(one), [])
                if two in values:
                    values.remove(two)
                values.insert(0, two)

    def _define(self, left: str, right: str) -> bool:
        """``f(x)=...`` of a function that is not defined yet."""
        match = _NAMED.match(left.strip())
        letters = self.state.letters
        if not match or match[1].lstrip("\\") in ("sin", "cos", "tan", "ln", "log", "sec", "csc", "cot"):
            return False
        name, variable = match[1].lstrip("\\"), match[3].lstrip("\\")
        if letters.call(name, len(match[2]), letters.symbol(variable)) is not None:
            return False
        body = self._side(right)
        if isinstance(body, tuple) or body == 0:  # «when v(t)=0» asks for a moment, it does not define v
            return False
        letters.functions[name + match[2]] = (variable, body)
        return True

    def _side(self, text: str) -> Any:
        """An expression, or a tuple of them for a point or a vector."""
        text = text.strip()
        inner = re.fullmatch(r"\\langle(.*)\\rangle|(?:\\left)?\((.*?)(?:\\right)?\)", text, re.DOTALL)
        if inner:
            parts = split(inner[1] or inner[2] or "", ",")
            if len(parts) > 1:
                return tuple(parse_maths(p, self.state.letters) for p in parts)
        if text.startswith((r"\{", r"\emptyset", "R")) and not text.startswith(("R(", "R_")) and len(text) != 1:
            raise MathsSyntaxError("a set")
        return parse_maths(text, self.state.letters)

    # --- the lines

    def follow(self, key: str, text: str) -> LineResult:
        result = self._follow_numbers(key, text)
        if not self._units or not result.has_maths:
            self._unit_before = self._unit_before and not result.has_maths
            return result
        pieces = re.findall(r"\$([^$]*)\$", text)
        words = bool(_ARABIC.search(re.sub(r"\$[^$]*\$", " ", text)))
        relations = [r for piece in pieces for r in _relations(piece)]
        outcomes = self.quantities.follow(text, relations, words)
        printed = any(r.signs and has_unit(r.text) for r in relations)
        goes_on = bool(relations) and bool(relations[0].signs) and not relations[0].sides[0] and self._unit_before
        self._unit_before = self.quantities.with_units or goes_on or any(has_unit(piece) for piece in pieces)
        if not (self.quantities.with_units or printed or goes_on):
            return result
        count = sum(o.kind in (OK, BAD) for o in outcomes)
        for kind, verdict in ((BAD, Verdict.FAILS), ("open", Verdict.UNCHECKED), (OK, Verdict.HOLDS)):
            reasons = [o.reason for o in outcomes if o.kind == kind]
            if reasons:
                if kind == "open" and result.verdict is Verdict.HOLDS and not self.quantities.with_units:
                    reasons = [NO_UNIT]
                return LineResult(key, verdict, "; ".join(dict.fromkeys(r for r in reasons if r)), count)
        return LineResult(key, Verdict.UNCHECKED, _NO_CLAIM)

    def _follow_numbers(self, key: str, text: str) -> LineResult:
        state = self.state
        self._seen = len(state.letters.numbers)
        pieces = re.findall(r"\$([^$]*)\$", text)
        words = bool(_ARABIC.search(re.sub(r"\$[^$]*\$", " ", text)))
        if not pieces:
            state.previous = None
            return LineResult(key, Verdict.UNCHECKED, "words only", has_maths=False)
        try:
            relations = [r for piece in pieces for r in relations_of(piece)]
        except (IndexError, ValueError):
            return LineResult(key, Verdict.UNCHECKED, "the maths cannot be cut into relations")
        crossed = "✘" in text
        state.concluding = bool(re.match(r"\s*(?:إذن|ومنه)[،:]", text))
        answers: list[_Answer] = []
        for group in self._groups(relations, words):
            try:
                answers.append(self._judge(group, words=words, expected=not crossed, tick="✔" in text))
            except MathsSyntaxError as error:
                answers.append(_Answer(Verdict.UNCHECKED, str(error)))
                if not words:
                    state.current = None
            except Exception as error:  # sympy raises many kinds; none of them says anything about the page
                answers.append(_Answer(Verdict.UNCHECKED, f"cannot be computed ({type(error).__name__})"))
                if not words:
                    state.current = None
        if words:
            state.previous = None
        claims = [a for a in answers if a.reason != _NO_CLAIM]
        failed = [a for a in claims if a.verdict is Verdict.FAILS]
        open_ = [a for a in claims if a.verdict is Verdict.UNCHECKED]
        held = [a for a in claims if a.verdict is Verdict.HOLDS]
        count = len(failed) + len(held)
        if failed:
            return LineResult(key, Verdict.FAILS, "; ".join(dict.fromkeys(a.reason for a in failed)), count)
        if open_:
            return LineResult(key, Verdict.UNCHECKED, "; ".join(dict.fromkeys(a.reason for a in open_)), count)
        if held:
            return LineResult(key, Verdict.HOLDS, "; ".join(dict.fromkeys(a.reason for a in held if a.reason)), count)
        return LineResult(key, Verdict.UNCHECKED, _NO_CLAIM)

    def _groups(self, relations: list[Relation], words: bool) -> list[list[Relation]]:
        """Alternatives stand together: ``x-2=0 or x+4=0``, ``x=2, x=-4``. In a sentence each relation stands alone."""
        groups: list[list[Relation]] = []
        for relation in relations:
            last = groups[-1][-1] if groups else None
            together = (
                last is not None
                and not words
                and len(last.signs) == len(relation.signs) == 1
                and "stackrel" not in relation.signs[0] + last.signs[0]
                and last.sides[0]
                and relation.sides[0]
                and self._letters_of(last) == self._letters_of(relation)
                and len(self._letters_of(relation)) == 1
            )
            if together:
                groups[-1].append(relation)
            else:
                groups.append([relation])
        return groups

    def _letters_of(self, relation: Relation) -> set[str]:
        text = re.sub(r"\\text\{[^}]*\}|\\(?!theta|alpha|beta|omega)[a-zA-Z]+", " ", relation.text)
        return set(re.findall(r"[a-zA-Z]+", re.sub(r"\\", "", text))) - {"e", "i", "k", "n"}

    def _judge(self, group: list[Relation], *, words: bool, expected: bool, tick: bool) -> _Answer:
        state, first = self.state, group[0]
        if not first.signs:
            if match := _AT.fullmatch(first.sides[0]):
                for name, value in self._point(match[2] or match[3]).items():
                    state.chosen.setdefault(name, []).insert(0, value)
                return _Answer(Verdict.UNCHECKED, _NO_CLAIM)
            try:
                value = self._side(first.sides[0])
            except MathsSyntaxError:
                if not words:
                    state.current = None
                return _Answer(Verdict.UNCHECKED, _NO_CLAIM)
            if not words:
                state.current = state.exact = value
                state.previous = None
            elif not isinstance(value, tuple) and value.is_number:
                state.letters.saw(value)
            return _Answer(Verdict.UNCHECKED, _NO_CLAIM)
        if any("stackrel" in s or s in (r"\neq", r"\ne") for s in first.signs):
            return self._test(first, expected, tick or not expected)
        if any(s in ("<", ">", r"\leq", r"\geq", r"\le", r"\ge") for s in first.signs):
            return self._inequality(group, words)
        if len(group) > 1:
            return self._alternatives(group)
        return self._chain(first, words)

    # equations with a question mark over the sign, and «is not equal»

    def _test(self, relation: Relation, expected: bool, marked: bool) -> _Answer:
        values = [self._side(s) for s in relation.sides]
        if any(isinstance(v, tuple) for v in values):
            raise MathsSyntaxError("points in a test")
        extra = {n: v[0] for n, v in self.state.chosen.items()}
        for one, sign, two in zip(values, relation.signs, values[1:], strict=False):
            letters = {str(s) for s in (one - two).free_symbols}
            world = {n: value_of(extra[n], {}) for n in letters if n in extra}
            left, right = value_of(one, world), value_of(two, world)
            if left is None or right is None:
                raise MathsSyntaxError("a side has no value")
            truth = compare(left, sign.replace(r"\stackrel{?}", "").strip("{}"), right)
            if "stackrel" in sign and not marked:
                return _Answer(Verdict.UNCHECKED, "a question that the line does not answer")
            if truth != (expected if "stackrel" in sign else True):
                return _Answer(Verdict.FAILS, f"the sides are {_short(left)} and {_short(right)}")
        return _Answer(Verdict.HOLDS)

    # inequalities

    def _inequality(self, group: list[Relation], words: bool) -> _Answer:
        state = self.state
        cases = [([self._side(s) for s in r.sides], r.signs) for r in group]
        if any(isinstance(v, tuple) for values, _ in cases for v in values):
            raise MathsSyntaxError("points in an inequality")
        letters = sorted({s for values, _ in cases for v in values for s in v.free_symbols}, key=str)
        if not letters:
            ok = all(_truth(values, signs, {}) for values, signs in cases)
            return _Answer(Verdict.HOLDS) if ok else _Answer(Verdict.FAILS, "the numbers do not stand in this order")
        before = state.inequality
        if words or before is None:
            names = {str(s) for s in letters}
            worlds = self.worlds(names) if state.constraints else []
            tied = bool(worlds) and all(not set(w["*free"]) & names for w in worlds)
            if tied and all(_truth(values, signs, w) for values, signs in cases for w in worlds):
                return _Answer(Verdict.HOLDS)
            if not words:
                state.inequality = cases
            return _Answer(Verdict.UNCHECKED, _NO_CLAIM if words else "an inequality that nothing before it gives")
        old = {s for values, _ in before for v in values for s in v.free_symbols}
        if {str(s) for s in old} != {str(s) for s in letters}:
            state.inequality = cases
            raise MathsSyntaxError("an inequality in other letters than the one before")
        differs = inside = 0
        for world in self._places(letters, [*before, *cases]):
            one = any(_truth(values, signs, world) for values, signs in before)
            two = any(_truth(values, signs, world) for values, signs in cases)
            differs += one != two
            inside += one
        if not differs and not inside:
            state.inequality = cases
            return _Answer(Verdict.UNCHECKED, "an inequality without a solution in the range that was tried")
        if differs:
            return _Answer(Verdict.FAILS, "its solutions are not those of the inequality before it")
        state.inequality = cases
        return _Answer(Verdict.HOLDS)

    def _places(self, letters: list[Any], cases: list[tuple[list[Any], list[str]]]) -> list[World]:
        """Where two inequalities are compared: with one letter, at and around every place where a side meets another."""
        import mpmath  # noqa: PLC0415

        if len(letters) > 1:
            return [{str(s): self._pick(str(s)) * (1 + n % 9) * (-1) ** n for s in letters} for n in range(500)]
        (letter,) = letters
        meets: list[Any] = []
        for values, _ in cases:
            for one, two in zip(values, values[1:], strict=False):
                meets += self._roots(one - two, letter, {}) if (one - two).free_symbols else []
        points = sorted(set(meets)) or [mpmath.mpf(0)]
        step = mpmath.mpf(10) ** -6
        places = [q for p in points for q in (p - step, p, p + step)] + [points[0] - 3, points[-1] + 3]
        places += [(a + b) / 2 for a, b in zip(points, points[1:], strict=False)]
        return [{str(letter): p} for p in places]

    # solutions side by side

    def _alternatives(self, group: list[Relation]) -> _Answer:
        state = self.state
        zeros, slack = [], 0.0
        for relation in group:
            for variant in _signs(relation):
                one, two = (self._side(s) for s in variant.sides)
                if isinstance(one, tuple) or isinstance(two, tuple):
                    raise MathsSyntaxError("points side by side")
                zeros.append(one - two)
                if relation.signs[0] == r"\approx":
                    slack = max(slack, rounding(relation.sides[1]) or 0.0)
        names = {str(s) for z in zeros for s in z.free_symbols} - set(WHOLE)
        if len(names) != 1:
            raise MathsSyntaxError("equations side by side in several letters")
        (name,) = names
        tied = [c for c in state.constraints if {str(s) for s in c.zero.free_symbols} == {name}]
        worlds = self.worlds({name}) if tied else []
        whole = any(str(s) in WHOLE for z in zeros for s in z.free_symbols)
        answer = _Answer(Verdict.HOLDS)
        if not tied:
            answer = _Answer(Verdict.UNCHECKED, "solutions of an equation that is not given in this form")
        for zero in zeros:
            if tied and not self._solves(zero, name, tied, worlds, slack):
                answer = _Answer(Verdict.FAILS, "one of the values does not solve the equation before it")
        if answer.verdict is Verdict.HOLDS and not whole and slack == 0:
            left = [w for w in worlds if all(not _zero(z, w) for z in zeros)]
            if left:
                answer.reason = "holds, but it does not name every solution of the equation"
        if answer.verdict is not Verdict.FAILS and not whole:
            self._constrain(zeros)
            product = zeros[0]
            for zero in zeros[1:]:
                product = product * zero
            state.equation = product
        state.current = None
        state.previous = {name}
        return answer

    def _solves(self, zero: Any, name: str, tied: list[Constraint], worlds: list[World], slack: float) -> bool:
        """Whether an equation in one letter has a solution in common with the equations before it."""
        import mpmath  # noqa: PLC0415

        letter = self.state.letters.symbol(name)
        # A modulus and an argument together make one number: it has to have both of them.
        polar = [c.zero for c in tied if len(c.alternatives) == 1 and c.zero.has(_absolute()) != c.zero.has(_argument())]
        polar = polar if len({z.has(_absolute()) for z in polar}) == 2 else []
        for number in (0, 1, -1) if zero.free_symbols - {letter} else (0,):
            fixed = {n: mpmath.mpf(number) for n in WHOLE}
            roots = self._roots(zero, letter, fixed)
            if not roots:
                # The equation has no solution of its own, as sin x = 3 has none: true when the ones before exclude it.
                before = [a for c in tied for a in c.alternatives] + (
                    [self.state.equation] if self.state.equation is not None else []
                )
                return any(_divides(zero, a) for a in before)
            hit = False
            for root in roots:
                for constraint in reversed(tied):
                    value = value_of(constraint.zero, {name: root})
                    hit |= value is not None and abs(value) < 1e-9
                    if slack and not hit:
                        near = self._near_root(constraint.zero, letter, root)
                        hit |= near is not None and abs(near - root) <= slack
                hit |= any(abs(w[name] - root) <= max(slack, 1e-9) for w in worlds if name in w)
            if not hit or any(abs(value_of(p, {name: r}) or 0) > max(slack, 1e-9) for r in roots for p in polar):
                return False
        return True

    def _near_root(self, zero: Any, letter: Any, start: Any) -> Any | None:
        import mpmath  # noqa: PLC0415

        with mpmath.workdps(DIGITS):
            try:
                return mpmath.findroot(lambda v: value_of(zero, {str(letter): v}) or mpmath.mpf(0), start, tol=1e-30)
            except (ValueError, ZeroDivisionError, TypeError):
                return None

    # chains of equal expressions

    def _chain(self, relation: Relation, words: bool) -> _Answer:
        state = self.state
        if any(r"\pm" in s for s in relation.sides):
            return self._both_signs(relation)
        sides, signs, at = list(relation.sides), relation.signs, {}
        if match := _AT.fullmatch(sides[0]):
            sides[0] = match[1]
            at = self._point(match[2] or match[3])
        continues = not sides[0]
        if continues and isinstance(state.current, _Pair):
            raise MathsSyntaxError("a line without ± after one with it")
        if continues and state.current is None:
            self._start_anew(sides)
            return _Answer(Verdict.UNCHECKED, "it continues a line that could not be followed")
        defined = not continues and self._define(sides[0], sides[1])
        letters = state.letters
        if defined and words:
            letters.loose.add(re.match(r"\\?([a-zA-Z]+)", sides[0].strip())[1])  # type: ignore[index]
        values = [
            state.current if (n == 0 and continues) else None if _in_words(s) else self._side(s) for n, s in enumerate(sides)
        ]
        kept = [n for n, v in enumerate(values) if v is not None]
        if len(kept) < 2:
            state.current = values[kept[0]] if kept and kept[0] else None
            raise MathsSyntaxError("a side is written in words")
        values, sides = [values[n] for n in kept], [sides[n] for n in kept]
        signs = [signs[n - 1] for n in kept[1:]]
        if not continues and not defined and (again := self._new_rule(sides[0], values, words)):
            return again
        name = _NAMED.match(sides[0].strip()) if defined else None
        if at:
            state.chosen.update({k: [v, *state.chosen.get(k, [])] for k, v in at.items()})
        answers = []
        if defined and name and any(str(s) == name[1] for c in state.constraints for s in c.zero.free_symbols):
            # A(x)=x(800-2x), where A=xy was written before.
            letter = letters.symbol(name[1])
            answers.append(self._equal(letter, values[1], "=", "", False, at))
            if answers[-1].verdict is not Verdict.HOLDS:
                answers = []
        start = 1 if defined else 0
        for n in range(start, len(signs)):
            one, two = values[n], values[n + 1]
            answers.append(
                self._equal(one, two, signs[n], sides[n + 1], n > 0 or continues or self._is_call(sides[0]), at, words)
            )
        self._after(values, sides, signs, words, continues, answers, defined, at)
        if not answers:
            return _Answer(Verdict.UNCHECKED, "a definition")
        spoken = words and any(re.search(rf"(?<![a-zA-Z\\]){name}\(", side) for name in letters.loose for side in sides)
        if spoken and any(a.verdict is Verdict.FAILS for a in answers):
            return _Answer(Verdict.UNCHECKED, "a sentence that may use the name of a function again")
        for verdict in (Verdict.FAILS, Verdict.UNCHECKED):
            for answer in answers:
                if answer.verdict is verdict:
                    return answer
        return next((a for a in answers if a.reason), answers[0])

    def _new_rule(self, left: str, values: list[Any], words: bool) -> _Answer | None:
        """``f(x)=...`` that is not the ``f`` of before: a sentence may use the name again, or join the cases of one."""
        import sympy  # noqa: PLC0415

        match = _NAMED.match(left.strip())
        if not match or len(values) != 2 or self._identity(values[0] - values[1]):
            return None
        if self.state.concluding:
            return None  # «so P(x)=...» speaks of the P of before
        joined = isinstance(values[1], sympy.Piecewise) and any(self._identity(v - values[0]) for v, _ in values[1].args)
        if not joined and (
            not words or match[2] or values[1].is_number or match[1].lstrip("\\") not in self.state.letters.loose
        ):
            return None
        self.state.letters.functions[match[1].lstrip("\\")] = (match[3].lstrip("\\"), values[1])
        self.state.letters.loose.add(match[1].lstrip("\\"))
        self.state.current = values[1]
        if joined:
            return _Answer(Verdict.HOLDS, "it joins a case that was written before")
        return _Answer(Verdict.UNCHECKED, "another function under the same name")

    def _start_anew(self, sides: list[str]) -> None:
        try:
            self.state.current = self.state.exact = self._side(sides[-1])
        except MathsSyntaxError:
            self.state.current = None

    def _is_call(self, side: str) -> bool:
        match = re.match(r"(\\?[a-zA-Z]+)('*)\(", side.strip())
        return bool(match and self.state.letters.is_function(match[1]))

    def _point(self, text: str) -> dict[str, Any]:
        if "=" in text:
            pairs = [p.split("=") for p in split(text, ",")]
            return {p[0].strip().lstrip("\\"): self._side(p[1]) for p in pairs}
        values = self._side(text)
        return dict(zip(("x", "y"), values, strict=False)) if isinstance(values, tuple) else {}

    def _after(
        self,
        values: list[Any],
        sides: list[str],
        signs: list[str],
        words: bool,
        continues: bool,
        answers: list[_Answer],
        defined: bool,
        at: Any,
    ) -> None:
        """What the next lines start from."""
        state = self.state
        if any(isinstance(v, tuple) for v in values):
            if not words:
                state.current = values[-1]
            return
        self._remember_choice(values)
        if not continues:
            state.subject = str(values[0]) if values[0].is_Symbol else ""
        elif state.subject and values[-1].is_number and not any(a.verdict is Verdict.FAILS for a in answers):
            state.chosen.setdefault(state.subject, []).insert(0, values[-1])
        failed = any(a.verdict is Verdict.FAILS for a in answers)
        if signs[-1] == r"\approx":
            state.rounded.append(values[-1])
        if not words or continues:
            exact = [v for v, sign in zip(values[1:], signs, strict=False) if sign != r"\approx"]
            state.current = exact[-1] if exact else values[0]
        if len(values) == 2 and signs[0] == "=" and not failed and (values[0] - values[1]).free_symbols:
            state.equation = values[0] - values[1]
        proven = bool(answers) and all(a.verdict is Verdict.HOLDS and not a.reason for a in answers)
        if not continues and not defined and not failed and not proven and not at and signs[0] == "=":
            fresh = [one - two for one, two in zip(values, values[1:], strict=False)]
            if not (words and self._is_choice(values)):
                # |z|=5 worked out from the value of z says nothing new about z.
                valued = any(a.reason.startswith("with ") for a in answers)
                for zero in fresh:
                    if valued and {str(s) for s in zero.free_symbols} <= set(state.chosen):
                        continue
                    if not self._identity(zero):
                        self._constrain([zero])
        elif proven and not at and len(values) == 2 and values[0].is_Symbol:
            # y=u^3 follows from the statement, but it is the relation from which dy/du is taken.
            bases = {str(s) for s in values[1].free_symbols}
            if any(str(values[0]) in moving for base, moving in state.letters.dependents.items() if base in bases):
                self._constrain([values[0] - values[1]])
        state.previous = None if words else {str(s) for v in values if v is not None for s in v.free_symbols}

    def _equal(
        self, one: Any, two: Any, sign: str, printed: str, claim: bool, at: dict[str, Any], words: bool = False
    ) -> _Answer:
        """Judge one link ``one = two``. ``claim``: a value was given before, so the link cannot be a new relation."""
        state = self.state
        if isinstance(one, tuple) or isinstance(two, tuple):
            if not (isinstance(one, tuple) and isinstance(two, tuple) and len(one) == len(two)):
                raise MathsSyntaxError("a point beside something else")
            answers = [self._equal(a, b, sign, "", claim, at, words) for a, b in zip(one, two, strict=True)]
            return next((a for a in answers if a.verdict is not Verdict.HOLDS), answers[0])
        zero = one - two
        slack = self._slack(sign, printed, two)
        names = {str(s) for s in zero.free_symbols}
        if not names and (one.free_symbols or two.free_symbols):
            value = value_of(zero, {})
            good = value is not None and abs(value) < 1e-12
            return _Answer(Verdict.HOLDS) if good else _Answer(Verdict.FAILS, "the sides differ by a fixed number")
        if not names:
            left, right = value_of(one, {}), value_of(two, {})
            if left is None or right is None:
                raise MathsSyntaxError("a side has no value")
            if same(left, right, slack):
                return _Answer(Verdict.HOLDS, "" if same(left, right) else "to the printed decimals")
            return _Answer(Verdict.FAILS, f"the sides are {_short(left)} and {_short(right)}")
        if self._identity(zero):
            return _Answer(Verdict.HOLDS)
        if (part := self._one_case(one, two)) is not None:
            return part
        if names == {"x", "y"} and (line := self._touching_line(zero)):
            return line
        worlds = self.worlds(names, at)
        continued = claim
        claim = claim or self._is_claim(one, two, names, worlds, at)
        seen = [(value_of(one, w), value_of(two, w), w) for w in worlds]
        seen = [s for s in seen if s[0] is not None and s[1] is not None]
        if not state.letters.complex:
            seen = [s for s in seen if is_real(s[0]) and is_real(s[1])]
        solved = any({str(s) for s in c.zero.free_symbols} == names for c in state.constraints)
        if not claim and not solved and not one.is_Symbol and self._set_equal(one, two):
            return _Answer(Verdict.HOLDS, "an expression from the lines before, set equal to a value")
        true = [s for s in seen if same(s[0], s[1], slack)]
        free = any(set(s[2]["*free"]) & names for s in seen)
        if true and isinstance(one, _trigonometric()) and all(same(abs(s[0] or 0), abs(s[1] or 0)) for s in seen):
            return _Answer(Verdict.HOLDS, "in one of the quadrants")
        if seen and len(true) == len(seen) and (self._known(names) or at):
            return _Answer(Verdict.HOLDS)
        if true and not free and (one.is_Symbol or not claim):
            if one.is_Symbol and two.is_number:
                return _Answer(Verdict.HOLDS, "one of the solutions")
        if len(names) == 1 and not one.is_Symbol and not claim and not at:
            answer = self._one_of_the_cases(zero, next(iter(names)))
            if answer is not None:
                return answer
        if (
            true
            and not free
            and len(names) == 1
            and two.is_number
            and type(one).__name__ in ("sin", "cos", "tan", "sec", "csc", "cot")
        ):
            return _Answer(Verdict.HOLDS, "in one of the quadrants that are left")
        if one.is_Symbol and not at and (len(names) == 1 or names & set(WHOLE)):
            answer = self._one_solution(one, zero, slack, words)
            if answer is not None:
                return answer
        if words and one.is_Symbol and two.is_number and "/d" not in str(one):
            return _Answer(Verdict.UNCHECKED, _NO_CLAIM)
        if found := self._with_numbers(one, two, slack, at, continued):
            return found
        if claim and seen and not true and one.free_symbols == two.free_symbols and not self._known(names):
            left, right, _ = seen[0]
            return _Answer(Verdict.FAILS, f"the two expressions differ, for example {_short(left)} and {_short(right)}")
        if not seen or not self._known(names):
            return _Answer(
                Verdict.UNCHECKED,
                "a relation that the statement does not give" if not claim else "its letters are not tied down before it",
            )
        dropped = {str(s) for s in one.free_symbols} - {str(s) for s in two.free_symbols}
        if continued and dropped and not self._pinned(one, worlds):
            return _Answer(Verdict.UNCHECKED, "numbers were put in place of letters, and the statement does not give them")
        same_letters = state.previous == names or any({str(s) for s in c.zero.free_symbols} == names for c in state.constraints)
        if claim or (same_letters and not words):
            left, right, _ = next(s for s in seen if not same(s[0], s[1], slack))
            return _Answer(
                Verdict.FAILS, f"where the statement holds, the sides are for example {_short(left)} and {_short(right)}"
            )
        return _Answer(Verdict.UNCHECKED, "a relation or a value that the statement does not give")

    def _is_claim(self, one: Any, two: Any, names: set[str], worlds: list[World], at: dict[str, Any]) -> bool:
        """Whether the letters leave no room for a new relation, so that this one must follow from what is known."""
        state = self.state
        free = {n for w in worlds for n in w["*free"]}
        # With a free letter outside the relation, what looks settled may only follow from that letter.
        settled = set(names) - free if worlds and free <= names else set()
        if one.is_number or two.is_number:
            return bool(at) and names <= settled
        if any(
            self._identity(side - e) for side in (one, two) for e in state.expressions if e.free_symbols == side.free_symbols
        ):
            return True
        tied = {str(s) for c in state.constraints for s in c.zero.free_symbols}
        if state.expressions and not names & tied and one.free_symbols == two.free_symbols:
            return True
        moving = {n for n in names if "/d" in n}
        return bool(names <= tied | moving and ((one.is_Symbol and str(one) in settled) or (moving and moving <= settled)))

    def _touching_line(self, zero: Any) -> _Answer | None:
        """A straight line that touches the curve of the statement, or stands upright on it, at a point named before."""
        letters = self.state.letters
        x, y = letters.symbol("x"), letters.symbol("y")
        if zero.has(letters.derivative("y", "x", 1)) or not zero.is_polynomial(x, y) or zero.coeff(y) == 0:
            return None
        height = (-zero.expand().coeff(y, 0) / zero.expand().coeff(y, 1)).expand()
        slope = height.diff(x)
        if slope.free_symbols or height.has(y):
            return None
        curves = [body for name, (variable, body) in letters.functions.items() if variable == "x" and "'" not in name]
        curves += [y - c.zero if c.zero.coeff(y) == 1 else None for c in self.state.constraints]
        for place in self.state.chosen.get("x", []):
            for curve in curves:
                if curve is None or curve.free_symbols != {x}:
                    continue
                here, steep = value_of(curve, {"x": value_of(place, {})}), value_of(curve.diff(x), {"x": value_of(place, {})})
                if here is None or steep is None or not same(here, value_of(height, {"x": value_of(place, {})})):
                    continue
                if same(steep, value_of(slope, {})):
                    return _Answer(Verdict.HOLDS, f"the tangent at x={place}")
                if same(steep * value_of(slope, {}), -1):
                    return _Answer(Verdict.HOLDS, f"the normal at x={place}")
            tied = self._known({"dy/dx", "x", "y"}) and self.state.constraints
            for world in self.worlds({"x", "y", "dy/dx"}, {"x": place}) if tied else []:
                if not _zero(zero, world):
                    continue
                if "dy/dx" not in world["*free"] and same(world["dy/dx"], value_of(slope, {})):
                    return _Answer(Verdict.HOLDS, f"the tangent at x={place}")
        bent = [c for c in curves if c is not None and c.free_symbols == {x} and c.diff(x, 2) != 0]
        if bent and not any(self._identity(y - height - c.zero) for c in self.state.constraints):
            return _Answer(Verdict.UNCHECKED, "a straight line that touches the curve at no point named before")
        return None

    def _set_equal(self, one: Any, two: Any) -> bool:
        """``4x^2+10x-6=0`` where the left side is the derivative found before: an equation is set up."""
        state = self.state
        if not two.is_number or not one.free_symbols:
            return False
        known = [state.current, state.exact, *(body for _, body in state.letters.functions.values())]
        for name, (variable, _) in list(state.letters.functions.items()):
            letter = state.letters.symbol(variable)
            primes = name.count("'")
            known += [state.letters.call(name.rstrip("'"), primes + n, letter) for n in (1, 2)]
        known = [k for k in known if k is not None and not isinstance(k, (tuple, _Pair)) and k.free_symbols == one.free_symbols]
        insides = [a for k in known for a in k.atoms(_absolute())]
        return any(self._identity(one - k) for k in [*known, *(a.args[0] for a in insides)])

    def _one_of_the_cases(self, zero: Any, name: str) -> _Answer | None:
        """After ``x-2=0 or 3x^2+13x+12=0`` one of the two is solved on its own."""
        letter = self.state.letters.symbol(name)
        tied = [c for c in self.state.constraints if {str(s) for s in c.zero.free_symbols} == {name}]
        split = [
            a
            for c in tied
            if len(c.alternatives) > 1 and not all(a.is_Add and a.coeff(letter) == 1 for a in c.alternatives)
            for a in c.alternatives
        ]
        roots = self._roots(zero, letter, {})
        for case in split:
            wanted = self._roots(case, letter, {})
            if roots and wanted and len(roots) == len(wanted) and all(any(abs(r - w) < 1e-9 for w in wanted) for r in roots):
                start = next(n for n, c in enumerate(self.state.constraints) if case in c.alternatives)
                self.state.constraints[start + 1 :] = [c for c in self.state.constraints[start + 1 :] if c not in tied]
                return _Answer(Verdict.HOLDS, "one of the cases")
        return None

    def _pinned(self, expression: Any, worlds: list[World]) -> bool:
        """Whether the expression has one value in every world."""
        values = [value_of(expression, w) for w in worlds]
        return bool(values) and all(v is not None and same(v, values[0]) for v in values)

    def _known(self, names: set[str]) -> bool:
        """Whether every letter stands in a relation or is the variable of a function."""
        tied = {str(s) for c in self.state.constraints for s in c.zero.free_symbols} | set(self.state.chosen)
        tied |= {variable for variable, _ in self.state.letters.functions.values()}
        return all(n in tied or n in WHOLE or "/d" in n for n in names)

    def _slack(self, sign: str, printed: str, two: Any) -> float:
        """How far a printed number may be from the exact value: half a unit of its last place."""
        half = (rounding(printed) or 0.0) * 1.02 * (0.01745329252 if r"\circ" in printed else 1.0)
        if sign == r"\approx":
            return half or 0.005 * min(1.0, float(abs(value_of(two, {}) or 0)) if two.is_number else 1.0)
        if not two.is_number:
            return 0.0
        again = any(same(value_of(two - r, {}) or 0, 0) for r in self.state.rounded if r.is_number)
        return half if again or _ROUNDED.fullmatch(printed) else 0.0

    def _one_case(self, one: Any, two: Any) -> _Answer | None:
        """``f(x)=-2x+1`` where f was defined by cases and this is one of them."""
        import sympy  # noqa: PLC0415

        if isinstance(one, sympy.Piecewise) and not isinstance(two, sympy.Piecewise):
            if any(self._identity(value - two) for value, _ in one.args):
                return _Answer(Verdict.HOLDS, "one of the cases of the function")
        return None

    def _one_solution(self, letter: Any, zero: Any, slack: float, words: bool) -> _Answer | None:
        state, name = self.state, str(letter)
        tied = [c for c in state.constraints if {str(s) for s in c.zero.free_symbols} == {name}]
        if not tied:
            return None
        if self._solves(zero, name, tied, self.worlds({name}), slack):
            return _Answer(Verdict.HOLDS, "one of the solutions")
        if (state.previous == {name} and not words) or state.concluding:
            return _Answer(Verdict.FAILS, "it does not solve the equation before it")
        return _Answer(Verdict.UNCHECKED, _NO_CLAIM if words else "a value is chosen")

    def _with_numbers(self, one: Any, two: Any, slack: float, at: dict[str, Any], continued: bool) -> _Answer | None:
        """Letters replaced by numbers: look for them among the values that were chosen or given, and printed on the line."""
        state = self.state
        names = sorted({str(s) for s in (one - two).free_symbols} - set(at))
        standing = {str(s) for s in (one.free_symbols | two.free_symbols if one.is_Symbol else two.free_symbols)}
        chosen = {n: state.chosen[n][:3] for n in state.chosen if n not in standing}
        solving = (
            len(names) == 1
            and two.is_number
            and any({str(s) for s in c.zero.free_symbols} == set(names) for c in state.constraints)
        )
        if solving:
            chosen = {}
        # First the chosen values, letting the relations work out the rest.
        for size in range(1, min(3, len(chosen)) + 1):
            for some in itertools.combinations(sorted(chosen), size):
                for values in itertools.product(*(chosen[n] for n in some)):
                    extra = {**dict(zip(some, values, strict=True)), **at}
                    worlds = self.worlds(set(names), extra)
                    pairs = [(value_of(one, w), value_of(two, w)) for w in worlds]
                    if pairs and all(a is not None and b is not None and same(a, b, slack) for a, b in pairs):
                        return _Answer(Verdict.HOLDS, "with " + _named(extra))
        dropped = sorted({str(s) for s in one.free_symbols} - {str(s) for s in two.free_symbols})
        tied = {str(s) for c in state.constraints for s in c.zero.free_symbols}
        if (one.is_Symbol and two.is_number) or (not continued and tied & set(dropped)):
            return None  # an equation of its own, or a value of the letter itself: only the relations before can judge it
        if not dropped or len(dropped) > 3 or two.free_symbols - one.free_symbols:
            return None
        if not continued and two.is_number and not set(dropped) & set(state.chosen) and one.is_Add and two == 0:
            return None  # a+b=0 ties the letters to each other; that some numbers fit it shows nothing
        before = state.letters.numbers[: self._seen][-14:][::-1]
        pool = list(dict.fromkeys([v for n in dropped for v in state.chosen.get(n, [])] + before))
        pool = pool[: {1: 20, 2: 14, 3: 9}[len(dropped)]]
        # A letter whose value is known may not take another number that happens to stand on the line.
        for values in itertools.product(*(state.chosen.get(n) or pool for n in dropped)):
            put = {state.letters.symbol(n): v for n, v in zip(dropped, values, strict=True)}
            if any(not s.is_Symbol for s in put):
                return None
            rest = one.subs(put) - two
            if rest.free_symbols:
                good = self._identity(rest)
            else:
                value = value_of(rest, {})
                good = value is not None and abs(value) <= max(slack, 1e-12)
            if good:
                found = {n: v for n, v in zip(dropped, values, strict=True)}
                for n, v in found.items():
                    state.chosen.setdefault(n, []).insert(0, v)
                return _Answer(Verdict.HOLDS, "with " + _named(found))
        return None

    def _both_signs(self, relation: Relation) -> _Answer:
        if len(relation.signs) > 1:
            parts = [Relation([relation.sides[0], relation.sides[1]], ["="], relation.text)]
            parts += [Relation(["", side], ["="], relation.text) for side in relation.sides[2:]]
            answers = [self._both_signs(p) if r"\pm" in p.sides[0] + p.sides[1] else self._chain(p, False) for p in parts]
            return next((a for v in (Verdict.FAILS, Verdict.UNCHECKED) for a in answers if a.verdict is v), answers[0])
        if not relation.sides[0]:
            return self._signed_step(relation)
        plus, minus = _signs(relation)
        one = self._side(plus.sides[0])
        two = [self._side(v.sides[1]) for v in (plus, minus)]
        names = {str(s) for t in two for s in (one - t).free_symbols}
        self.state.current = _Pair(two)
        self.state.previous = names if self.state.previous == names else None
        worlds = self.worlds(names) if self._known(names) else []
        pairs = [(value_of(one, w), [value_of(t, w) for t in two]) for w in worlds]
        self._constrain([one - t for t in two])
        if pairs and all(a is not None and None not in b and any(same(a, v) for v in b) for a, b in pairs):
            return _Answer(Verdict.HOLDS)
        chosen = {n: v[0] for n, v in self.state.chosen.items() if n in names and n != str(one)}
        if chosen:
            self.state.current = _Pair([t.subs({self.state.letters.symbol(n): v for n, v in chosen.items()}) for t in two])
            tied = [c for c in self.state.constraints if {str(s) for s in c.zero.free_symbols} == {str(one)}][:-1]
            values = [value_of(t, {}) for t in self.state.current.values if not t.free_symbols]
            if tied and len(values) == 2 and all(_zero(tied[0].zero, {str(one): v}) for v in values):
                return _Answer(Verdict.HOLDS, "with " + _named(chosen))
            return _Answer(Verdict.UNCHECKED, "a relation that the statement does not give")
        if not pairs or any(a is None or None in b for a, b in pairs) or self.state.previous is None:
            return _Answer(Verdict.UNCHECKED, "a relation that the statement does not give")
        return _Answer(Verdict.FAILS, "neither sign agrees with the equation before it")

    def _signed_step(self, relation: Relation) -> _Answer:
        """``x=(6±√20)/2`` followed by ``=3±√5``."""
        before = self.state.current
        two = [self._side(v.sides[1]) for v in _signs(relation)]
        self.state.current = _Pair(two)
        if not isinstance(before, _Pair):
            raise MathsSyntaxError("± after a line without it")
        if any(v.free_symbols for v in [*before.values, *two]) and not all(
            self._identity(a - b) for a, b in zip(before.values, two, strict=True)
        ):
            raise MathsSyntaxError("numbers were put in place of letters, and the statement does not give them")
        ok = all(
            self._identity(a - b) and same(value_of(a, {}) or 0, value_of(b, {}) or 0)
            if not (a.free_symbols | b.free_symbols)
            else True
            for a, b in zip(before.values, two, strict=True)
        )
        return (
            _Answer(Verdict.HOLDS) if ok else _Answer(Verdict.FAILS, "the values with + and − are not those of the line before")
        )


_NO_CLAIM = "it states a value or an expression, and claims nothing"


def _relations(maths: str) -> list[Relation]:
    try:
        return relations_of(maths)
    except (IndexError, ValueError):
        return []


def _in_words(side: str) -> bool:
    return bool(re.search(r"\\text\{[^}]*[\u0621-\u064a]", side))


def _trigonometric() -> tuple[Any, ...]:
    import sympy  # noqa: PLC0415

    return (sympy.sin, sympy.cos, sympy.tan, sympy.sec, sympy.csc, sympy.cot)


def _absolute() -> Any:
    import sympy  # noqa: PLC0415

    return sympy.Abs


def _argument() -> Any:
    import sympy  # noqa: PLC0415

    return sympy.arg


class _Pair:
    """The two values of an expression with ±."""

    is_number = False
    is_Symbol = False
    free_symbols: frozenset[Any] = frozenset()

    def __init__(self, values: list[Any]) -> None:
        self.values = values


def _signs(relation: Relation) -> list[Relation]:
    if not any(r"\pm" in s for s in relation.sides):
        return [relation]
    return [Relation([s.replace(r"\pm", sign) for s in relation.sides], relation.signs, relation.text) for sign in "+-"]


def _truth(values: list[Any], signs: list[str], world: World) -> bool:
    numbers = [value_of(v, world) for v in values]
    if any(n is None for n in numbers):
        return False
    return all(compare(a, sign, b) for a, sign, b in zip(numbers, signs, numbers[1:], strict=False))


def _zero(expression: Any, world: World) -> bool:
    value = value_of(expression, world)
    return value is not None and bool(abs(value) < 1e-9)


def _equivalent_factor(one: Any, two: Any) -> bool:
    import sympy  # noqa: PLC0415

    ratio = sympy.simplify(one / two) if two != 0 else None
    return ratio is not None and ratio.is_number and ratio != 0


def _divides(factor: Any, product: Any) -> bool:
    import sympy  # noqa: PLC0415

    return any(_equivalent_factor(factor, f) for f in sympy.Mul.make_args(sympy.factor(product)) if f.free_symbols)


def _short(value: Any) -> str:
    import mpmath  # noqa: PLC0415

    return str(mpmath.nstr(value if not is_real(value) else mpmath.re(value), 6))


def _named(values: dict[str, Any]) -> str:
    return ", ".join(f"{name}={str(value)[:18]}" for name, value in values.items())
