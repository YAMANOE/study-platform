"""Read the LaTeX subset used in page records as sympy expressions, and check chains of equal expressions.

Only used to check a record: a chain that does not hold points at a misread symbol or at an error in the book itself.
Anything outside the subset raises `MathsSyntaxError`, and the caller must count it as not checked.
"""

import re
from dataclasses import dataclass
from typing import Any

_TOKEN = re.compile(r"\\[a-zA-Z]+|\\[,;! ]|\d+(?:\.\d+)?|[a-zA-Z]|'+|\S")
_FUNCTIONS = {"sin", "cos", "tan", "sec", "csc", "cot", "ln", "log"}
_SKIP = {r"\left", r"\right", r"\,", r"\;", r"\!", r"\ "}


class MathsSyntaxError(ValueError):
    """The text is outside the supported subset."""


class _Parser:
    def __init__(self, text: str) -> None:
        self.tokens = [t for t in _TOKEN.findall(text) if t not in _SKIP]
        self.at = 0

    def peek(self, ahead: int = 0) -> str:
        index = self.at + ahead
        return self.tokens[index] if index < len(self.tokens) else ""

    def take(self, expected: str = "") -> str:
        token = self.peek()
        if not token or (expected and token != expected):
            raise MathsSyntaxError(f"expected {expected or 'more'}, found {token or 'the end'}")
        self.at += 1
        return token

    def expression(self) -> Any:
        negative = self._sign()
        value = self.term()
        value = -value if negative else value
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
        value = self.factor()
        while True:
            if self.peek() in (r"\times", r"\cdot", r"\div", "/"):
                divide = self.take() in (r"\div", "/")
                negative = self._sign()
                other = -self.factor() if negative else self.factor()
                value = value / other if divide else value * other
            elif self._starts_factor():
                value *= self.factor()
            else:
                return value

    def _starts_factor(self, simple: bool = False) -> bool:
        token = self.peek()
        if simple and self.tokens[self.at : self.at + 4] == [r"\frac", "{", "d", "}"]:
            return False
        if token in (r"\frac", r"\sqrt", r"\pi", "(", "{") or re.fullmatch(r"\d.*|[a-zA-Z]", token):
            return True
        return not simple and token[1:] in _FUNCTIONS and token.startswith("\\")

    def group(self) -> Any:
        if self.peek() == "{":
            self.take()
            value = self.expression()
            self.take("}")
            return value
        return self.atom()

    def factor(self) -> Any:
        import sympy  # noqa: PLC0415

        value = self.atom()
        while self.peek() == "^":
            self.take()
            if self.peek() == r"\circ":
                self.take()
                value = value * sympy.pi / 180
            elif self.peek() == "{" and self.peek(1) == r"\circ":
                self.at += 3
                value = value * sympy.pi / 180
            else:
                value = value ** self.group()
        return value

    def atom(self) -> Any:
        import sympy  # noqa: PLC0415

        token = self.take()
        if token == "(":
            value = self.expression()
            self.take(")")
            return value
        if token == "{":
            value = self.expression()
            self.take("}")
            return value
        if re.fullmatch(r"\d.*", token):
            return sympy.Rational(token)
        if token == r"\pi":
            return sympy.pi
        if token == "e":
            return sympy.E
        if token == r"\sqrt":
            index: Any = 2
            if self.peek() == "[":
                self.take()
                index = self.expression()
                self.take("]")
            return self.group() ** (1 / sympy.sympify(index))
        if token == r"\frac":
            if self.tokens[self.at : self.at + 5] and "".join(self.tokens[self.at : self.at + 5]) == "{d}{d":
                self.at += 5
                name = self.take()
                self.take("}")
                return sympy.diff(self.factor(), sympy.Symbol(name, positive=True))
            top = self.group()
            return top / self.group()
        if token.startswith("\\") and token[1:] in _FUNCTIONS:
            return self._function(token[1:])
        if token == "d" and re.fullmatch(r"[a-z]", self.peek()):
            raise MathsSyntaxError("a differential on its own")
        if re.fullmatch(r"[a-zA-Z]", token) and self.peek() not in ("'", "_"):
            return sympy.Symbol(token, positive=True)
        raise MathsSyntaxError(f"cannot read {token}")

    def _function(self, name: str) -> Any:
        import sympy  # noqa: PLC0415

        base: Any = 10
        power: Any = None
        while self.peek() in ("^", "_"):
            if self.take() == "^":
                power = self.group()
            else:
                base = self.group()
        if self.peek() == "(":
            argument = self.factor()
        elif self.peek()[1:] in _FUNCTIONS and self.peek().startswith("\\"):
            argument = self.factor()
        else:
            if not self._starts_factor(simple=True):
                raise MathsSyntaxError(f"{name} has no argument")
            argument = self.factor()
            while self._starts_factor(simple=True):
                argument *= self.factor()
        value = sympy.log(argument) / sympy.log(base) if name == "log" else getattr(sympy, name)(argument)
        return value if power is None else value**power


def parse_maths(text: str) -> Any:
    """One expression without an equals sign, as a sympy expression."""
    parser = _Parser(text.replace(r"\right|", "").strip())
    value = parser.expression()
    if parser.peek():
        raise MathsSyntaxError(f"cannot read {parser.peek()}")
    return value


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


@dataclass(frozen=True)
class ChainResult:
    checked: list[str]
    failed: list[str]
    skipped: list[str]


_NAMED = re.compile(r"^([a-zA-Z])('*)\((.+)\)$")


def check_chain(lines: list[tuple[str, str]]) -> ChainResult:
    """Follow `(id, maths)` lines of one solution: each `=` must hold, and f'(x) must be the derivative of f(x).

    The left side of a new line (`x = 2`, `3x^2 - 12 = 0`) may be a name or an equation to solve, so it is compared only
    when it is a named function or holds a derivative sign.
    """
    import sympy  # noqa: PLC0415

    defined: dict[str, tuple[Any, Any]] = {}
    current: Any = None
    checked: list[str] = []
    failed: list[str] = []
    skipped: list[str] = []
    for key, text in lines:
        parts = [p.strip() for p in text.split("=")]
        if len(parts) == 1:
            current = None
            skipped.append(key)
            continue
        value = current if parts[0] == "" else None
        parts = parts[1:] if parts[0] == "" else parts
        named = _NAMED.match(parts[0]) if value is None else None
        links = 0
        try:
            if named and named[1] not in "xyt":
                argument = parse_maths(named[3])
                if named[1] in defined:
                    variable, body = defined[named[1]]
                    value = sympy.diff(body, variable, len(named[2])).subs(variable, argument)
                elif not named[2] and argument.is_Symbol:
                    defined[named[1]] = (argument, parse_maths(parts[1]))
                parts = parts[1:]
            elif value is None and r"\frac{d}{d" not in parts[0]:
                parts = parts[1:]
            for part in parts:
                new = parse_maths(part)
                if value is not None:
                    links += 1
                    if not same_value(value, new):
                        if new.free_symbols < value.free_symbols:
                            raise MathsSyntaxError("numbers were put in place of letters")
                        failed.append(key)
                value = new
            (checked if links else skipped).append(key)
            current = value
        except (MathsSyntaxError, TypeError, ValueError):
            skipped.append(key)
            current = None
    return ChainResult(checked, failed, skipped)
