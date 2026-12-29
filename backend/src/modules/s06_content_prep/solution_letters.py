"""What the letters, functions and derivatives of a printed solution stand for, and their values at many digits."""

import re
from typing import Any

from .maths_value import MathsSyntaxError, parse_maths

DIGITS = 50
_TOLERANCE = 1e-9

World = dict[str, Any]
"""A value for every letter."""


class Letters:
    """The scope of one solution: what its letters, functions and derivatives stand for."""

    def __init__(self, everything: str) -> None:
        plain = re.sub(r"\\text\{[^}]*\}|\\[a-zA-Z]+", " ", everything)
        self.complex = bool(re.search(r"(?<![a-zA-Z])i(?![a-zA-Z])|[xy]i|iy|\bi\b", plain)) or r"\text{Arg}" in everything
        self.functions: dict[str, tuple[str, Any]] = {}
        self.loose: set[str] = set()
        """Functions that a sentence of the solution defined, not the statement."""
        self.numbers: list[Any] = []
        self.dependents: dict[str, set[str]] = {}
        for name, base in re.findall(r"\\frac\{d(?:\^\{?2\}?)?(\\?[a-zA-Z]+)\}\{d([a-z])", everything):
            self.dependents.setdefault(base, set()).add(name.lstrip("\\"))
        self.rooted = r"\sqrt{z}" in everything
        self.alone = not re.search(r"(?<![a-zA-Z])y(?![a-zA-Z])", plain)
        """No y beside x: x itself may be a complex root."""
        lone = {n for n in "xyz" if re.search(rf"(?<![a-zA-Z]){n}(?![a-zA-Z])", plain)}
        self.plane = (
            self.complex and not self.rooted and (lone == set("xyz") or bool(re.search(r"z\s*=\s*x\s*\+|iy|yi", plain)))
        )

    def symbol(self, name: str) -> Any:
        import sympy  # noqa: PLC0415

        if name == "z" and self.complex and not self.plane and self.rooted:
            raise MathsSyntaxError("a complex root, which has two values")
        if name == "z" and self.plane:
            return sympy.Symbol("x", real=True) + sympy.I * sympy.Symbol("y", real=True)
        if self.complex and (name[0] in "zw" or (name == "x" and self.alone)):
            return sympy.Symbol(name)
        return sympy.Symbol(name, real=True)

    def is_function(self, name: str) -> bool:
        return any(key.rstrip("'") == name for key in self.functions)

    def call(self, name: str, primes: int, argument: Any) -> Any | None:
        import sympy  # noqa: PLC0415

        for known in range(primes, -1, -1):
            found = self.functions.get(name + "'" * known)
            if found is not None:
                variable = self.symbol(found[0])
                value = found[1]
                if primes > known:
                    value = sympy.diff(value, variable, primes - known)
                return value.subs(variable, argument)
        return None

    def differentiate(self, expression: Any, variable: str) -> Any:
        import sympy  # noqa: PLC0415

        total = sympy.diff(expression, self.symbol(variable))
        for letter in expression.free_symbols:
            name = str(letter)
            if name != variable and self._moves(name, variable):
                total += sympy.diff(expression, letter) * self.derivative(name, variable, 1)
        return total

    def _moves(self, name: str, variable: str) -> bool:
        inner = re.fullmatch(r"d(\w+)/d(\w)", name)
        if inner:
            return inner[2] == variable or variable in self.dependents
        return name in self.dependents.get(variable, ())

    def derivative(self, name: str, variable: str, order: int) -> Any:
        import sympy  # noqa: PLC0415

        inner = re.fullmatch(r"d(\w+)/d(\w)", name)
        if inner:  # the derivative of a derivative
            if inner[2] == variable:
                return self.derivative(inner[1], variable, 2)
            return self.derivative(inner[1], inner[2], 2) * self.derivative(inner[2], variable, 1)
        text = f"d{name}/d{variable}" if order == 1 else f"d2{name}/d{variable}2"
        return sympy.Symbol(text, real=True)

    def saw(self, value: Any) -> None:
        if value not in self.numbers:
            self.numbers.append(value)


# --- numbers -------------------------------------------------------------------------------------------------------------

_COMPILED: dict[Any, Any] = {}


def value_of(expression: Any, world: World) -> Any | None:
    """Value at 50 digits, or None where the expression has none."""
    import mpmath  # noqa: PLC0415
    import sympy  # noqa: PLC0415

    letters = sorted(expression.free_symbols, key=str)
    if any(str(s) not in world for s in letters):
        raise MathsSyntaxError(f"nothing is known of {', '.join(str(s) for s in letters if str(s) not in world)}")
    key = (expression, tuple(letters))
    with mpmath.workdps(DIGITS):
        try:
            if key not in _COMPILED:
                if len(_COMPILED) > 5000:
                    _COMPILED.clear()
                _COMPILED[key] = sympy.lambdify(letters, expression, modules=[{"atan2": mpmath.atan2}, "mpmath"])
            result = mpmath.mpmathify(_COMPILED[key](*[world[str(s)] for s in letters]))
        except (ZeroDivisionError, ValueError, TypeError, OverflowError, NameError, KeyError, AttributeError):
            return None
        if mpmath.isnan(result) or mpmath.isinf(result) or abs(result) > 1e60:
            return None
        return result


def quick(expression: Any, letter: Any, world: World) -> Any:
    """A function of one float, fast and rough, for looking where the roots are."""
    import cmath  # noqa: PLC0415

    import sympy  # noqa: PLC0415

    others = sorted((s for s in expression.free_symbols if s != letter), key=str)
    names = {
        "sec": lambda v: 1 / cmath.cos(v),
        "csc": lambda v: 1 / cmath.sin(v),
        "cot": lambda v: 1 / cmath.tan(v),
        "sign": lambda v: (v.real > 0) - (v.real < 0),
        "arg": cmath.phase,
        "conjugate": lambda v: complex(v).conjugate(),
        "re": lambda v: complex(v).real,
        "im": lambda v: complex(v).imag,
        "Abs": abs,
        "atan2": lambda a, b: cmath.phase(complex(b.real, a.real)),
    }
    function = sympy.lambdify([letter, *others], expression, modules=[names, "cmath"])
    values = [complex(world[str(s)]) if not is_real(world[str(s)]) else float(world[str(s)].real) for s in others]

    def at(x: float) -> float | None:
        try:
            y = complex(function(x, *values))
        except (ZeroDivisionError, ValueError, TypeError, OverflowError, NameError):
            return None
        return y.real if y == y and abs(y.imag) <= 1e-9 * max(1.0, abs(y)) else None

    return at


def same(one: Any, two: Any, slack: float = 0.0) -> bool:
    return bool(abs(one - two) <= max(slack, _TOLERANCE * max(1.0, float(abs(one)), float(abs(two)))))


def is_real(value: Any) -> bool:
    return bool(abs(getattr(value, "imag", 0)) <= 1e-18 * max(1.0, float(abs(value))))


POWER_OF_TEN = r"\s*\\(?:times|cdot)\s*10\s*\^\s*(?:\{\s*(-?\d+)\s*\}|(\d))"
_ONE_NUMBER = re.compile(
    rf"\s*-?\d*(?:\.(\d+))?(?:{POWER_OF_TEN})?\s*(?:\^\{{?\\circ\}}?|\\(?:text|mathrm)\{{.*\}}(?:\^\{{?-?\d\}}?)?)*\s*"
)


def rounding(side: str) -> float | None:
    """Half a unit of the last printed place, when the side holds a decimal number or is one whole number.

    ``1.73\\times 10^{-2}`` is printed to 0.0001, so its half unit is 0.00005 and not 0.005. In a longer side the half unit
    of each decimal number is carried through to the value of the side: ``6.7/10`` is known to 0.005.
    """
    if re.search(r"\d", side) and (one := _ONE_NUMBER.fullmatch(side)):
        return 0.51 * 10.0 ** (int(one[2] or one[3] or 0) - len(one[1] or ""))
    decimals = list(re.finditer(r"\d+\.(\d+)", side))
    if not decimals:
        return None
    printed = 0.51 * 10.0 ** -min(len(d[1]) for d in decimals)
    carried = _carried(side, decimals)
    if carried is None:
        powers = [int(a or b) for a, b in re.findall(POWER_OF_TEN, side)]
        return printed * 10.0 ** min([0, *powers])
    return min(printed, carried)


def _carried(side: str, decimals: list[re.Match[str]]) -> float | None:
    """How far the side moves when each of its decimal numbers moves by half a unit of its last place."""
    try:
        middle = value_of(parse_maths(side), {})
        total = 0.0
        for number in decimals:
            moved = float(number[0]) + 0.51 * 10.0 ** -len(number[1])
            other = value_of(parse_maths(f"{side[: number.start()]}{moved:.12f}{side[number.end() :]}"), {})
            if middle is None or other is None:
                return None
            total += float(abs(other - middle))
        return total
    except MathsSyntaxError:
        return None


def compare(one: Any, sign: str, two: Any) -> bool:
    import mpmath  # noqa: PLC0415

    equal = same(one, two)
    a, b = mpmath.re(one), mpmath.re(two)
    return bool(
        {
            "=": equal, r"\neq": not equal, r"\ne": not equal, "<": a < b and not equal, ">": a > b and not equal,
            r"\leq": a < b or equal, r"\le": a < b or equal, r"\geq": a > b or equal, r"\ge": a > b or equal,
        }[sign]
    )  # fmt: skip
