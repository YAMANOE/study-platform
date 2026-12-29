"""The one place a method of judging mastery fits into (D140, D142).

The documents say what must hold and leave the method and its numbers open, so there is none here until the owner chooses:
``METHOD`` is ``None``, and nothing is called mastered. A method is one function from a history to one of the categories.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol


class Category(StrEnum):
    """The four of «جاهزيتي للامتحان» (D142)."""

    INDEPENDENT = "independent"
    """«أتقنتها بشكل مستقل»"""
    ASSISTED = "assisted"
    """«حلّيتها بمساعدة»"""
    NEEDS_REVIEW = "needs_review"
    """«تحتاج مراجعة»"""
    UNTRIED = "untried"
    """«لسّه ما جرّبتها»"""


@dataclass(frozen=True)
class Try:
    """One answered question on the idea. A question left blank is none (D141)."""

    at: datetime
    question: str
    """The same for the same question, so that solving it again is no new application."""
    correct: bool
    independent: bool
    """Without a hint or the solution. Always so in an exam."""


class Method(Protocol):
    name: str

    def category(self, history: Sequence[Try]) -> Category:
        """Of one idea, from at least one try, the oldest first."""
        ...


METHOD: Method | None = None


def categorise(history: Sequence[Try], method: Method | None) -> Category | None:
    """``None`` while no method is chosen. An idea never tried is no weakness, whatever the method (D142)."""
    if not history:
        return Category.UNTRIED
    if method is None:
        return None

    return method.category(sorted(history, key=lambda one: (one.at, one.question)))
