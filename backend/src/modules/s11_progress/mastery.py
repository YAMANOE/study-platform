"""The one place where mastery is judged (D140, D142, D286).

A method is one function from the history of an idea to one of the categories and a day to come back to it. Only tries are
stored and never the verdict, so the method can change and no one loses a record. ``method_for`` says when it may be used.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Protocol

from .planner.constants import JORDAN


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


@dataclass(frozen=True)
class Standing:
    category: Category
    due: date
    """From when the idea may be asked again. A date for the plan: never a fault, and never a reason to lose the category."""


class Method(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def questions_needed(self) -> int: ...

    def stand(self, history: Sequence[Try]) -> Standing:
        """Of one idea, from at least one try, the oldest first."""
        ...


@dataclass(frozen=True)
class InARow:
    """Mastered by the last three different questions, right and alone, over two days at least. Lost only by two wrong in a row,
    so one mistake takes nothing away and asks for a short check. Help proves nothing, and neither does the same question
    again. Every number is a setting, because no subject has to take another's (D140).
    """

    name: str = "in_a_row_1"
    """Goes up with any change of the rule or of a number."""
    right: int = 3
    later_days: int = 1
    """Between the first of them and the last."""
    wrong_to_lose: int = 2
    check_after_mistake: int = 2
    reviews: tuple[int, ...] = (3, 7, 21, 60)
    """Days to the next review. One step for each day that ends right."""
    questions_needed: int = 8
    """Different questions an idea must have before it is judged. With four, two in three of the ideas called mastered were not,
    in the simulation behind D286."""

    def stand(self, history: Sequence[Try]) -> Standing:
        run: list[date] = []
        seen: set[str] = set()
        mastered = helped = False
        wrong = 0
        step = step_before = -1
        day = due = history[0].at.astimezone(JORDAN).date()
        for one in history:
            if one.question in seen:
                continue
            seen.add(one.question)
            today = one.at.astimezone(JORDAN).date()
            if today != day:
                # Several answers in one day are one step.
                day, step_before = today, step
            if not one.correct:
                wrong, helped, step = wrong + 1, False, 0
                if not mastered or wrong >= self.wrong_to_lose:
                    mastered, run = False, []
                due = day + timedelta(self.check_after_mistake)
            elif not one.independent:
                helped = True
                due = day + timedelta(self.check_after_mistake)
            else:
                wrong, helped, step = 0, False, min(step_before + 1, len(self.reviews) - 1)
                run.append(day)
                mastered = mastered or (len(run) >= self.right and (day - run[0]).days >= self.later_days)
                due = day + timedelta(self.reviews[step] if mastered else 1)

        if mastered:
            return Standing(Category.INDEPENDENT, due)

        return Standing(Category.ASSISTED if helped else Category.NEEDS_REVIEW, due)


METHOD: Method = InARow()
METHOD_OF_SUBJECT: dict[str, Method] = {}
"""A subject with numbers of its own, by its name."""

REVIEWS_ARE_PLANNED = False
"""Whether «خطتي» brings an idea back on its ``due``. Turned on by the commit that builds that, and by nothing else: without
reviews most of what the rule calls mastered is forgotten by the exam (D286). No setting, so nobody can switch it on early."""


def method_for(subject: str, *, idea_is_registered: bool, questions: int) -> Method | None:
    """The method that may judge this idea today, or ``None`` (D286).

    All three must hold: the idea is in the confirmed register of its lesson, reviews are planned, and the bank has enough
    different ``questions`` on it that may prove mastery.
    """
    method = METHOD_OF_SUBJECT.get(subject, METHOD)
    if not (idea_is_registered and REVIEWS_ARE_PLANNED and questions >= method.questions_needed):
        return None

    return method


def categorise(history: Sequence[Try], method: Method | None) -> Category | None:
    """``None`` while no method may judge. An idea never tried is no weakness, whatever the method (D142).

    One right answer alone falls in none of the four of D142. It is ``NEEDS_REVIEW``, said more kindly (D286).
    """
    if not history:
        return Category.UNTRIED
    if method is None:
        return None

    return method.stand(sorted(history, key=lambda one: (one.at, one.question))).category
