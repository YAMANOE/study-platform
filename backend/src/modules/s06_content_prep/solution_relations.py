"""Cut a printed line into relations: ``x=2, 3`` is ``x=2`` and ``x=3``, and ``a=b=c`` is one chain."""

import re
from dataclasses import dataclass

from .maths_value import RELATION


@dataclass(frozen=True)
class Relation:
    sides: list[str]
    signs: list[str]
    text: str


def split(text: str, separators: str) -> list[str]:
    """Cut at separators (a pattern) that stand outside every bracket."""
    parts, depth, start, at = [], 0, 0, 0
    while at < len(text):
        if text.startswith((r"\langle", r"\{", r"\begin"), at):
            depth += 1
        elif text.startswith((r"\rangle", r"\}", r"\end"), at):
            depth -= 1
        elif text[at] in "([{" and text[at - 1 : at] != "\\":
            depth += 1
        elif text[at] in ")]}" and text[at - 1 : at] != "\\":
            depth -= 1
        if depth == 0 and (match := re.compile(separators).match(text, at)):
            parts.append(text[start:at])
            start = at = match.end()
            continue
        at += 2 if text[at] == "\\" and text[at + 1 : at + 2] in "{}" else 1
    return [p.strip() for p in [*parts, text[start:]]]


_OR = r"\\quad|\\text\{\s*(?:or|and|أو|و)\s*\}|\\rightarrow|\\Rightarrow"


def _sides(piece: str) -> tuple[list[str], list[str]]:
    """Cut at the relation signs that stand outside every bracket, so not at the one of ``|_{x=2}``."""
    sides = split(piece, RELATION.pattern)
    signs, at = [], 0
    for side in sides[:-1]:
        at = piece.index(side, at) + len(side)
        match = RELATION.match(piece[at:].lstrip())
        if match is None:
            raise ValueError("a relation sign is lost")
        signs.append(match[1])
        at += len(piece[at:]) - len(piece[at:].lstrip()) + match.end()
    return sides, signs


def relations_of(maths: str) -> list[Relation]:
    """``x=2, 3`` is ``x=2`` and ``x=3``. A piece without a relation sign has one side."""
    found: list[Relation] = []
    for piece in (p for part in split(maths, _OR) for p in split(part, r"(?<!\\),") if p and p != r"\ldots"):
        sides, signs = _sides(piece)
        if not signs and found and found[-1].signs in (["="], [r"\approx"]) and found[-1].sides[0]:
            if found[-1].sides[0].startswith("(") or not re.match(r"\\?[a-zA-Z]+$", found[-1].sides[0]):
                continue
            sides, signs = [found[-1].sides[0], piece], found[-1].signs
        found.append(Relation(sides, signs, piece))
    return found
