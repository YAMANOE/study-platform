"""Sample values of the letters that satisfy every relation known so far.

``x^2+y^2=4`` gives points on the circle; where a line prints dy/dx, each point also gets the slope that the relation itself
has there. Letters that nothing ties down get free values, and the world remembers which (``*free``).
"""

import itertools
import random
import re
from dataclasses import dataclass, field
from typing import Any

from .maths_value import MathsSyntaxError
from .solution_letters import DIGITS, Letters, World, compare, is_real, quick, value_of

WHOLE = ("k", "n")
"""Letters that stand for a whole number, as in x=π/6+2kπ."""
_SCAN = (-7.0, 13.0, 1600)
"""Range and number of steps in which the roots of an equation in one letter are looked for (two turns of a circle)."""


@dataclass
class Constraint:
    zero: Any
    alternatives: list[Any]
    """Equations of which one holds (``x-2=0 or x+4=0``); one entry for a plain equation."""
    given: bool = False
    fixed: bool = False
    """A relation with a number put in for a letter (``y^2=4`` after ``y^2=x``): true at one moment, so not to be derived."""


@dataclass
class State:
    letters: Letters
    constraints: list[Constraint] = field(default_factory=list)
    conditions: list[Any] = field(default_factory=list)
    chosen: dict[str, list[Any]] = field(default_factory=dict)
    current: Any = None
    exact: Any = None
    inequality: list[tuple[list[Any], list[str]]] | None = None
    previous: set[str] | None = None
    """Letters of the equation on the line just before, when that line had no words."""
    rounded: list[Any] = field(default_factory=list)
    expressions: list[Any] = field(default_factory=list)
    """Expressions that the statement gives to work on, without a relation sign."""
    subject: str = ""
    """The letter that a chain of lines works out: ``r=...`` and then ``=...``."""
    concluding: bool = False
    """The line is a sentence that sums up («إذن، حلول المعادلة هي ...»)."""
    equation: Any = None
    """The last equation, as an expression that is zero."""


class Worlds:
    """The relations of one solution, and values that satisfy them."""

    def __init__(self, everything: list[str]) -> None:
        self.state = State(Letters(" ; ".join(everything)))
        self._random = random.Random(11)
        self._budget = 0
        self._worlds: dict[Any, list[World]] = {}
        self._found: dict[Any, list[Any]] = {}
        self._systems: dict[Any, list[World] | None] = {}

    def _constrain(self, zeros: list[Any], *, given: bool = False) -> None:
        import sympy  # noqa: PLC0415

        zeros = [z for z in zeros if z.free_symbols]
        if not zeros:
            return
        product = zeros[0]
        for zero in zeros[1:]:
            product = product * zero
        letters = self.state.letters
        fixed = not given and any(self._at_one_moment(product, c.zero) for c in self.state.constraints)
        if letters.complex and len(zeros) == 1 and product.has(sympy.I) and all(s.is_real for s in product.free_symbols):
            if not product.has(sympy.Abs, sympy.arg):
                real, imaginary = sympy.expand(product).as_real_imag()
                self.state.constraints += [Constraint(p, [p], given) for p in (real, imaginary) if p.free_symbols]
                return
        same = next((c for c in self.state.constraints if c.zero == product), None)
        if same is not None:
            same.alternatives = zeros if len(zeros) > 1 else same.alternatives
        else:
            movers = {*letters.dependents, *(n for names in letters.dependents.values() for n in names)}
            fixed = not given and (fixed or (len(product.free_symbols) == 1 and str(*product.free_symbols) in movers))
            self.state.constraints.append(Constraint(product, zeros, given, fixed))

    def _at_one_moment(self, new: Any, old: Any) -> bool:
        """``y^2-4`` against ``y^2-x``: the two differ only in a number and the letter it was put in for."""
        gone = old.free_symbols - new.free_symbols
        if len(gone) != 1 or new.free_symbols - old.free_symbols:
            return False
        return any(all(self._identity((old - sign * new).diff(s)) for s in new.free_symbols) for sign in (1, -1))

    # --- sample values that satisfy the constraints

    def _system(self, names: set[str], extra: dict[str, Any]) -> list[Any]:
        """Constraints tied to the letters, with those that follow for the derivatives."""
        import sympy  # noqa: PLC0415

        letters = self.state.letters
        zeros = [c.zero for c in self.state.constraints]
        fixed = [c.zero for c in self.state.constraints if c.fixed]
        wanted = set(names)
        grown = True
        used: list[Any] = []
        while grown:
            grown = False
            for zero in zeros:
                its = {str(s) for s in zero.free_symbols}
                bases = {str(d) for d in its}
                touches = its & wanted or any(
                    re.fullmatch(rf"d2?{re.escape(b)}/d\w2?|d2?\w+/d{re.escape(b)}2?", w) for b in bases for w in wanted
                )
                if zero not in used and touches:
                    used.append(zero)
                    wanted |= its
                    grown = True
        self._spread_movement(used)
        moving = {w for w in wanted if re.fullmatch(r"d2?.+/d\w2?", w)}
        for base in sorted({re.sub(r".*/d(\w)2?$", r"\1", w) for w in moving}):
            variables = {*letters.dependents, *(n for names_ in letters.dependents.values() for n in names_)}
            follows = {base, *letters.dependents.get(base, ())}
            # Left out: a relation with a letter not known to change with ``base``, such as x in y=(4-3x)^2 for dy/du.
            usable = [
                z
                for z in used
                if z not in fixed and not any("/d" in str(s) or str(s) in variables - follows for s in z.free_symbols)
            ]
            first = [letters.differentiate(z, base) for z in usable]
            first = [z for z in first if any("/d" in str(s) for s in z.free_symbols)]
            used += first
            if any(w.startswith("d2") and w.endswith(f"/d{base}2") for w in moving):
                used += [letters.differentiate(z, base) for z in first]
        for name, base in sorted({(m[1], m[2]) for w in moving if (m := re.fullmatch(r"d2?(\w+)/d(\w)2?", w))}):
            for middle in letters.dependents:
                if middle not in (base, name) and name in letters.dependents[middle]:
                    one, two = letters.derivative(name, middle, 1), letters.derivative(middle, base, 1)
                    if middle in letters.dependents.get(base, ()):
                        used.append(letters.derivative(name, base, 1) - one * two)
            if any(w == f"d2{name}/d{base}2" for w in moving):
                for middle in [m for m in letters.dependents if m != base and {name, base} <= letters.dependents[m]]:
                    # x and y both follow t: y''(x) comes from the second derivatives by t.
                    link = letters.derivative(name, middle, 1) - letters.derivative(name, base, 1) * letters.derivative(
                        base, middle, 1
                    )
                    used += [link, letters.differentiate(link, middle)]
                    for zero in [z for z in used if z not in fixed and not any("/d" in str(s) for s in z.free_symbols)]:
                        once = letters.differentiate(zero, middle)
                        used += [once, letters.differentiate(once, middle)]
        used += [letters.symbol(name) - value for name, value in extra.items()]
        return [z for z in dict.fromkeys(used) if z != 0 and not isinstance(z, sympy.logic.boolalg.BooleanAtom)]

    def _spread_movement(self, zeros: list[Any]) -> None:
        """In V=πr²h/3 with r=2h/5, r moves with h although no line prints dr/dt."""
        for base, moving in self.state.letters.dependents.items():
            for one, two in itertools.permutations(zeros, 2):
                a, b = ({str(s) for s in z.free_symbols if "/d" not in str(s)} for z in (one, two))
                shared = {n for n in (a & b) - moving - {base} if a & moving and b & moving}
                if shared and base == "t":
                    moving |= shared

    def worlds(self, names: set[str], extra: dict[str, Any] | None = None) -> list[World]:
        extra = extra or {}
        key = (
            frozenset(names),
            tuple(sorted((k, str(v)) for k, v in extra.items())),
            tuple(c.zero for c in self.state.constraints),
        )
        if key not in self._worlds:
            system = self._system(names, extra)
            found = self._solve(system, names)
            while not found and len(system) > 1 + len(extra) and len(self.state.constraints) > 1:
                # Two lines can contradict each other on purpose (another value is put in): the later ones count.
                system = system[1:]
                found = self._solve(system, names)
            self._worlds[key] = found
        return self._worlds[key]

    def _solve(self, system: list[Any], names: set[str]) -> list[World]:
        result: list[World] = []
        letters = sorted(names | {str(s) for z in system for s in z.free_symbols})
        self._budget = 260
        for _ in range(14):
            for world in self._complete({}, system, letters):
                if self._allowed(world):
                    result.append(world)
            if len(result) >= 6 or (result and not any(w.get("*free") for w in result)):
                break
        return result

    def _allowed(self, world: World) -> bool:
        for left, sign, right in self.state.conditions:
            try:
                one, two = value_of(left, world), value_of(right, world)
            except MathsSyntaxError:
                continue
            if one is None or two is None or not (is_real(one) and is_real(two)):
                continue
            if not compare(one, sign, two):
                return False
        return True

    def _complete(self, world: World, system: list[Any], letters: list[str]) -> list[World]:
        self._budget -= 1
        if self._budget < 0:
            return []
        open_, pending = [], []
        for zero in system:
            missing = [s for s in zero.free_symbols if str(s) not in world]
            if not missing:
                value = value_of(zero, world)
                if value is None or abs(value) > 1e-7:
                    return []
            else:
                pending.append((zero, missing))
        if not pending:
            rest = [name for name in letters if name not in world]
            return [{**world, **{n: self._pick(n) for n in rest}, "*free": [*world.get("*free", []), *rest]}]
        open_ = [p for p in pending if len(p[1]) == 1]
        if open_:
            zero, (letter,) = min(open_, key=lambda p: ("/d" not in str(p[1][0]), str(p[1][0])))
            roots = self._roots(zero, letter, world)
            return [w for r in roots[:8] for w in self._complete({**world, str(letter): r}, system, letters)]
        together = self._solve_together([p[0] for p in pending], world)
        if together is not None:
            return [w for t in together for w in self._complete({**world, **t}, system, letters)]
        letter = self._to_choose(pending)
        free = [*world.get("*free", []), letter]
        return self._complete({**world, letter: self._pick(letter), "*free": free}, system, letters)

    def _to_choose(self, pending: list[tuple[Any, list[Any]]]) -> str:
        """The letter to give a free value: one that the others are worked out from."""
        counts: dict[str, int] = {}
        for _, missing in pending:
            for letter in missing:
                counts[str(letter)] = counts.get(str(letter), 0) + 1
        base = {b for b in self.state.letters.dependents}
        return min(counts, key=lambda n: ("/d" in n, n not in base, n not in "xt", n in "yzCASVP", -counts[n], n))

    def _solve_together(self, zeros: list[Any], world: World) -> list[World] | None:
        """Two or three polynomial equations with as many letters, such as x^2-y^2=21 and 2xy=-20, or for A, B and C."""
        import mpmath  # noqa: PLC0415
        import sympy  # noqa: PLC0415

        if any(str(s) in world for z in zeros for s in z.free_symbols):
            return None
        key = tuple(zeros)
        if key in self._systems:
            return self._systems[key]
        self._systems[key] = found = None
        unknown = sorted({s for z in zeros for s in z.free_symbols}, key=str)
        square = len(unknown) == len(zeros) in (2, 3) and all(z.is_polynomial(*unknown) for z in zeros)
        if square and all(sympy.Poly(z, *unknown).total_degree() <= 2 for z in zeros):
            solutions = sympy.solve(zeros, unknown, dict=True)
            found = []
            for solution in solutions:
                values = {str(k): sympy.N(v, DIGITS) for k, v in solution.items()}
                real = all(v.is_number and (v.is_real or self.state.letters.complex) for v in values.values())
                if len(values) == len(unknown) and real:
                    with mpmath.workdps(DIGITS):
                        found.append({k: mpmath.mpmathify(v) for k, v in values.items()})
        self._systems[key] = found or self._coefficients(zeros)
        return self._systems[key]

    def _coefficients(self, zeros: list[Any]) -> list[World] | None:
        """2x-13=A(x+1)+B(x-2) for every x: the capitals are fixed numbers."""
        import mpmath  # noqa: PLC0415
        import sympy  # noqa: PLC0415

        for zero in zeros:
            capitals = sorted((s for s in zero.free_symbols if str(s) in "ABCDE"), key=str)
            others = zero.free_symbols - set(capitals)
            if len(capitals) < 2 or len(others) != 1:
                continue
            (x,) = others
            rows = [zero.subs(x, sympy.Rational(p, 7)) for p in (3, 10, -11, 23, 37)[: len(capitals)]]
            solution = sympy.solve(rows, capitals, dict=True)
            if solution and len(solution[0]) == len(capitals):
                with mpmath.workdps(DIGITS):
                    return [{str(k): mpmath.mpmathify(sympy.N(v, DIGITS)) for k, v in solution[0].items()}]
        return None

    def _pick(self, name: str) -> Any:
        import mpmath  # noqa: PLC0415

        with mpmath.workdps(DIGITS):
            if name in WHOLE:
                return mpmath.mpf(self._random.choice([1, 2, 3]))
            value = mpmath.mpf(self._random.randint(23, 311)) / 97 * self._random.choice((1, 1, 1, 5))
            letters = self.state.letters
            if letters.complex and not letters.symbol(name).is_real:
                return mpmath.mpc(value, mpmath.mpf(self._random.randint(23, 311)) / 89)
            return -value if self._random.random() < 0.3 else value

    def _roots(self, zero: Any, letter: Any, world: World) -> list[Any]:
        import mpmath  # noqa: PLC0415
        import sympy  # noqa: PLC0415

        def at(value: Any) -> Any | None:
            return value_of(zero, {**world, str(letter): value})

        many = self.state.letters.complex and not letter.is_real
        with mpmath.workdps(DIGITS):
            if zero.is_polynomial(letter):
                parts = [value_of(c, world) for c in sympy.Poly(zero, letter).all_coeffs()]
                while parts and (parts[0] is None or abs(parts[0]) < 1e-30):
                    parts = parts[1:]
                if len(parts) < 2 or any(p is None for p in parts):
                    return []
                try:
                    roots = mpmath.polyroots(parts, maxsteps=200, extraprec=200)
                except mpmath.libmp.libhyper.NoConvergence:
                    return []
                roots = [r if many else mpmath.re(r) for r in roots if many or abs(mpmath.im(r)) < 1e-18]
                kept: list[Any] = []
                for root in roots:
                    if all(abs(root - k) > 1e-12 for k in kept):
                        kept.append(root)
                return kept
            low, high, steps = _SCAN
            alone = zero.free_symbols == {letter}
            if alone and zero in self._found:
                return self._found[zero]
            rough = quick(zero, letter, world)
            places = [low + (high - low) * step / steps + 1e-4 for step in range(steps + 1)]
            line = [(x, rough(x)) for x in places]
            guesses: list[tuple[float, float]] = []
            for (x0, y0), (x1, y1) in zip(line, line[1:], strict=False):
                if y0 is not None and y1 is not None and (y0 < 0) != (y1 < 0) and abs(y0 - y1) < 50:
                    guesses.append((x0, x1))
            for (x0, y0), (x1, y1), (x2, y2) in zip(line, line[1:], line[2:], strict=False):
                if None not in (y0, y1, y2) and abs(y1) < 0.02 and abs(y1) <= min(abs(y0), abs(y2)) and y0 * y2 > 0:
                    guesses.append((x1, x1 + 1e-6))
            found: list[Any] = []
            for x0, x1 in guesses[:24]:
                try:
                    root = mpmath.findroot(
                        lambda v: at(v) if at(v) is not None else mpmath.mpf(1), (x0, x1), tol=1e-40, maxsteps=120
                    )
                except (ValueError, ZeroDivisionError, TypeError):
                    continue
                check = at(root)
                if is_real(root) and check is not None and abs(check) < 1e-15 and abs(root - x0) < 0.2:
                    root = mpmath.re(root)
                    if all(abs(root - f) > 1e-9 for f in found):
                        found.append(root)
            if alone:
                self._found[zero] = found
            return found

    def _identity(self, zero: Any) -> bool:
        if not zero.free_symbols:
            value = value_of(zero, {})
            return value is not None and bool(abs(value) < 1e-12)
        names = {str(s) for s in zero.free_symbols}
        hits = 0
        for _ in range(12):
            value = value_of(zero, {n: self._pick(n) for n in names})
            if value is None or (not self.state.letters.complex and not is_real(value)):
                continue
            if abs(value) > 1e-15:
                return False
            hits += 1
            if hits == 4:
                break
        return hits > 0
