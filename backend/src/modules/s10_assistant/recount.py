"""The mathematics of an answer, worked out again by program before a student sees it.

The same checker that follows the book's printed solutions follows what the model wrote: what the question and the cited
passage state is taken as given, and every new relation has to hold in it. What cannot be followed is not shown either.
"""

import re
from collections.abc import Sequence

from ..s06_content_prep.worked_solution import Solution, Verdict

MAX_LENGTH = 200
HEAVY = re.compile(r"\^\s*\{?\s*\d{3,}|\^[^^=<>]{0,12}\^|!")
"""A power so large, or a power of a power, that working it out could hold the program up."""


def holds(formula: str, given: Sequence[str], before: Sequence[str]) -> bool:
    """Whether the relation is true of one of the ``given`` texts, after the relations already shown in this answer.

    False too when it cannot be told. The texts are taken apart from each other: two examples may both speak of ``x``.
    """
    if len(formula) > MAX_LENGTH or HEAVY.search(formula):
        return False

    return any(_follows(f"${formula}$", text, [f"${one}$" for one in before]) for text in given or [""])


def _follows(line: str, given: str, before: list[str]) -> bool:
    solution = Solution([given, *before, line])
    solution.give(given)
    for one in before:
        solution.follow("before", one)
    found = solution.follow("line", line)

    # With a reason it holds only for values the checker chose itself, which proves nothing of this question.
    return found.verdict is Verdict.HOLDS and found.claims > 0 and not found.reason
