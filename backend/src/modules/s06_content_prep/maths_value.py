"""Read the LaTeX of page records as sympy expressions.

Used only to check a record: a line that does not hold points at a misread symbol or at an error in the book itself.
Anything that is not understood raises `MathsSyntaxError` with the reason, and the caller must count it as not checked.

What is read: arithmetic with implied products, powers and roots, the trigonometric functions and their inverses,
logarithms to any base, absolute value or modulus, `Arg`, the conjugate, the imaginary unit `i`, degrees, units
(dropped; `rad` is 1), limits, functions defined by cases, `f(a)`, `f'(a)`, `dy/dx`, `d/dx(...)` and greek or indexed letters.
"""

import re
from collections.abc import Callable
from typing import Any, Protocol

from .latex_commands import GREEK

_TOKEN = re.compile(r"\\[a-zA-Z]+|\\[,;:!> {}|%]|\d+(?:\.\d+)?|[a-zA-Z]|'+|\S")
_TRIGONOMETRIC = {"sin", "cos", "tan", "sec", "csc", "cot"}
_FUNCTIONS = _TRIGONOMETRIC | {"ln", "log", "exp", "arcsin", "arccos", "arctan"}
_SKIP = {r"\left", r"\right", r"\,", r"\;", r"\:", r"\!", r"\>", r"\ ", r"\quad", r"\qquad", r"\%", r"\displaystyle"}
_LOOKS_ONLY = {r"\cancel", r"\bcancel", r"\xcancel", r"\boldsymbol", r"\mathbf", r"\mathrm", r"\mathit", r"\boxed", r"\bold"}
_GREEK = {"\\" + name for name in GREEK if name != "pi"}
_NEAR = "1/1000000000000000000000000"
"""How far from its point a limit is taken. Used with 60 digits, the error is far below what is compared."""

UNIT = re.compile(
    r"\s*(?:(?:rad|radian|km|cm|mm|m|kg|g|s|min|h|in|ft|JD|L|C|F|N|J|W)"
    r"(?:\s*/\s*(?:rad|km|cm|mm|m|kg|g|s|min|h|in|ft|L))?|cm rad)\s*"
)


class MathsSyntaxError(ValueError):
    """The text is outside what can be read. The message is the reason, in words for a person."""


class Scope(Protocol):
    """What the letters mean where the maths stands."""

    def symbol(self, name: str) -> Any: ...

    def call(self, name: str, primes: int, argument: Any) -> Any | None:
        """Value of a function that was defined before; None when ``name`` is not one."""

    def is_function(self, name: str) -> bool: ...

    def differentiate(self, expression: Any, variable: str) -> Any: ...

    def derivative(self, name: str, variable: str, order: int) -> Any: ...

    def saw(self, value: Any) -> None:
        """Told of every number, bracket and fraction that has a value of its own."""


class PlainScope:
    """Letters are positive numbers, and nothing is defined."""

    def symbol(self, name: str) -> Any:
        import sympy  # noqa: PLC0415

        return sympy.Symbol(name, positive=True)

    def call(self, name: str, primes: int, argument: Any) -> Any | None:
        return None

    def is_function(self, name: str) -> bool:
        return False

    def differentiate(self, expression: Any, variable: str) -> Any:
        import sympy  # noqa: PLC0415

        return sympy.diff(expression, self.symbol(variable))

    def derivative(self, name: str, variable: str, order: int) -> Any:
        raise MathsSyntaxError(f"d{name}/d{variable} without a relation")

    def saw(self, value: Any) -> None:
        return None


def strip_units(text: str) -> str:
    """Leave out units and the words written upright; `rad` is the number 1."""
    text = re.sub(r"\^\{?\\circ\}?\s*\\text\{\s*[CF]\s*\}", "", text)
    text = re.sub(r"_\s*(\{?)\s*\\(?:text|mathrm)\{\s*([a-zA-Z0-9, ]+?)\.?\s*\}\s*(\}?)", _index, text)

    def unit(match: re.Match[str]) -> str:
        if UNIT.fullmatch(match[1]):
            return " "
        name = match[1].strip()
        if name in ("Arg", "arg"):
            return r"\Arg "
        raise MathsSyntaxError(f"words inside the maths: {name[:20]}")

    # One level of braces may stand inside, as in \mathrm{g\ H_{2}O}: that is no unit of this list, so it is refused.
    inside = r"((?:[^{}]|\{[^{}]*\})*)"
    text = re.sub(rf"\\(?:text|mathrm|operatorname)\{{{inside}\}}(?:\^\{{?\d\}}?)?(?:\s*/\s*(?=\\text))?", unit, text)
    if left := re.search(r"\\(?:text|mathrm|operatorname)\s*\{(.{0,20})", text):
        raise MathsSyntaxError(f"words inside the maths: {left[1]}")
    return text


def _index(match: re.Match[str]) -> str:
    """Words in a subscript are part of the letter's name: ``v_{\\text{max}}`` is ``v_{max}``."""
    if bool(match[1]) != bool(match[3]):
        return match[0]
    return f"_{{{match[2]}}}"


class _Parser:
    def __init__(self, text: str, scope: Scope) -> None:
        text = re.sub(r"\\operatorname\{\s*([Aa]rg)\s*\}", r"\\text{\1}", text)
        self.tokens = [t for t in _TOKEN.findall(strip_units(text)) if t not in _SKIP]
        self.at = 0
        self.scope = scope
        self.bars = 0

    def peek(self, ahead: int = 0) -> str:
        index = self.at + ahead
        return self.tokens[index] if index < len(self.tokens) else ""

    def take(self, expected: str = "") -> str:
        token = self.peek()
        if not token or (expected and token != expected):
            raise MathsSyntaxError(f"expected {expected or 'more'}, found {token or 'the end'}")
        self.at += 1
        return token

    # --- sums, products, powers

    def expression(self) -> Any:
        value = self.term()
        while self.peek() in ("+", "-"):
            minus = self.take() == "-"
            term = self.term()
            value = value - term if minus else value + term
        return value

    def _sign(self) -> bool:
        negative = False
        while self.peek() in ("+", "-"):
            negative ^= self.take() == "-"
        return negative

    def term(self) -> Any:
        negative = self._sign()
        value = self.factor()
        while True:
            if self.peek() in (r"\times", r"\cdot", r"\div", "/"):
                divide = self.take() in (r"\div", "/")
                minus = self._sign()
                other = -self.factor() if minus else self.factor()
                value = value / other if divide else value * other
            elif self._starts_factor():
                value *= self.factor()
            else:
                return -value if negative else value

    def _starts_factor(self) -> bool:
        token = self.peek()
        if token == "|":
            return self.bars == 0
        if token in ("(", "[", "{", r"\frac", r"\dfrac", r"\tfrac", r"\sqrt", r"\pi", r"\lim", r"\Arg", r"\bar", r"\overline"):
            return True
        if token in _GREEK or token in _LOOKS_ONLY or re.fullmatch(r"\d.*|[a-zA-Z]", token):
            return True
        return token.startswith("\\") and token[1:] in _FUNCTIONS

    def group(self) -> Any:
        if self.peek() == "{":
            self.take()
            value = self.expression()
            self.take("}")
            return value
        return self.atom()

    def _group_text(self) -> str:
        """The tokens of a braces group, or of one token, as text."""
        if self.peek() != "{":
            return self.take()
        self.take()
        depth = 1
        parts: list[str] = []
        while True:
            token = self.take()
            depth += {"{": 1, "}": -1}.get(token, 0)
            if depth == 0:
                return "".join(parts)
            parts.append(token)

    def factor(self) -> Any:
        import sympy  # noqa: PLC0415

        value = self.atom()
        while self.peek() == "^":
            self.take()
            if self.peek() == r"\circ":
                self.take()
                value = value * sympy.pi / 180
            elif [self.peek(), self.peek(1), self.peek(2)] == ["{", r"\circ", "}"]:
                self.at += 3
                value = value * sympy.pi / 180
            else:
                value = _power(value, self.group())
        if value.is_number:
            self.scope.saw(value)
        return value

    def atom(self) -> Any:
        import sympy  # noqa: PLC0415

        token = self.take()
        if token in ("(", "[", "{"):
            bars, self.bars = self.bars, 0
            value = self.expression()
            self.take({"(": ")", "[": "]", "{": "}"}[token])
            self.bars = bars
            return value
        if token == "|":
            self.bars += 1
            value = sympy.Abs(self.expression())
            self.take("|")
            self.bars -= 1
            return value
        if re.fullmatch(r"\d.*", token):
            return sympy.Rational(token)
        if token == r"\pi":
            return sympy.pi
        if token == "e":
            return sympy.E
        if token == "i":
            return sympy.I
        if token == r"\infty":
            raise MathsSyntaxError("infinity is not a number to compute with")
        if token in _LOOKS_ONLY:
            return self.group()
        if token == r"\sqrt":
            index: Any = sympy.Integer(2)
            if self.peek() == "[":
                self.take()
                index = self.expression()
                self.take("]")
            return _power(self.group(), 1 / index)
        if token in (r"\frac", r"\dfrac", r"\tfrac"):
            return self._fraction()
        if token in (r"\bar", r"\overline"):
            return sympy.conjugate(self.group())
        if token == r"\Arg":
            return sympy.arg(self.factor())
        if token == r"\lim":
            return self._limit()
        if token.startswith("\\") and token[1:] in _FUNCTIONS:
            return self._function(token[1:])
        if token in (r"\begin", r"\end"):
            raise MathsSyntaxError("a layout inside the line")
        if token == r"\Delta" and re.fullmatch(r"[a-z]", self.peek()):
            return self.scope.symbol("Delta " + self.take())
        if token in _GREEK or re.fullmatch(r"[a-zA-Z]", token):
            return self._letter(token.lstrip("\\"))
        raise MathsSyntaxError(f"cannot read {token}")

    # --- letters and functions

    def _letter(self, name: str) -> Any:
        if self.peek() == "_":
            self.take()
            name += "_" + self._group_text()
        primes = len(self.take()) if self.peek().startswith("'") else 0
        if self.peek() == "(" and (primes or self.scope.is_function(name)):
            self.take()
            argument = self.expression()
            self.take(")")
            value = self.scope.call(name, primes, argument)
            if value is None:
                raise MathsSyntaxError(f"the function {name} is not given")
            return value
        if self.peek() == "(" and name in ("f", "g"):
            raise MathsSyntaxError(f"the function {name} is not given")
        if self.peek() == "(" and re.fullmatch("[a-zA-Z]", self.peek(1)) and self.peek(2) == ")" and self.peek(1) in "xtp":
            if name not in ("x", "t", "p", "y"):
                raise MathsSyntaxError(f"the function {name} is not given")
        return self.scope.symbol(name + "'" * primes)

    def _fraction(self) -> Any:
        start = self.at
        top, bottom = self._group_text(), self._group_text()
        letter = r"(\\?[a-zA-Z]+)"
        if (over := re.fullmatch(r"d([a-z])", bottom)) and top == "d":
            return self.scope.differentiate(self.factor(), over[1])
        if (over := re.fullmatch(r"d([a-z])", bottom)) and (name := re.fullmatch("d" + letter, top)):
            if len(name[1]) == 1 or name[1] in _GREEK:
                return self.scope.derivative(name[1].lstrip("\\"), over[1], 1)
        if (over := re.fullmatch(r"d([a-z])\^\{?2\}?", bottom)) and (name := re.fullmatch(r"d\^\{?2\}?" + letter, top)):
            return self.scope.derivative(name[1].lstrip("\\"), over[1], 2)
        self.at = start
        value = self.group()
        return value / self.group()

    def _limit(self) -> Any:
        import sympy  # noqa: PLC0415

        self.take("_")
        text = self._group_text()
        match = re.fullmatch(r"(\\Delta ?[a-z]|[a-zA-Z]|\\theta)\\(?:to|rightarrow)(.+?)(?:\^\{?([+-])\}?)?", text)
        if not match:
            raise MathsSyntaxError("a limit whose point cannot be read")
        name = match[1].replace(r"\Delta", "Delta ").replace("\\", "")
        variable = self.scope.symbol(name)
        body = self.term()
        if match[2].lstrip("+-") == r"\infty":
            return body.subs(variable, (-1 if match[2].startswith("-") else 1) / sympy.Rational(_NEAR))
        point = _Parser(match[2], self.scope).whole()
        near = sympy.Rational(_NEAR)
        right, left = (body.subs(variable, point + side * near) for side in (1, -1))
        if match[3]:
            return right if match[3] == "+" else left
        if not right.free_symbols:
            one, two = (complex(sympy.N(v, 40)) for v in (right, left))
            if abs(one - two) > 1e-6 * max(1.0, abs(one)):
                raise MathsSyntaxError("the limits from the two sides differ")
        return right

    def _function(self, name: str) -> Any:
        import sympy  # noqa: PLC0415

        base: Any = sympy.Integer(10)
        power: Any = None
        while self.peek() in ("^", "_"):
            if self.take() == "^":
                power = self.group()
            else:
                base = self.group()
        argument = self._argument(name)
        if name in _TRIGONOMETRIC and power == -1:
            name, power = "a" + name, None
        if name.startswith("arc"):
            name = "a" + name[3:]
        if name == "log":
            value = sympy.log(argument) / sympy.log(base)
        else:
            value = getattr(sympy, name)(argument)
        return value if power is None else value**power

    def _argument(self, name: str) -> Any:
        """`\\sin 2x`, `\\sin(x+1)`, `\\sin 2(\\pi/6)`; in `\\sin x(...)` the brackets are the next factor."""
        negative = self._sign() if self.peek() in ("+", "-") else False
        first = self.peek()
        value: Any = None
        while True:
            token = self.peek()
            lettered = value is not None and not value.is_number
            if value is None:
                usable = self._starts_factor()
            elif re.fullmatch(r"\d.*|[a-zA-Z]", token) or token in _GREEK or token == r"\pi":
                usable = first not in ("(", "[", "|", r"\frac")
            else:
                usable = token in ("(", r"\frac", r"\sqrt") and not lettered and re.fullmatch(r"\d.*", first) is not None
            if token == r"\frac" and self.peek(1) == "{" and self.peek(2) == "d" and value is not None:
                usable = False
            if not usable:
                break
            factor = self.factor()
            value = factor if value is None else value * factor
            if first in ("(", "[", "|") or (first.startswith("\\") and first[1:] in _FUNCTIONS):
                break
        if value is None:
            raise MathsSyntaxError(f"{name} has no argument")
        return -value if negative else value

    def whole(self) -> Any:
        value = self.expression()
        if self.peek():
            raise MathsSyntaxError(f"cannot read {self.peek()}")
        return value


def _power(base: Any, exponent: Any) -> Any:
    """Odd roots of negative numbers are real, as in the school books."""
    if base.is_number and exponent.is_Rational and exponent.q % 2 and exponent.q > 1 and base.is_negative:
        return (-1) ** exponent.p * (-base) ** exponent
    return base**exponent


def parse_maths(text: str, scope: Scope | None = None) -> Any:
    """One expression without a relation sign, as a sympy expression."""
    scope = scope or PlainScope()
    if r"\begin{cases}" in text:
        return _cases(text, scope)
    return _Parser(text.strip(), scope).whole()


RELATION = re.compile(r"(\\stackrel\{\?\}\{(?:=|\\leq|\\geq)\}|\\leq?(?![a-z])|\\geq?(?![a-z])|\\neq?(?![a-z])|\\approx|=|<|>)")


def _cases(text: str, scope: Scope) -> Any:
    import sympy  # noqa: PLC0415

    match = re.fullmatch(r"\s*\\begin\{cases\}(.*)\\end\{cases\}\s*", text, re.DOTALL)
    if not match:
        raise MathsSyntaxError("cases inside a longer expression")
    compare: dict[str, Callable[[Any, Any], Any]] = {
        "<": sympy.Lt, ">": sympy.Gt, r"\leq": sympy.Le, r"\le": sympy.Le, r"\geq": sympy.Ge, r"\ge": sympy.Ge,
        r"\neq": sympy.Ne, r"\ne": sympy.Ne, "=": sympy.Eq,
    }  # fmt: skip
    branches = []
    for row in match[1].split(r"\\"):
        value, separator, condition = row.partition("&")
        if not separator:
            raise MathsSyntaxError("a case without a condition")
        parts = RELATION.split(condition.strip().lstrip(",").strip())
        if len(parts) < 3 or any(sign not in compare for sign in parts[1::2]):
            raise MathsSyntaxError("the condition of a case cannot be read")
        sides = [parse_maths(side, scope) for side in parts[::2]]
        tests = [compare[sign](a, b) for sign, a, b in zip(parts[1::2], sides, sides[1:], strict=False)]
        branches.append((parse_maths(value, scope), sympy.And(*tests)))
    return sympy.Piecewise(*branches)


def same_value(first: Any, second: Any, tolerance: float = 1e-9) -> bool:
    """Compare two expressions at several points where both have a value."""
    import sympy  # noqa: PLC0415

    names = sorted(first.free_symbols | second.free_symbols, key=str)
    compared = 0
    for step in range(12):
        point = {name: sympy.Rational(87 + 29 * step + 13 * i, 41 + 5 * i) for i, name in enumerate(names)}
        one, two = (complex(sympy.N(e.subs(point), 20)) for e in (first, second))
        if one != one or two != two or abs(one) > 1e200 or abs(two) > 1e200:
            continue
        compared += 1
        if abs(one - two) > tolerance * max(1.0, abs(one), abs(two)):
            return False
    if not compared:
        raise MathsSyntaxError("no point where both expressions have a value")
    return True
