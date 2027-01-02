"""Find the solutions, the tables of values, the long divisions and the graph notes of page records, and check them."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from .maths_value import MathsSyntaxError, parse_maths
from .page_record import PageRecord, RelationType
from .quantity_lines import Quantities
from .solution_letters import Letters, rounding, same, value_of
from .solution_relations import relations_of
from .worked_solution import LineResult, Solution, Verdict

_MATHS = re.compile(r"\$([^$]*)\$")


@dataclass
class Worked:
    """One solution, on one page or on several."""

    key: str
    statements: list[str] = field(default_factory=list)
    """From the example down to the part, without the printed result."""
    root: str = ""
    givens: list[str] = field(default_factory=list)
    """The quantities that the record lists as given, for the example and its part."""
    steps: list[Any] = field(default_factory=list)
    shown_as_wrong: bool = False


def solutions(records: Iterable[PageRecord]) -> list[Worked]:
    """Solutions of one book, in page order; what continues on the next page is one solution."""
    found: list[Worked] = []
    open_: dict[str, Worked] = {}
    texts: dict[str, str] = {}
    givens: dict[str, list[str]] = {}
    """Statement of each element that may continue, by key without the page."""
    going_on: set[str] = set()
    last_page = 0
    for record in sorted(records, key=lambda r: r.page.pdf_page_index):
        page = record.page.pdf_page_index
        if page != last_page + 1:
            going_on = set()
        here = {e.id: e for e in record.elements}

        def continued(key: str, roots: set[str] = going_on) -> bool:
            return key.split(".")[0] in roots

        for key in [k for k in texts if not continued(k)]:
            del texts[key]
            givens.pop(key, None)
        for key in [k for k in open_ if not continued(k)]:
            del open_[key]
        for element in record.elements:
            key = element.id.rpartition("/")[2]
            if element.type in ("example", "question"):
                texts[key] = " ".join(t for t in (texts.get(key), element.text) if t)
                givens.setdefault(key, []).extend(getattr(element, "givens", None) or [])
            if element.type != "solution_step" or element.parent_id is None:
                continue
            owner = element.parent_id.rpartition("/")[2]
            if owner not in open_:
                parts = owner.split(".")
                chain = [texts.get(".".join(parts[: n + 1]), "") for n in range(len(parts))]
                root = element.parent_id.rpartition("/")[0] + "/" + parts[0]
                earlier = next(
                    (w.root for w in reversed(found) if w.root.rpartition("/")[2] == parts[0] and continued(parts[0])), None
                )
                open_[owner] = Worked(element.parent_id, [t for t in chain if t], earlier or root)
                open_[owner].givens = [g for n in range(len(parts)) for g in givens.get(".".join(parts[: n + 1]), [])]
                found.append(open_[owner])
            open_[owner].steps.append(element)
            parent = here.get(element.parent_id)
            open_[owner].shown_as_wrong |= element.shown_as_wrong or bool(parent and parent.shown_as_wrong)
        going_on = {
            r.source.rpartition("/")[2].split(".")[0] for r in record.relations if r.type is RelationType.CONTINUES_ON_NEXT_PAGE
        }
        last_page = page
    return found


def check_solutions(worked: list[Worked]) -> dict[str, LineResult]:
    """Result of every step, by its id."""
    results: dict[str, LineResult] = {}
    by_root: dict[str, list[Worked]] = {}
    for item in worked:
        by_root.setdefault(item.root, []).append(item)
    for group in by_root.values():
        everything = [t for w in group for t in [*w.statements, *(s.text for s in w.steps)]]
        quantities = Quantities()
        functions: dict[str, tuple[str, Any]] = {}
        for item in group:
            solution = Solution(everything, quantities)
            quantities.next_part()
            for text in item.statements:
                solution.give(text)
            for text in item.givens:
                solution.give_quantities(text)
            letters = solution.state.letters
            letters.functions = {
                **{k: v for k, v in functions.items() if k.rstrip("'") not in letters.functions},
                **letters.functions,
            }
            letters.loose |= {k.rstrip("'") for k in functions}
            division = check_division([(s.id, s.text) for s in item.steps])
            for step in item.steps:
                solution.give_choices(step.text if "$" in step.text else "")
                solution.give_choices(step.reason or "")
                result = solution.follow(step.id, step.text)
                results[step.id] = division.get(step.id, result)
                if item.shown_as_wrong and results[step.id].verdict is Verdict.FAILS:
                    results[step.id] = LineResult(step.id, Verdict.UNCHECKED, "the book prints it as a wrong answer")
            functions.update(letters.functions)
    return results


# --- long division ---------------------------------------------------------------------------------------------------------

_DIVISION = re.compile(r"\\begin\{array\}\{r\}(.+?)\\\\\s*(.+?)\\overline\{\)(.+?)\}\s*\\end\{array\}", re.DOTALL)
_DIVISION_LINE = re.compile(r"(.+?)\\overline\{\)(.+?)\}\s*", re.DOTALL)


def check_division(lines: list[tuple[str, str]]) -> dict[str, LineResult]:
    """A long division: the quotient over the divisor and the dividend, then product and rest in turn."""
    import sympy  # noqa: PLC0415

    results: dict[str, LineResult] = {}
    rows: list[tuple[str, Any]] = []
    head: tuple[str, Any, Any, Any] | None = None
    for key, text in lines:
        maths = _MATHS.findall(text)
        if head is None:
            match = _DIVISION.fullmatch(maths[0].strip()) if len(maths) == 1 else None
            parts = match.groups() if match else ()
            if len(maths) == 2 and (match := _DIVISION_LINE.fullmatch(maths[0].strip())):
                parts = (maths[1], *match.groups())
            if parts:
                try:
                    head = (key, *(sympy.expand(parse_maths(m)) for m in parts))
                except MathsSyntaxError:
                    return {}
            continue
        if len(maths) != 1 or re.search(r"[=<>]", maths[0]) or _MATHS.sub("", text).strip():
            break
        try:
            rows.append((key, sympy.expand(parse_maths(re.sub(r"^\s*\(-\)\s*", "", maths[0])))))
        except MathsSyntaxError:
            break
    if head is None or not rows:
        return {}
    key, quotient, divisor, dividend = head
    (x,) = divisor.free_symbols or {sympy.Symbol("x")}
    rest = dividend
    expected: list[Any] = []
    terms = sympy.Poly(quotient, x).terms()
    for (power,), number in terms:
        product = sympy.expand(number * x**power * divisor)
        rest = sympy.expand(rest - product)
        expected += [product, rest]
    whole = sympy.Poly(rest, x).degree() < sympy.Poly(divisor, x).degree() if rest != 0 else True
    results[key] = LineResult(
        key,
        Verdict.HOLDS if whole else Verdict.FAILS,
        "" if whole else "the quotient leaves a rest that can still be divided",
        1,
    )
    for (row, printed), wanted in zip(rows, expected, strict=False):
        # A rest may be printed only as far as the next term that is brought down.
        shown = {m for m, _ in sympy.Poly(printed, x).terms()} if printed != 0 else {(0,)}
        same = sympy.expand(printed - wanted) == 0 or all(
            sympy.Poly(wanted, x).coeff_monomial(m) == sympy.Poly(printed, x).coeff_monomial(m) for m in shown
        )
        results[row] = LineResult(
            row, Verdict.HOLDS if same else Verdict.FAILS, "" if same else f"the division gives {wanted}", 1
        )
    return results


# --- tables of values ------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CellResult:
    element_id: str
    verdict: Verdict
    detail: str


def _parse(text: str) -> Any:
    """Letters are real numbers of either sign, so |x| is not taken for x."""
    return parse_maths(text, Letters(""))


def functions_of(record: PageRecord) -> dict[str, tuple[str, Any]]:
    """Functions that the page defines once: «f(x)=x^2» in a statement, a label or a step. A name used twice is left out."""
    found: dict[str, tuple[str, Any]] = {}
    twice: set[str] = set()
    for element in record.elements:
        for maths in _MATHS.findall(element.text):
            match = re.match(r"\s*([a-zA-Z])\((\\theta|[a-z])\)=", maths)
            if not match:
                continue
            try:
                body = _parse(re.split(r",(?![^{]*\\end)|=", maths[match.end() :])[0])
            except MathsSyntaxError:
                continue
            if match[1] in found and found[match[1]][1] != body:
                twice.add(match[1])
            if body.free_symbols:
                found[match[1]] = (match[2].lstrip("\\"), body)
    return {name: rule for name, rule in found.items() if name not in twice}


def _plain(text: str) -> str | None:
    """The maths of a cell that holds nothing else."""
    text = text.strip()
    maths = _MATHS.findall(text)
    if len(maths) == 1 and not _MATHS.sub("", text).strip():
        return str(maths[0]).strip()
    return text if re.fullmatch(r"-?\d+(\.\d+)?", text) else None


def check_value_tables(record: PageRecord, functions: dict[str, tuple[str, Any]]) -> list[CellResult]:
    """A row (or column) of x and one headed by an expression in x, ``y=...`` or ``f(x)`` of a function given on the page."""
    results: list[CellResult] = []
    for element in record.elements:
        if element.type != "table":
            continue
        grid = {(c.row, c.column): _plain(c.text) for c in element.cells}
        flipped = {(c, r): v for (r, c), v in grid.items()}
        for cells in (grid, flipped):
            heads = {r: v for (r, c), v in cells.items() if c == _head_column(cells) and v}
            if len(heads) < 2:
                continue
            found = _check_rows(element.id, cells, heads, functions)
            if found:
                results += found
                break
    return results


def _head_column(cells: dict[tuple[int, int], str | None]) -> int:
    columns = {c for _, c in cells}
    lettered = {c: sum(1 for (_, k), v in cells.items() if k == c and v and re.search(r"[a-zA-Z]", v)) for c in columns}
    return max(sorted(columns), key=lambda c: lettered[c])


def _check_rows(
    key: str, cells: dict[tuple[int, int], str | None], heads: dict[int, str], functions: dict[str, tuple[str, Any]]
) -> list[CellResult]:
    variable = next(((r, h.lstrip("\\")) for r, h in heads.items() if h in ("x", "t", r"\theta")), None)
    if variable is None:
        return []
    row, name = variable
    results = []
    for other, head in heads.items():
        if other == row:
            continue
        sides = head.split("=")
        called = re.fullmatch(r"([a-zA-Z])\((?:\\theta|[a-z])\)", sides[-1].strip())
        try:
            if called:
                if called[1] not in functions:
                    continue
                body = functions[called[1]][1]
            else:
                body = _parse(sides[-1])
        except MathsSyntaxError:
            continue
        letters = {str(s) for s in body.free_symbols}
        if letters != {name}:
            continue
        for (r, column), printed in cells.items():
            x = cells.get((row, column))
            if r != other or printed is None or x is None or printed == head:
                continue
            try:
                at, shown = value_of(_parse(x), {}), value_of(_parse(printed), {})
                if at is None or shown is None:
                    continue
                true = value_of(body, {name: at})
            except MathsSyntaxError:
                continue
            if true is None:
                continue
            good = same(true, shown, (rounding(printed) or 0) if "." in printed else 0)
            results.append(CellResult(key, Verdict.HOLDS if good else Verdict.FAILS, f"{head} at {name}={x}: {printed}"))
    return results


# --- what a note says about a graph -----------------------------------------------------------------------------------------


def check_intersections(record: PageRecord) -> list[CellResult]:
    """«المنحنيان y=... و y=... يتقاطعان عندما x=...»: the two sides must be equal there."""
    results = []
    for element in record.elements:
        text = element.text
        if "تقاطع" not in text and "يتقاطع" not in text:
            continue
        curves, points = [], []
        for maths in _MATHS.findall(text):
            for relation in relations_of(maths):
                if len(relation.signs) != 1:
                    continue
                try:
                    left, right = relation.sides[0].strip(), _parse(relation.sides[1])
                except MathsSyntaxError:
                    continue
                if left == "y" and {str(s) for s in right.free_symbols} <= {"x"}:
                    curves.append((relation.sides[1], right))
                elif left == "x" and right.is_number:
                    points.append((relation, right))
        if len(curves) != 2 or not points:
            continue
        for relation, point in points:
            at = value_of(point, {})
            one, two = (value_of(c[1], {"x": at}) for c in curves)
            slack = 0.02 if relation.signs[0] != "=" or "." in relation.sides[1] else 0.0
            good = one is not None and two is not None and same(one, two, slack)
            results.append(
                CellResult(
                    element.id,
                    Verdict.HOLDS if good else Verdict.FAILS,
                    f"y={curves[0][0]} and y={curves[1][0]} at {relation.text}: {_near(one)} and {_near(two)}",
                )
            )
    return results


def _near(value: Any) -> str:
    return "none" if value is None else f"{float(value.real):.4g}"
