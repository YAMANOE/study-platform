"""Read one side of a physics or chemistry line as a tree of numbers, units and named letters.

``maths_value.py`` reads mathematics, where every letter stands alone and units are dropped. Here ``KE_{\\text{i}}``,
``\\Delta T_{\\text{w}}`` and ``\\mathrm{n\\ K}`` are one name each, a unit belongs to the number before it, and ``4.2\\times
10^3`` is one printed number with two digits. Anything else that is not understood raises `MathsSyntaxError`.
"""

import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from .maths_value import MathsSyntaxError
from .quantity_units import Unit, read_unit

_ARABIC = re.compile(r"[\u0600-\u06ff]")
_POWER = r"\s*\\(?:times|cdot)\s*10\s*\^\s*(?:\{\s*([-+]?\d+)\s*\}|(\d))"
_NUMBER = re.compile(r"(\d+(?:\.\d+)?)")
_TEN = re.compile(_POWER)
_FUNCTIONS = ("sin", "cos", "tan", "ln", "log", "exp")
_GREEK = "alpha|beta|gamma|theta|lambda|mu|rho|sigma|tau|phi|omega|epsilon|eta|varepsilon|varphi|delta"
_NAME = re.compile(rf"(?:\\sum|\\Sigma)?\s*(?:\\Delta\s*)?(?:KE|PE|ME|slope|Mr|\\(?:{_GREEK})(?![a-zA-Z])|[a-zA-Z])", re.ASCII)
_CELSIUS = re.compile(r"\^\s*(?:\{\s*\\circ\s*\}|\\circ)\s*\\(?:text|mathrm)\s*\{\s*C\s*\}")
_EXPONENT = re.compile(r"\s*\^\s*(?:\{\s*(-?\d)\s*\}|(\d))")
_WORDS = re.compile(r"\\(text|mathrm|mathit|textit|operatorname)\s*(?=\{)")
_DROPPED = re.compile(r"\\left(?![a-zA-Z])|\\right(?![a-zA-Z])|\\displaystyle|\\[,;:!>]|\\qquad|\\quad")
_LOOKS = re.compile(r"\\(?:cancel|bcancel|xcancel|boldsymbol|mathbf|bold|boxed|overline|bar|vec)\s*(?=\{)")


@dataclass(eq=False)
class Node:
    """``kind``: number, unit, name, +, -, *, /, ^, neg, sqrt, call."""

    kind: str
    parts: list["Node"] = field(default_factory=list)
    value: float = 0.0
    half: float = 0.0
    """Of a number: half a unit of its last printed place."""
    name: str = ""
    unit: Unit | None = None

    def walk(self) -> Iterator["Node"]:
        yield self
        for part in self.parts:
            yield from part.walk()


def braces(text: str, at: int) -> tuple[str, int]:
    """What the brace at ``at`` holds, and the place after it."""
    depth = 0
    for index in range(at, len(text)):
        if text[index] == "{" and text[index - 1 : index] != "\\":
            depth += 1
        elif text[index] == "}" and text[index - 1 : index] != "\\":
            depth -= 1
            if depth == 0:
                return text[at + 1 : index], index + 1
    raise MathsSyntaxError("a brace is not closed")


def _open_looks(text: str) -> str:
    while match := _LOOKS.search(text):
        inner, end = braces(text, match.end())
        text = f"{text[: match.start()]} {inner} {text[end:]}"
    return text


def clean_name(text: str) -> str:
    """One spelling for ``v_{\\text{f}}``, ``v_f`` and ``v_{\\mathrm{f}}``; ``F_{ext.}`` is ``F_ext``."""
    text = re.sub(r"\\(?:text|mathrm|mathit|textit)\s*", "", text)
    text = re.sub(r"\\(?:sum|Sigma)\s*", "Σ", text)
    text = re.sub(r"\\Delta\s*", "Δ", text).replace("\\ ", " ")
    return re.sub(r"[{}\\.]", "", " ".join(text.split())).strip()


def _subscripts_inside(text: str) -> str:
    """``(mc\\Delta T)_{\\text{w}}`` is ``m_w c_w \\Delta T_w``; numbers in such brackets stay as they are."""
    while match := re.search(r"\)\s*_\s*(?=\{|[a-z])", text):
        inner, end = braces(text, match.end()) if text[match.end()] == "{" else (text[match.end()], match.end() + 1)
        depth, start = 0, match.start()
        while start >= 0:
            depth += {")": 1, "(": -1}.get(text[start], 0)
            if depth == 0:
                break
            start -= 1
        else:
            raise MathsSyntaxError("a bracket is not opened")
        body = text[start : match.start() + 1]
        if not re.search(r"\\(?:text|mathrm|frac|sqrt)", body):
            parts = re.split(r"(\\Delta\s*[a-zA-Z]|\\[a-zA-Z]+|[a-zA-Z])(\s*_)?", body)
            body = "".join(
                part + (f"_{{{inner}}}" if n % 3 == 1 and not parts[n + 1] and _is_letter(part) else "")
                for n, part in enumerate(parts)
                if part is not None
            )
        text = body.join((text[:start], text[end:]))
    return text


def _is_letter(part: str) -> bool:
    return bool(re.fullmatch(rf"(?:\\Delta\s*)?[a-zA-Z]|\\(?:{_GREEK})", part))


# --- tokens ----------------------------------------------------------------------------------------------------------------


def _tokens(text: str) -> list[Node | str]:
    """Numbers, units and names as nodes; the rest as the signs that are printed."""
    if _ARABIC.search(text):
        raise MathsSyntaxError("a side is written in words")
    if re.search(r"\\frac\s*\{\s*d\s*(?:\^|[a-zA-Z]?\s*\})|\\(?:lim|int|begin|pm|infty)(?![a-zA-Z])", text):
        raise MathsSyntaxError("not arithmetic of quantities")
    text = _subscripts_inside(_open_looks(_DROPPED.sub(" ", text)))
    text = re.sub(rf"\(\s*({_CELSIUS.pattern})\s*\)(?=\s*\^)", r"\1", text)  # (°C)^{-1}
    text = text.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    if whole := re.fullmatch(r"\s*([a-zA-Z])(?:\s|\\ )*\\%\s*", text):
        return [Node("name", name=f"{whole[1]} %")]
    found: list[Node | str] = []
    at = 0
    while at < len(text):
        rest = text[at:]
        if match := re.match(r"\\ |\s+", rest):
            spaced = match[0] == "\\ "
            at += match.end()
            if spaced and found and _is(found[-1], "number") and re.match(r"g(?![a-zA-Z_])", text[at:]):
                found.append(Node("unit", unit=read_unit("g")))
                at += 1
            continue
        if match := _CELSIUS.match(rest):
            at += match.end()
            power = _EXPONENT.match(text, at)
            at = power.end() if power else at
            _add_unit(found, "°C" + (f"^{power[1] or power[2]}" if power else ""))
            continue
        if match := re.match(r"\^\s*(?:\{\s*\\circ\s*\}|\\circ)", rest):
            found.append(Node("unit", unit=Unit(math.pi / 180, ())))
            at += match.end()
            continue
        if match := _NUMBER.match(rest):
            places = len(match[1].partition(".")[2])
            at += match.end()
            size = 0
            if not (found and found[-1] in ("^", "/")) and (ten := _TEN.match(text, at)):
                size, at = int(ten[1] or ten[2]), ten.end()
            found.append(Node("number", value=float(f"{match[1]}e{size}"), half=_half(float(match[1]), size - places)))
            continue
        if match := re.match(r"\\%", rest):
            found.append(Node("unit", unit=Unit(0.01, ())))
            at += 2
            continue
        if match := _WORDS.match(rest):
            inner, end = braces(text, at + match.end())
            at = _words(found, text, inner, end)
            continue
        if match := _NAME.match(rest):
            at += match.end()
            subscript, at = _subscript(text, at)
            if substance := re.match(r"\s*\\ \s*\\mathit\s*(?=\{)", text[at:]):  # m\ \mathit{NaOH}
                inner, at = braces(text, at + substance.end())
                subscript += f" {clean_name(inner)}"
            if re.match(r"\s*'", text[at:]) or re.match(r"\s*\(\s*(?:[a-z]|\\theta)\s*\)", text[at:]):
                raise MathsSyntaxError("a function")
            found.append(Node("name", name=clean_name(match[0]) + subscript))
            continue
        if match := re.match(r"\\([a-zA-Z]+)|[-+/^(){}\[\]]", rest):
            token = match[1] or match[0]
            if match[1] and token not in ("frac", "sqrt", "times", "cdot", "div", "pi", *_FUNCTIONS):
                raise MathsSyntaxError(f"cannot read {match[0]}")
            at += match.end()
            found.append(Node("number", value=math.pi) if token == "pi" else token)
            continue
        raise MathsSyntaxError(f"cannot read {rest[:1]}")
    return found


def _half(value: float, place: int) -> float:
    """Half a unit of the last printed place. A printed 0 is not a rounded number."""
    return 0.5 * 10.0**place if value else 1e-300


def _is(token: Node | str, *kinds: str) -> bool:
    return isinstance(token, Node) and token.kind in kinds


def _subscript(text: str, at: int) -> tuple[str, int]:
    match = re.match(r"\s*_\s*", text[at:])
    if not match:
        return "", at
    at += match.end()
    if text[at] == "{":
        inner, at = braces(text, at)
        return "_" + clean_name(inner), at
    if word := _WORDS.match(text, at):
        inner, at = braces(text, word.end())
        return "_" + clean_name(inner), at
    return "_" + text[at], at + 1


def _add_unit(found: list[Node | str], text: str) -> None:
    """A unit goes on from the one before it when that one ends with a slash: ``\\text{ mm/}^\\circ\\text{C}``."""
    if found and _is(found[-1], "unit") and found[-1].name:  # type: ignore[union-attr]
        text = found.pop().name + text  # type: ignore[union-attr]
    if text.endswith("/"):
        found.append(Node("unit", name=text))
        return
    unit = read_unit(text)
    if unit is None:
        raise MathsSyntaxError(f"an unknown unit: {text[:20]}")
    found.append(Node("unit", unit=unit))


def _words(found: list[Node | str], text: str, inner: str, end: int) -> int:
    """Upright words: a unit after a number, or else a name such as ``\\mathrm{n\\ K}``. Returns the place after them."""
    if match := re.match(r"\s*(\d+(?:\.\d+)?)(?:\\ |\s)+(?=\S)", inner):  # \mathrm{284\ g\ P_4O_{10}}
        found.append(Node("number", value=float(match[1]), half=_half(float(match[1]), -len(match[1].partition(".")[2]))))
        inner = inner[match.end() :]
    last = found[-1] if found else ""
    after = _is(last, "number", "unit") or last in (")", "}")
    subscripted = re.match(r"\s*_", text[end:])
    if (after or (_is(last, "name") and re.match(r"\s|\\ ", inner))) and not subscripted:
        if power := _EXPONENT.match(text, end):
            inner, end = f"{inner.strip()}^{power[1] or power[2]}", power.end()
        while more := re.match(r"\s*/\s*\\(?:text|mathrm)\s*(?=\{)", text[end:]):  # \text{ cm}^2/\text{s}
            under, end = braces(text, end + more.end())
            power = _EXPONENT.match(text, end)
            end = power.end() if power else end
            inner = f"{inner.strip()}/{under.strip()}" + (f"^{power[1] or power[2]}" if power else "")
        _add_unit(found, inner.strip())
        return end
    if after or _is(last, "name"):
        raise MathsSyntaxError(f"words inside the maths: {inner[:20]}")
    if "=" in inner:
        raise MathsSyntaxError("a relation inside words")
    subscript, end = _subscript(text, end)
    if not inner.strip():
        raise MathsSyntaxError("empty words")
    found.append(Node("name", name=clean_name(inner) + subscript))
    return end


# --- the tree --------------------------------------------------------------------------------------------------------------


class _Reader:
    def __init__(self, tokens: list[Node | str]) -> None:
        self.tokens, self.at = tokens, 0

    def peek(self) -> Node | str:
        return self.tokens[self.at] if self.at < len(self.tokens) else ""

    def take(self, wanted: str = "") -> Node | str:
        token = self.peek()
        if token == "" or (wanted and token != wanted):
            raise MathsSyntaxError(f"expected {wanted or 'more'}")
        self.at += 1
        return token

    def sum(self) -> Node:
        value = self.product()
        while self.peek() in ("+", "-"):
            value = Node(str(self.take()), [value, self.product()])
        return value

    def product(self) -> Node:
        if self.peek() in ("+", "-"):
            sign = self.take()
            inner = self.product()
            return Node("neg", [inner]) if sign == "-" else inner
        value = self.power()
        while (token := self.peek()) != "":
            if token in ("times", "cdot"):
                self.take()
                value = Node("*", [value, self.signed()])
            elif token in ("div", "/"):
                self.take()
                value = Node("/", [value, self.signed()])
                if self.starts():
                    raise MathsSyntaxError("a quotient on one line that can be read in two ways")
            elif self.starts():
                value = Node("*", [value, self.power()])
            else:
                break
        return value

    def signed(self) -> Node:
        if self.peek() == "-":
            self.take()
            return Node("neg", [self.power()])
        return self.power()

    def starts(self) -> bool:
        token = self.peek()
        return isinstance(token, Node) or token in ("(", "[", "{", "frac", "sqrt", *_FUNCTIONS)

    def power(self) -> Node:
        value = self.atom()
        while self.peek() == "^":
            self.take()
            value = Node("^", [value, self.group()])
        if self.peek() != "" and _is(self.peek(), "unit") and value.kind != "name":
            value = Node("*", [value, self.take()])  # type: ignore[list-item]
        return value

    def group(self) -> Node:
        if self.peek() == "{":
            self.take()
            value = self.sum()
            self.take("}")
            return value
        return self.atom()

    def atom(self) -> Node:
        token = self.take()
        if isinstance(token, Node):
            if token.kind == "unit" and token.unit is None:
                raise MathsSyntaxError("a unit is cut off")
            return token
        if token in ("(", "[", "{"):
            value = self.sum()
            self.take({"(": ")", "[": "]", "{": "}"}[token])
            return value
        if token == "frac":
            return Node("/", [self.group(), self.group()])
        if token == "sqrt":
            if self.peek() == "[":
                raise MathsSyntaxError("a root that is not a square root")
            return Node("sqrt", [self.group()])
        if token in _FUNCTIONS:
            name = str(token)
            if self.peek() == "^":
                self.take()
                power = self.group()
                if power.kind != "neg" or power.parts[0].value != 1:
                    raise MathsSyntaxError("a power of a function")
                name = "a" + name
            argument = self.power()
            if self.starts() and self.peek() not in ("(", "["):
                raise MathsSyntaxError(f"the argument of {name} can be read in two ways")
            return Node("call", [argument], name=name)
        raise MathsSyntaxError(f"cannot read {token}")


def read_side(text: str) -> Node:
    """One side of a relation."""
    reader = _Reader(_tokens(text))
    value = reader.sum()
    if reader.peek() != "":
        raise MathsSyntaxError("something is left over")
    return value


def printed_number(node: Node) -> Node | None:
    """The number of a side that holds one printed number, with or without a sign and a unit."""
    if node.kind == "neg":
        return printed_number(node.parts[0])
    if node.kind == "*" and node.parts[1].kind == "unit":
        return printed_number(node.parts[0])
    return node if node.kind == "number" and node.half else None


_UNIT_IN = re.compile(
    r"(?:(?<=[\d})])|\\pi)(?:\s|\\[ ,;:!])*\\(?:text|mathrm)\s*(?=\{)"
    rf"|{_CELSIUS.pattern}"
    r"|\\(?:text|mathrm)\s*(?=\{\s*\d+(?:\.\d+)?(?:\\ |\s)+[a-zA-Z])"
)


def has_unit(maths: str) -> bool:
    """Whether the maths prints a number with a unit other than a plain angle."""
    for match in _UNIT_IN.finditer(maths):
        if match[0].endswith("}"):
            return True
        inner = re.sub(r"^\s*\d+(?:\.\d+)?(?:\\ |\s)+", "", braces(maths, match.end())[0])
        unit = read_unit(inner.strip().rstrip("/"))
        if unit is not None and unit.dimension:
            return True
    return bool(re.search(r"\d\s*(?:\\ g(?![a-zA-Z])|(?:\\ )?\s*\\%)", maths))
