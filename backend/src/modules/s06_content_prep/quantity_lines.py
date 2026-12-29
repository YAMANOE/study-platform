"""Follow the lines of a physics or chemistry solution with their units.

A letter is a quantity here: ``m=20\\text{ kg}`` ties m to 20 kg, and ``=20\\times 4200\\times 50`` after ``Q=mc\\Delta T`` is
compared with what the letters give, in value and in unit. The rules, in the order of what matters:

- ``holds`` is said only when every link of the line was compared, and every unit it prints was compared with a unit that comes
  from somewhere else: the letters, the units of the line itself, or the given quantities whose numbers the line repeats.
- ``does not hold`` is said only when nothing had to be guessed (such as ``c`` for the only ``c_w`` that is given).
- everything else cannot be checked, with the reason. A law (``Q=mc\\Delta T``) is taken from the book and is not checked.

A number that ends a line may be rounded: it is right within half a unit of its last printed place. A side with several
numbers has nothing to round and must be equal.
"""

import itertools
import math
import re
from dataclasses import dataclass, field

from .maths_value import MathsSyntaxError
from .quantity_text import Node, printed_number, read_side
from .quantity_units import Dimension, Unit, agree, dimension_of, shown
from .solution_relations import Relation

_EXACT = 1e-9
_HALF = 1.01
"""A printed 0.5 of the last place may be rounded either way."""
_MOST = 48
"""Ways to read the letters of a side that are tried."""


@dataclass(frozen=True)
class Quantity:
    size: float
    """In kg, m, s, K, mol, A."""
    dimension: Dimension | None = ()
    """None: a bare number whose unit is not known, or a zero, which fits every unit."""
    scale: str = ""
    guessed: bool = False
    """A letter was read as another one, such as c for c_w."""
    half: float = 0.0
    """How far the exact value may be from this one, when it is one printed number."""


@dataclass
class Side:
    text: str
    node: Node
    typed: list[Quantity] = field(default_factory=list)
    """Its values with units, when all its letters are known; more than one when a letter was printed rounded before."""
    missing: list[str] = field(default_factory=list)
    """Letters that nothing is known of."""
    raw: list[float] = field(default_factory=list)
    """Its values when every unit is left out and every letter stands for its number in kg, m, s."""

    @property
    def numbers(self) -> list[Node]:
        return _loose(self.node)

    @property
    def bare(self) -> bool:
        return not any(n.kind == "name" or _is_dimension(n) for n in self.node.walk())

    @property
    def prints_unit(self) -> bool:
        return any(_is_dimension(n) for n in self.node.walk())

    @property
    def single(self) -> Node | None:
        return printed_number(self.node)

    @property
    def only_name(self) -> str:
        return self.node.name if self.node.kind == "name" else ""


class _Mixed(Exception):
    """Units that cannot be added, or a bare number beside a quantity."""


@dataclass(frozen=True)
class Outcome:
    """Of one link, or of one relation: ok, bad or open."""

    kind: str
    reason: str = ""


OK, OPEN, BAD = "ok", "open", "bad"
_BEFORE = "the line before"
_LAW = "a relation that the statement does not give"
NO_UNIT = "the numbers agree, but the printed unit could not be compared with anything"


def _is_dimension(node: Node) -> bool:
    return node.kind == "unit" and node.unit is not None and (bool(node.unit.dimension) or node.unit.size == 0.01)


def _loose(node: Node) -> list[Node]:
    """Numbers without a unit of their own that could stand for a quantity: not exponents, factors 1/2 and arguments."""
    if node.kind == "number":
        return [node] if node.half and node.value != 1 else []
    if node.kind == "*" and node.parts[1].kind == "unit":
        return [] if node.parts[0].kind == "number" else _loose(node.parts[0])
    if node.kind == "/" and all(p.kind == "number" and p.value in (1, 2, 3, 4) for p in node.parts):
        return []
    if node.kind == "^":
        return _loose(node.parts[0])
    if node.kind == "call" and node.name in ("sin", "cos", "tan"):
        return []
    return [n for part in node.parts for n in _loose(part)]


# --- computing -------------------------------------------------------------------------------------------------------------


def _powers(dimension: Dimension, factor: float) -> dict[tuple[str, str], float]:
    return {key: power * factor for key, power in dimension}


def _times(one: Quantity, two: Quantity, sign: int = 1) -> Quantity:
    if sign < 0 and two.size == 0:
        raise MathsSyntaxError("a division by zero")
    size = one.size * two.size if sign > 0 else one.size / two.size
    guessed = one.guessed or two.guessed
    if one.dimension is None or two.dimension is None:
        return Quantity(size, None, guessed=guessed)
    total = _powers(one.dimension, 1)
    for key, power in _powers(two.dimension, sign).items():
        total[key] = total.get(key, 0) + power
    # 20 °C times the number 1 is still a temperature on its scale.
    scale = one.scale if not two.dimension else two.scale if not one.dimension and sign > 0 else ""
    return Quantity(size, dimension_of(total), scale, guessed)


def _plus(one: Quantity, two: Quantity, sign: int) -> Quantity:
    guessed = one.guessed or two.guessed
    if {one.scale, two.scale} == {"C", "K"}:
        raise MathsSyntaxError("temperatures on two scales")
    size = one.size + sign * two.size
    if one.dimension is None or two.dimension is None:
        dimension = two.dimension if one.dimension is None else one.dimension
        return Quantity(size, dimension, one.scale or two.scale, guessed)
    if agree(one.dimension, two.dimension) != "same":
        raise _Mixed(f"{shown(one.dimension)} and {shown(two.dimension)} are added")
    both = "" if one.scale and two.scale and sign < 0 else one.scale or two.scale
    named = max(one.dimension, two.dimension, key=lambda d: sum(1 for (_, name), _ in d if name))
    return Quantity(size, named, both, guessed)


def compute(node: Node, names: dict[str, Quantity], tags: dict[int, Quantity] | None = None) -> Quantity:
    """The value of a tree. ``tags``: quantities that some of its numbers stand for, by ``id`` of the number."""
    if tags and id(node) in tags:
        return tags[id(node)]
    kind = node.kind
    if kind == "number":
        return Quantity(node.value, None if node.value == 0 else ())
    if kind == "unit":
        unit = node.unit or Unit(1.0, ())
        return Quantity(unit.size, unit.dimension, unit.scale)
    if kind == "name":
        return names[node.name]
    if kind == "*" and node.parts[0].kind == "number" and node.parts[0].value == 0 and node.parts[1].kind == "unit":
        unit = node.parts[1].unit or Unit(1.0, ())
        return Quantity(0.0, unit.dimension, unit.scale)  # 0 m is a length, but a bare 0 fits everything
    values = [compute(part, names, tags) for part in node.parts]
    first = values[0]
    if kind == "neg":
        return Quantity(-first.size, first.dimension, first.scale, first.guessed)
    if kind in "+-":
        return _plus(first, values[1], 1 if kind == "+" else -1)
    if kind in "*/":
        return _times(first, values[1], 1 if kind == "*" else -1)
    if kind in ("^", "sqrt"):
        power = 0.5 if kind == "sqrt" else values[1].size
        if kind == "^" and values[1].dimension:
            raise _Mixed("an exponent with a unit")
        if first.size < 0 and power % 1 or (first.size == 0 and power <= 0):
            raise MathsSyntaxError("a power without a value")
        dimension = None if first.dimension is None else dimension_of(_powers(first.dimension, power))
        return Quantity(first.size**power, dimension, "", first.guessed)
    if first.dimension:
        raise _Mixed(f"{node.name} of a quantity with a unit")
    functions = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "ln": math.log, "log": math.log10, "exp": math.exp}
    functions |= {"asin": math.asin, "acos": math.acos, "atan": math.atan}
    try:
        return Quantity(functions[node.name](first.size), (), "", first.guessed)
    except (KeyError, ValueError, OverflowError) as error:
        raise MathsSyntaxError(f"{node.name} has no value") from error


def _near(one: float, two: float, half: float = 0.0) -> bool:
    return abs(one - two) <= max(half * _HALF, _EXACT * max(abs(one), abs(two)), 1e-300)


def _fits(one: Quantity, two: Quantity, half: float) -> bool:
    if {one.scale, two.scale} == {"C", "K"}:
        return any(_near(one.size + s, two.size, half) for s in ((273.15, 273.0) if one.scale == "C" else (-273.15, -273.0)))
    return _near(one.size, two.size, half)


# --- one solution ----------------------------------------------------------------------------------------------------------


@dataclass
class _Tag:
    """A number that was printed with its unit: 28 for 28 cm."""

    number: float
    quantity: Quantity


@dataclass
class _Law:
    left: Side
    right: Side
    line: int


class Quantities:
    """The letters, the printed quantities and the laws of one solution."""

    def __init__(self) -> None:
        self.names: dict[str, list[Quantity]] = {}
        self.given: set[str] = set()
        self.old: set[str] = set()
        """Letters worked out in an earlier part of the example: a later part may use them again for something else."""
        self.put: set[str] = set()
        """Letters whose value was read from the numbers that stood in their place."""
        self.numbers: dict[str, float] = {}
        """Letters of which only the number is known, in kg, m, s."""
        self.tags: list[_Tag] = []
        self.printed: set[float] = set()
        self.gives_numbers = False
        self.laws: list[_Law] = []
        self.current: Side | None = None
        self.subjects: list[str] = []
        self.with_units = False
        """The statement ties a letter to a number with a unit."""
        self.line = 0
        self.sure = True
        """No number of the side that was read last by its given quantities could also be only a factor, such as 4 or 60."""

    def next_part(self) -> None:
        self.old = set(self.names) - self.given
        self.current, self.subjects, self.laws, self.numbers = None, [], [], {}

    # --- what is given

    def give(self, text: str, relations: list[Relation]) -> None:
        """Take a statement, or one of the record's givens, as true."""
        self._print_numbers(text)
        self.gives_numbers |= bool(self.printed)
        for relation in relations:
            try:
                sides = [self._read(s) for s in relation.sides]
            except MathsSyntaxError:
                continue
            self._remember_tags(sides)
            if not relation.signs or any(s not in ("=", r"\approx") for s in relation.signs):
                continue
            name, values = sides[0].only_name, [s for s in sides[1:] if s.single]
            if name and values and len(values) == len(sides) - 1:
                self.names[name] = [q for s in values for q in s.typed]
                self.given = self.given | {name}
                self.old.discard(name)
                self.with_units |= any(s.prints_unit and any(q.dimension for q in s.typed) for s in values)

    def _print_numbers(self, text: str) -> None:
        for number, power, digit in re.findall(r"(\d+(?:\.\d+)?)(?:\s*\\times\s*10\s*\^\s*(?:\{\s*(-?\d+)\s*\}|(\d)))?", text):
            self.printed |= {float(number), float(f"{number}e{power or digit or 0}")}

    def _remember_tags(self, sides: list[Side], exact: list[Quantity] | None = None) -> None:
        for side in sides:
            number = side.single
            if number is not None and side.prints_unit:
                for quantity in [*side.typed, *(exact or [])]:
                    tag = _Tag(number.value, Quantity(abs(quantity.size), quantity.dimension, quantity.scale))
                    if quantity.dimension and tag not in self.tags:
                        self.tags.append(tag)
            for node in side.node.walk():  # 5.6 g inside a longer side
                if node.kind == "*" and node.parts[0].kind == "number" and _is_dimension(node.parts[1]) and side.single is None:
                    tag = _Tag(node.parts[0].value, compute(node, {}))
                    if tag.quantity.dimension and tag not in self.tags:
                        self.tags.append(tag)

    # --- reading a side

    def _read(self, text: str) -> Side:
        side = Side(text, read_side(text))
        self._evaluate(side)
        return side

    def _evaluate(self, side: Side) -> None:
        wanted = list(dict.fromkeys(n.name for n in side.node.walk() if n.kind == "name"))
        known = {name: self._values(name) for name in wanted}
        side.missing = [name for name in wanted if not known[name]]
        side.typed, side.raw = [], []
        if not side.missing:
            for choice in itertools.islice(itertools.product(*(known[n] for n in wanted)), _MOST):
                try:
                    value = compute(side.node, dict(zip(wanted, choice, strict=True)))
                except _Mixed:
                    continue
                side.typed.append(value)
            if number := side.single:
                size = side.typed[0].size / number.value if side.typed and number.value else 1.0
                side.typed = [Quantity(q.size, q.dimension, q.scale, q.guessed, abs(size) * number.half) for q in side.typed]
        numbers = {n: [q.size for q in known[n]] or ([self.numbers[n]] if n in self.numbers else []) for n in wanted}
        if all(numbers.values()):
            for some in itertools.islice(itertools.product(*(numbers[n] for n in wanted)), _MOST):
                put = {n: Quantity(v, None) for n, v in zip(wanted, some, strict=True)}
                try:
                    side.raw.append(compute(_without_units(side.node), put).size)
                except (_Mixed, MathsSyntaxError):
                    continue

    def _values(self, name: str) -> list[Quantity]:
        if name in self.names:
            return self.names[name]
        return [Quantity(q.size, q.dimension, q.scale, True) for q in self._guess(name)]

    def _guess(self, name: str) -> list[Quantity]:
        """ΔT from T_f and T_i, and c from the only kind of c that is given."""
        base, _, index = name.partition("_")
        if base.startswith("Δ"):
            ends, starts = ([(n, n.partition("_")[2]) for n in self.names if n.startswith(f"{base[1:]}_{end}")] for end in "fi")
            own = [
                [n for n, sub in some if index and sub.partition(",")[2] == index] or [n for n, _ in some]
                for some in (ends, starts)
            ]
            found = []
            for one, two in itertools.product(*own):
                for a, b in itertools.product(self.names[one], self.names[two]):
                    try:
                        found.append(_plus(a, b, -1))
                    except (_Mixed, MathsSyntaxError):
                        continue
            return found
        if base not in ("m", "c", "α", "alpha", "L", "T", "l"):
            return []  # F and F_g are two forces, but c and c_w are one kind of constant
        if not index:
            return [q for n in self.names if n.startswith(f"{base}_") for q in self.names[n]]
        return self.names.get(base, []) if base in ("m", "c", "α", "alpha") else []

    def _tagged(self, side: Side) -> list[Quantity]:
        """The side with the units of the printed quantities that its numbers repeat; empty when that leaves a choice."""
        if side.missing:
            return []
        choices: list[list[Quantity | None]] = []
        numbers = side.numbers
        self.sure = True
        for number in numbers:
            found: list[Quantity | None] = [t.quantity for t in self.tags if _near(t.number, number.value)]
            if number.value == 0 or not found:
                if not _is_plain_factor(number.value):
                    return []
                found = [None]
            elif _is_plain_factor(number.value):
                self.sure = False
            choices.append(found)
        if not any(q is not None for some in choices for q in some):
            return []
        names = {n.name: self._values(n.name)[0] for n in side.node.walk() if n.kind == "name"}
        results: list[Quantity] = []
        for choice in itertools.islice(itertools.product(*choices), 4000):
            tags = {id(n): q for n, q in zip(numbers, choice, strict=True) if q is not None}
            try:
                results.append(compute(side.node, names, tags))
            except (_Mixed, MathsSyntaxError):
                continue
        kinds = {q.dimension for q in results if q.dimension is not None}
        return results if len(kinds) == 1 else []

    # --- the lines

    def follow(self, text: str, relations: list[Relation], words: bool) -> list[Outcome]:
        """Judge the relations of one line. A piece without a relation sign gives nothing."""
        self.line += 1
        outcomes: list[Outcome] = []
        for relation in relations:
            try:
                outcome = self._relation(relation, words)
            except MathsSyntaxError as error:
                outcome = Outcome(OPEN, str(error)) if relation.signs else None
                if not words or relation.signs:
                    self.current, self.subjects = None, []
            if outcome is not None:
                outcomes.append(outcome)
        if all(o.kind != BAD for o in outcomes):  # what a wrong line prints is not known by that
            self._print_numbers(text)
        return outcomes

    def _relation(self, relation: Relation, words: bool) -> Outcome | None:
        if any(s not in ("=", r"\approx") for s in relation.signs):
            raise MathsSyntaxError("not an equation between quantities")
        continues = bool(relation.signs) and not relation.sides[0]
        sides = [self._read(s) for s in (relation.sides[1:] if continues else relation.sides)]
        if not relation.signs:
            self._remember_tags(sides)
            if not words or (sides[0].node.kind not in ("number", "name") and sides[0].single is None):
                self.current, self.subjects = sides[0], []
            return None
        chain, heads = list(sides), 0
        if continues:
            if self.current is None:
                self._after(sides, [], failed=False)
                return Outcome(OPEN, "it continues a line that could not be followed")
            self._evaluate(self.current)
            chain = [self.current, *sides]
            if self.current.missing and self.current.only_name:  # F=F_g and then =mg=50\times 10
                self.subjects.append(self.current.only_name)
                chain, continues, heads = sides, False, 1
        else:
            self.subjects = []
        leading = 0
        while not continues and not heads and leading < len(chain) - 1 and self._is_new(chain, leading):
            self.subjects.append(chain[leading].only_name)
            leading += 1
        links = self._links(chain[leading:], continues)
        if leading and not links:
            links = [self._definition(chain)]
        elif not links:
            links = [Outcome(OPEN, _LAW)]
        elif (leading or heads) and all(o.kind == OK for o in links):
            links.append(Outcome(OK, f"the relation for {self.subjects[0]} is taken from the book"))
        links = self._restated(chain, links, leading, words)
        failed = any(o.kind == BAD for o in links)
        self._after(chain[leading:], chain[:leading], failed=failed)
        for kind in (BAD, OPEN):
            for outcome in links:
                if outcome.kind == kind:
                    return outcome
        return Outcome(OK, "; ".join(dict.fromkeys(o.reason for o in links if o.reason)))

    def _is_new(self, chain: list[Side], at: int) -> bool:
        """A letter at the head of a line that nothing is known of, or that an earlier part used for something else."""
        name = chain[at].only_name
        if not name:
            return False
        if name in self.put:
            self.put.discard(name)
            del self.names[name]
            self._evaluate(chain[at])
            return True
        if name not in self.names:
            return not any(name in (n.name for s in (law.left, law.right) for n in s.node.walk()) for law in self.laws) or (
                name not in self.numbers
            )
        if name in self.old and any(s.typed for s in chain[at + 1 :]) and not self._agrees_later(chain, at):
            del self.names[name]
            self._evaluate(chain[at])
            return True
        return False

    def _agrees_later(self, chain: list[Side], at: int) -> bool:
        for side in chain[at + 1 :]:
            if any(q.dimension is None or agree(p.dimension or (), q.dimension) == "same" and _fits(p, q, q.half)
                   for p in chain[at].typed for q in side.typed):  # fmt: skip
                return True
        return False

    def _definition(self, chain: list[Side]) -> Outcome:
        """``F=F_g`` or ``PE_f=60\\text{ J}``: only a relation from before can say something about it."""
        if len(chain) == 2 and (said := self._follows(chain[0], chain[1])) is not None:
            return said
        value = chain[-1]
        return Outcome(OPEN, "a value that the statement does not give" if value.single else _LAW)

    def _restated(self, chain: list[Side], links: list[Outcome], leading: int, words: bool) -> list[Outcome]:
        """``n=8 mol`` where 8 mol is given and n was 10 before: the book uses the letter for another thing."""
        named = all(s.only_name not in ("", _BEFORE) for s in chain[:-1]) and not leading and bool(chain[-1].single)
        if named and words and any(o.kind == BAD for o in links):  # «the angle is now $\\theta=180^\\circ$»
            for side in chain[:-1]:
                self.names[side.only_name] = chain[-1].typed
            return [Outcome(OPEN, "a letter gets another value")]
        if named and any(o.kind == BAD for o in links) and chain[-1].prints_unit:
            sizes = [abs(q.size) for q in chain[-1].typed]
            if any(_near(t.quantity.size, size) for t in self.tags for size in sizes):
                return [Outcome(OPEN, "a letter that had another value before")]
        return links

    # --- links

    def _links(self, chain: list[Side], continues: bool) -> list[Outcome]:
        found: list[Outcome] = []
        reference = next((s for s in chain[:1] if s.typed and not self._mixes(s) and _dimensions(s)), None)
        unit_ok: set[int] = set()
        rounded = False
        end = next((s for s in reversed(chain) if s.prints_unit and s.single), None)
        for n, (one, two) in enumerate(zip(chain, chain[1:], strict=False)):
            formula = continues or n > 0 or bool(self.subjects)
            outcome, unit = self._link(one, two, reference, end, formula)
            guessed = [n for n in _names(one) if n not in self.names]
            if formula and outcome.kind == OPEN and guessed and not _names(two):
                # What the letters were taken for does not agree: read them from the numbers that stand in their place.
                if put := self._put_in(Side(one.text, one.node, missing=guessed), two):
                    outcome, unit = Outcome(OK, _with(put)), True
                    self._evaluate(one)
            starts_anew = continues and n == 0 and outcome.kind == BAD and two.prints_unit and two.single is None
            if starts_anew:
                outcome = Outcome(OPEN, "it does not go on from the line before")
            if outcome.kind == OK and any(q.guessed for q in one.typed) and two.bare:
                strange = next((v.value for v in two.numbers if v.value > 2 and not self._was_printed(v.value)), None)
                if strange is not None:
                    outcome = Outcome(OPEN, _strange(strange))
            found.append(outcome)
            if unit:
                unit_ok.add(n + 1)
            if outcome.kind == OK and two.typed and _dimensions(two) and not self._mixes(two):
                reference = reference or two
            rounded |= outcome.kind == OK and not self._exactly(one, two, end)
        if any(o.kind != OK for o in found):
            return found
        for n, side in enumerate(chain[1:], 1):
            if side.prints_unit and n not in unit_ok:
                return [Outcome(OPEN, NO_UNIT)]
        if stranger := self._other_substance(chain):
            return [Outcome(OPEN, f"nothing before it says that this is {stranger}")]
        if (rounded or self.gives_numbers) and not (continues and _dimensions(chain[0])):
            strange = self._not_given(chain)
            if strange is not None:
                return [Outcome(OPEN, _strange(strange))]
        return found

    def _was_printed(self, number: float) -> bool:
        return any(_near(number, p) for p in self.printed)

    def _other_substance(self, chain: list[Side]) -> str:
        """The substance of a result, when neither the line nor the quantities it repeats name it: ``9 g-4 g=5 g`` of what?"""
        last = _substances(chain[-1].typed)
        numbers = [n.value for s in chain[:-1] for n in s.node.walk() if n.kind == "number" and n.half]
        named = {name for s in chain[:-1] for name in _substances(s.typed)}
        named |= _substances([t.quantity for t in self.tags if any(_near(t.number, n) for n in numbers)])
        return "" if last <= named else ", ".join(sorted(last - named))

    def _not_given(self, chain: list[Side]) -> float | None:
        """A number on the first side with numbers that was never printed before: 50/125 is 0.40, but was 125 given?"""
        for side in chain:
            if side.single is not None or _names(side):
                return None
            numbers = _countable(side.node)
            if numbers:
                strange = [
                    n.value for n in numbers
                    if n.value not in _CONVERSIONS and not self._was_printed(n.value)
                ]  # fmt: skip
                return strange[0] if strange else None
        return None

    def _exactly(self, one: Side, two: Side, end: Side | None) -> bool:
        pairs = [(a.size, b.size) for a in one.typed for b in two.typed] + list(itertools.product(one.raw, two.raw))
        if end is not None:
            size = _unit_size(end)
            pairs += [(a, b.size / size) for a in one.raw for b in two.typed]
        return any(_near(a, b) for a, b in pairs)

    def _mixes(self, side: Side) -> bool:
        """Letters or units beside bare numbers: its unit says nothing."""
        values = [n.value for n in side.numbers]
        given = [t.number for t in self.tags]
        return not side.bare and any(v > 5 or not _is_plain_factor(v) or any(_near(v, g) for g in given) for v in values)

    def _link(self, one: Side, two: Side, reference: Side | None, end: Side | None, formula: bool) -> tuple[Outcome, bool]:
        """Compare two sides that stand beside each other. Also whether the unit of the second one was compared."""
        half = max((q.half for q in two.typed), default=0.0) if two.single else 0.0
        if one.missing or two.missing:
            return self._with_missing(one, two, formula)
        if not one.bare and not two.bare and one.typed and two.typed:
            answer = _compare(one.typed, two.typed, half)
            if answer.kind == OK:
                # What was guessed must be borne out by a number that the letters do not give themselves.
                return answer, True
            if not self._mixes(one) and not self._mixes(two):
                return answer, False
        if not one.bare and not two.bare and not (one.typed and two.typed) and not (self._mixes(one) or self._mixes(two)):
            return Outcome(BAD, "quantities of different kinds are added"), False
        if one.single and two.single and one.prints_unit != two.prints_unit:
            return Outcome(OPEN, "one side has a unit and the other has none"), False
        if two.bare:
            return self._to_bare(one, two, reference, end), False
        # A bare or mixed side, and then one with a unit or with letters.
        if reference is not None and reference is not one:
            answer = _compare(reference.typed, two.typed, half)
            if answer.kind != OK:
                return answer, False
            return answer, True
        tagged = self._tagged(one)
        if tagged and two.typed:
            answer = _compare(tagged, two.typed, half)
            if answer.kind == OK:
                return Outcome(OK, "the unit follows from the given quantities"), True
            if one.bare and not self._mixes(two):
                return Outcome(BAD if self.sure else OPEN, f"{answer.reason}, with the units of the given quantities"), False
        if self._mixes(one) or self._mixes(two):
            if any(_near(a, b, half) for a in one.raw for b in two.raw):
                return Outcome(OPEN, NO_UNIT) if two.prints_unit else Outcome(OK), False
            return Outcome(OPEN, "letters and bare numbers stand together, and their units are not clear"), False
        size = _unit_size(two)
        numbers = [q.size / size for q in two.typed] + [q.size for q in two.typed]
        if any(_near(a, b, h) for a in one.raw for b, h in zip(numbers, _halves(two, size), strict=True)):
            return Outcome(OPEN, NO_UNIT) if two.prints_unit else Outcome(OK), False
        if not one.raw or not numbers:
            return Outcome(OPEN, _LAW), False
        return Outcome(BAD, f"the sides are {one.raw[0]:.6g} and {numbers[0]:.6g}"), False

    def _to_bare(self, one: Side, two: Side, reference: Side | None, end: Side | None) -> Outcome:
        half = max((q.half for q in two.typed), default=0.0) if two.single else 0.0
        if any(_near(a, b, half) for a in one.raw for b in two.raw):
            return Outcome(OK)
        known = one if one.typed and _dimensions(one) else reference
        if known is not None and known.typed:
            tagged = self._tagged(two)
            if tagged and _compare(known.typed, tagged, 0.0).kind == OK:
                return Outcome(OK)
            if end is not None and agree(known.typed[0].dimension or (), end.typed[0].dimension or ()) == "same":
                size = _unit_size(end)
                if any(_near(a.size / size, b, half) for a in known.typed for b in two.raw):
                    return Outcome(OK)
        if not one.raw or not two.raw:
            return Outcome(OPEN, _LAW)
        sure = not one.typed or any(not q.guessed for q in one.typed)
        return Outcome(BAD if sure else OPEN, f"the sides are {one.raw[0]:.6g} and {two.raw[0]:.6g}")

    def _with_missing(self, one: Side, two: Side, formula: bool) -> tuple[Outcome, bool]:
        if (said := self._follows(one, two)) is not None:
            return said, said.kind == OK
        if one.missing and not two.missing and not any(n.kind == "name" for n in two.node.walk()):
            if two.single is not None or not formula:
                return Outcome(OPEN, _LAW), False
            if put := self._put_in(one, two):
                return Outcome(OK, _with(put)), True
            return Outcome(OPEN, "numbers were put in place of letters, and the statement does not give them"), False
        return Outcome(OPEN, _LAW), False

    def _put_in(self, formula: Side, numbers: Side) -> dict[str, Quantity] | None:
        """The letters that are not known, read from the known quantities that the next side prints."""
        target = self._tagged(numbers) if numbers.bare else numbers.typed
        if not target or len(formula.missing) > 2 or numbers.single is not None:
            return None
        here = [n for n in numbers.node.walk() if n.kind == "number" and n.half]
        pool = [t.quantity for t in self.tags if any(_near(t.number, n.value) for n in here)]
        pairs = itertools.permutations(pool, 2)
        pool = pool + [_plus(a, b, -1) for a, b in pairs if a.dimension == b.dimension and a.scale == b.scale]
        if any(n.value == 0 for n in here):
            pool.append(Quantity(0.0, None))
        names = [n.name for n in formula.node.walk() if n.kind == "name"]
        known = {n: self._values(n)[:2] for n in dict.fromkeys(names) if n not in formula.missing}
        for values in itertools.product(dict.fromkeys(pool), repeat=len(formula.missing)):
            put = dict(zip(formula.missing, values, strict=True))
            for choice in itertools.product(*known.values()):
                try:
                    result = compute(formula.node, {**dict(zip(known, choice, strict=True)), **put})
                except (_Mixed, MathsSyntaxError):
                    continue
                if _compare([result], target, 0.0).kind == OK:
                    for name, quantity in put.items():
                        self.names[name] = [quantity]
                        self.put.add(name)
                    return put
        return None

    # --- laws

    def _follows(self, one: Side, two: Side) -> Outcome | None:
        """Whether a relation between letters says the same as one that was printed before."""
        names = {n.name for s in (one, two) for n in s.node.walk() if n.kind == "name"}
        for law in reversed(self.laws):
            its = {n.name for s in (law.left, law.right) for n in s.node.walk() if n.kind == "name"}
            unknown = [n for n in names if n in its and n not in self.names]
            if not unknown or not names <= its | set(self.names):
                continue
            tried = [t for letter in unknown for t in [self._agree_with(law, letter, one, two)] if t is not None]
            if any(tried):
                return Outcome(OK, "it follows from a relation before it")
            if tried and its == names and len(names) > 1 and law.line == self.line - 1:
                return Outcome(BAD, "it contradicts the relation before it")
        return None

    def _agree_with(self, law: _Law, letter: str, one: Side, two: Side) -> bool | None:
        """Whether two sides are equal wherever the law holds; None when the letter cannot be worked out of it."""
        names = sorted({n for s in (law.left, law.right, one, two) for n in _names(s)})
        for start in (1.37, 2.71, 5.3):
            put = {n: self.names[n][0].size if n in self.names else start + 0.61 * k for k, n in enumerate(names)}
            root = _root(law.left.node, law.right.node, letter, put)
            if root is None:
                return None
            left, right = (_raw(s.node, {**put, letter: root}) for s in (one, two))
            if left is None or right is None:
                return None
            if not _near(left, right, 1e-9 * max(abs(left), 1)):
                return False
        return True

    def _after(self, chain: list[Side], heads: list[Side], *, failed: bool) -> None:
        """What the next lines start from."""
        last = chain[-1]
        exact = next((s.typed for s in chain if s.typed and _dimensions(s) and not self._mixes(s)), None)
        if exact is None:
            exact = next((t for s in chain if (t := self._tagged(s))), None)
        rounded = last.typed if last.single and _dimensions(last) else []
        if exact and not failed and rounded and _compare(exact, rounded, max(q.half for q in rounded)).kind != OK:
            # What was printed and what was worked out disagree: a guess gives way, and nothing else does.
            exact, rounded = ([], rounded) if all(q.guessed for q in exact) else (exact, [])
        values = list(dict.fromkeys([*([] if failed else exact or []), *rounded]))
        self._remember_tags(chain, None if failed else exact)
        for name in self.subjects:
            if values:
                self.names[name] = values
                self.old.discard(name)
            elif last.raw and not last.missing:
                self.numbers[name] = last.raw[-1]
        self.current = last
        if values and not (last.missing or any(q.guessed for q in values)) or (values and last.bare):
            self.names[_BEFORE] = values
            self.current = Side(last.text, Node("name", name=_BEFORE), values, [], [q.size for q in values])
        everything = [*heads, *chain]
        for one, two in zip(everything, everything[1:], strict=False):
            if any(n.kind == "name" for s in (one, two) for n in s.node.walk()):
                self.laws.append(_Law(one, two, self.line))
                self._solve(one, two)

    def _solve(self, one: Side, two: Side) -> None:
        """Work out the one letter of a relation that is not known yet."""
        for side in (one, two):
            self._evaluate(side)
        missing = list(dict.fromkeys([*one.missing, *two.missing]))
        if len(missing) != 1 or missing[0] in self.names:
            return
        (letter,) = missing
        known = one if letter not in one.missing else two if letter not in two.missing else None
        other = two if known is one else one
        found: list[Quantity] = []
        if known is not None:
            zero = [Quantity(0.0, None)] if known.raw == [0.0] else []
            targets = (self._tagged(known) or zero) if known.bare else known.typed
            for target in targets[:4]:
                found += self._undo(other.node, letter, target)
        found = [q for q in dict.fromkeys(found) if q.dimension is not None or q.size == 0]
        if not found:
            put = {n.name: self._values(n.name)[0].size for s in (one, two) for n in s.node.walk()
                   if n.kind == "name" and n.name != letter and self._values(n.name)}  # fmt: skip
            root = _root(one.node, two.node, letter, put)
            if root is None:
                return
            like = {q.dimension for n, qs in self.names.items() if letter[0] == "T" == n[0] for q in qs}
            if len(like) == 1:
                found = [Quantity(root, like.pop(), "C" if any(t.quantity.scale == "C" for t in self.tags) else "")]
            else:
                self.numbers[letter] = root
                return
        self.names[letter] = found[:6]

    def _undo(self, node: Node, letter: str, target: Quantity) -> list[Quantity]:
        """The value of the letter that gives the tree the value ``target``; the letter stands in it once."""
        holds = [any(n.kind == "name" and n.name == letter for n in part.walk()) for part in node.parts]
        if node.kind == "name":
            return [target] if node.name == letter else []
        if sum(holds) != 1:
            return []
        at = holds.index(True)
        try:
            if node.kind == "neg":
                return self._undo(node.parts[0], letter, Quantity(-target.size, target.dimension, "", target.guessed))
            if node.kind == "^" and at == 0 and node.parts[1].value == 2 or node.kind == "sqrt":
                power = 2 if node.kind == "sqrt" else 0.5
                if target.size < 0 or target.dimension is None:
                    return []
                squared = Quantity(target.size**power, dimension_of(_powers(target.dimension, power)), "", target.guessed)
                return self._undo(node.parts[0], letter, squared)
            if len(node.parts) != 2:
                return []
            beside = Side("", node.parts[1 - at])
            self._evaluate(beside)
            found: list[Quantity] = []
            for other in beside.typed[:4]:
                if node.kind == "+":
                    value = _plus(target, other, -1)
                elif node.kind == "-":
                    value = _plus(target, other, 1) if at == 0 else _plus(other, target, -1)
                elif node.kind == "*":
                    value = _times(target, other, -1)
                elif node.kind == "/":
                    value = _times(target, other, 1) if at == 0 else _times(other, target, -1)
                else:
                    return []
                found += self._undo(node.parts[at], letter, value)
            return found
        except (_Mixed, MathsSyntaxError):
            return []


# --- small helpers ---------------------------------------------------------------------------------------------------------


_CONVERSIONS = (0, 1, 60, 100, 1000, 3600)


def _countable(node: Node) -> list[Node]:
    """Every number that says how much of something there is: not exponents and not the factor 1/2."""
    if node.kind == "number":
        return [node] if node.half else []
    if node.kind == "/" and all(p.kind == "number" and p.value in (1, 2, 3, 4) for p in node.parts):
        return []
    return [n for part in (node.parts[:1] if node.kind == "^" else node.parts) for n in _countable(part)]


def _is_plain_factor(value: float) -> bool:
    """Numbers that are often only a factor or a conversion."""
    return value in (0, 1, 2, 3, 4, 5, 10, 60, 100, 1000)


def _strange(number: float) -> str:
    return f"the number {number:g} is not in the statement or in the lines before, or only in one that does not hold"


def _substances(values: list[Quantity]) -> set[str]:
    return {name for q in values for (_, name), _ in q.dimension or () if name}


def _names(side: Side) -> list[str]:
    return list(dict.fromkeys(n.name for n in side.node.walk() if n.kind == "name"))


def _with(put: dict[str, Quantity]) -> str:
    return "with " + ", ".join(f"{name}={quantity.size:g}" for name, quantity in put.items())


def _dimensions(side: Side) -> bool:
    return any(q.dimension for q in side.typed)


def _unit_size(side: Side) -> float:
    """How many base units the printed unit of a single number is."""
    number = side.single
    if number is None or not number.value or not side.typed:
        return 1.0
    return abs(side.typed[0].size / number.value) or 1.0


def _halves(side: Side, size: float) -> list[float]:
    return [q.half / size for q in side.typed] + [q.half for q in side.typed]


def _without_units(node: Node) -> Node:
    """Units are their size, so that 20 cm is 0.2; numbers keep their identity."""
    if node.kind == "unit" and node.unit is not None:
        return Node("number", value=node.unit.size)
    return Node(node.kind, [_without_units(p) for p in node.parts], node.value, node.half, node.name)


def _compare(left: list[Quantity], right: list[Quantity], half: float) -> Outcome:
    """Whether some value of the one side is a value of the other, unit and all."""
    kinds = set()
    for one, two in itertools.product(left, right):
        kind = "same" if one.dimension is None or two.dimension is None else agree(one.dimension, two.dimension)
        kinds.add(kind)
        if kind == "same" and _fits(one, two, half):
            return Outcome(OK)
    one, two = left[0], right[0]
    guessed = all(q.guessed for q in left) or all(q.guessed for q in right)
    if kinds == {"substance"}:
        return Outcome(OPEN, f"the substances differ: {shown(one.dimension or ())} and {shown(two.dimension or ())}")
    if "same" not in kinds:
        reason = f"the units differ: {shown(one.dimension or ())} and {shown(two.dimension or ())}"
        return Outcome(OPEN if guessed else BAD, reason)
    if {one.scale, two.scale} == {"C", "K"} and _near(one.size, two.size, half):
        return Outcome(OPEN, "a temperature on two scales")
    return Outcome(OPEN if guessed else BAD, f"the sides are {one.size:.6g} and {two.size:.6g} {shown(two.dimension or ())}")


def _raw(node: Node, put: dict[str, float]) -> float | None:
    try:
        return compute(_without_units(node), {n: Quantity(v, None) for n, v in put.items()}).size
    except (_Mixed, MathsSyntaxError, KeyError, OverflowError):
        return None


def _root(left: Node, right: Node, letter: str, put: dict[str, float]) -> float | None:
    """The letter from an equation of the first or second degree in it, or None. Of two roots the positive one."""
    values = []
    for x in (0.0, 1.0, 2.0, 3.0, 5.0):
        one, two = (_raw(side, {**put, letter: x}) for side in (left, right))
        if one is None or two is None:
            return None
        values.append(one - two)
    c = values[0]
    a = (values[2] - 2 * values[1] + c) / 2
    b = values[1] - a - c
    size = max(map(abs, values)) or 1.0
    if any(abs(a * x * x + b * x + c - v) > 1e-7 * size for x, v in ((3.0, values[3]), (5.0, values[4]))):
        return None
    if abs(a) < 1e-9 * size:
        return -c / b if abs(b) > 1e-9 * size else None
    inside = b * b - 4 * a * c
    if inside < 0:
        return None
    roots = sorted(((-b + s * math.sqrt(inside)) / (2 * a) for s in (1, -1)), reverse=True)
    return roots[0] if roots[0] > 0 and (roots[1] <= 0 or _near(roots[0], roots[1])) else None
