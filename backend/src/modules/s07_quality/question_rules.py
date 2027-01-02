"""The gate a generated question passes before a student sees it, as pure rules (10-Quality-Publishing.md, D258).

There is no teacher reviewer for now, so the independent checker's verdict is the gate, and what cannot be verified is
held. ``models.QuestionRelease`` repeats the rules as constraints: a row that breaks one cannot be stored.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    GENERATED = "generated"
    """No independent checker has judged this version."""
    CONFIRMED = "confirmed"
    HELD = "held"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    """Taken back after it was confirmed (D114)."""


class Use(StrEnum):
    """What a question may be used for. Each is allowed on its own."""

    PRACTICE = "practice"
    SIMILAR = "similar"
    """«جرّب سؤال مشابه» (D100)."""
    EXAM = "exam"
    MASTERY = "mastery"
    """Whether its answer says anything about mastery (D140)."""
    UNLOCK = "unlock"
    """Whether its answer may open the next lesson."""


class Stock(StrEnum):
    """Exams are made from a stock of their own, apart from practice (D131)."""

    PRACTICE = "practice"
    EXAM = "exam"


class Grant(StrEnum):
    """What the ledger lets a checked set be used for, whatever its checker found."""

    PRACTICE_ONLY = "practice_only"
    FULL = "full"
    EXAM = "exam"
    """An exam in a file of its own. A set of questions never has it."""


class OptionsOnly(StrEnum):
    """What came of guessing the answers of the set from their options alone (06-Question-Generator.md, step 5)."""

    PASSED = "passed"
    FAILED = "failed"
    NOT_MEASURED = "not_measured"


class Reason(StrEnum):
    """Why a question is not confirmed. A detail beside it carries the checker's own words."""

    NOT_CHECKED = "not_checked"
    CHECKER_HELD = "checker_held"
    CHECKER_REJECTED = "checker_rejected"
    ANSWERS_DIFFER = "answers_differ"
    GENERATOR_HELD = "generator_held"
    GENERATOR_FAILED = "generator_failed"
    VERSE_OR_HADITH = "verse_or_hadith"
    """It depends on a verse or a hadith, which only a page's picture may show."""
    WORDING_REMOVED = "wording_removed"
    """It held words of a verse or a hadith. They were not stored."""
    WORDING_SUSPECTED = "wording_suspected"
    """It was in use, and may hold words of a verse or a hadith. It waits for a checker who looks at them."""
    SPECIALIST = "specialist"
    """A specialist in the subject has to see it first."""
    LATER_LESSON = "later_lesson"
    """It rests on a page of a lesson after its own (D86)."""
    REVEALED_EARLIER = "revealed_earlier"
    """An earlier question of the lesson gives its answer away (D66)."""


NEEDS_SPECIALIST = {Reason.VERSE_OR_HADITH, Reason.WORDING_REMOVED, Reason.SPECIALIST}
"""Nothing clears these today: no specialist review exists to record."""
_REJECTS = {Reason.CHECKER_REJECTED, Reason.GENERATOR_FAILED}


@dataclass(frozen=True)
class Why:
    reason: Reason
    detail: str | None = None


@dataclass(frozen=True)
class Decision:
    state: State
    reasons: tuple[Why, ...]

    @property
    def needs_specialist(self) -> bool:
        return any(why.reason in NEEDS_SPECIALIST for why in self.reasons)


def decide(reasons: Sequence[Why]) -> Decision:
    """The state that follows from everything found against a question. Nothing found is what confirms it."""
    found = {why.reason for why in reasons}
    if found & _REJECTS:
        state = State.REJECTED
    elif found - {Reason.NOT_CHECKED}:
        state = State.HELD
    else:
        state = State.GENERATED if found else State.CONFIRMED

    return Decision(state, tuple(reasons))


def uses_of(state: State, stock: Stock, options_only: OptionsOnly, grant: Grant) -> frozenset[Use]:
    """What a question may be used for.

    An answer that can be guessed from the options proves nothing, so a set whose options were not measured is treated as
    one that failed: it is for practice alone. Of the first maths sets a program guessed 51%. So is a set without a full grant.
    """
    if state is not State.CONFIRMED:
        return frozenset()

    allowed = {Use.PRACTICE, Use.SIMILAR} if stock is Stock.PRACTICE else set()
    if options_only is OptionsOnly.PASSED and grant is Grant.FULL:
        allowed |= {Use.MASTERY, Use.UNLOCK}
        if stock is Stock.EXAM:
            allowed.add(Use.EXAM)

    return frozenset(allowed)
