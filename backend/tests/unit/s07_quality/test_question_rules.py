"""The gate as rules: what confirms a question, and what a confirmed one may be used for."""

import pytest

from src.modules.s07_quality.question_rules import Grant, OptionsOnly, Reason, State, Stock, Use, Why, decide, uses_of


def test_only_a_question_with_nothing_against_it_is_confirmed():
    assert decide([]).state is State.CONFIRMED
    for reason in Reason:
        assert decide([Why(reason)]).state is not State.CONFIRMED


def test_what_each_finding_leads_to():
    assert decide([Why(Reason.NOT_CHECKED)]).state is State.GENERATED
    assert decide([Why(Reason.NOT_CHECKED), Why(Reason.GENERATOR_HELD)]).state is State.HELD
    assert decide([Why(Reason.CHECKER_HELD), Why(Reason.CHECKER_REJECTED)]).state is State.REJECTED
    assert decide([Why(Reason.VERSE_OR_HADITH)]).needs_specialist
    assert not decide([Why(Reason.CHECKER_HELD)]).needs_specialist


@pytest.mark.parametrize("state", [state for state in State if state is not State.CONFIRMED])
def test_a_question_that_is_not_confirmed_may_be_used_for_nothing(state: State):
    for stock in Stock:
        assert uses_of(state, stock, OptionsOnly.PASSED, Grant.FULL) == frozenset()


@pytest.mark.parametrize("result", [OptionsOnly.FAILED, OptionsOnly.NOT_MEASURED])
def test_a_question_that_can_be_guessed_is_for_practice_alone(result: OptionsOnly):
    assert uses_of(State.CONFIRMED, Stock.PRACTICE, result, Grant.FULL) == {Use.PRACTICE, Use.SIMILAR}
    assert uses_of(State.CONFIRMED, Stock.EXAM, result, Grant.FULL) == frozenset()


def test_exams_have_a_stock_of_their_own():
    assert Use.EXAM not in uses_of(State.CONFIRMED, Stock.PRACTICE, OptionsOnly.PASSED, Grant.FULL)
    assert uses_of(State.CONFIRMED, Stock.EXAM, OptionsOnly.PASSED, Grant.FULL) == {Use.EXAM, Use.MASTERY, Use.UNLOCK}


@pytest.mark.parametrize(("stock", "allowed"), [(Stock.PRACTICE, {Use.PRACTICE, Use.SIMILAR}), (Stock.EXAM, set())])
def test_a_set_given_for_practice_opens_nothing_else(stock: Stock, allowed: set[Use]):
    assert uses_of(State.CONFIRMED, stock, OptionsOnly.PASSED, Grant.PRACTICE_ONLY) == allowed
