"""The catalogue against the owner's plan file, so that neither changes without the other (D194, D251)."""

from pathlib import Path

import pytest

from src.modules.s01_identity.student.constants import MAX_DEVICES
from src.modules.s04_entitlements.access import Standing, refusal, require_feature
from src.modules.s04_entitlements.catalogue import FEATURES, PERIOD_QUOTAS, FixedLimit, Plan, feature_of, features_in
from src.modules.s04_entitlements.constants import FEATURE_KEY_MAX_LENGTH
from src.modules.s04_entitlements.service import read_catalogue

PLAN_FILE = Path(__file__).resolve().parents[4] / "docs" / "plan" / "Student-Plans-AR.md"
EXPECTED = {Plan.BASIC: 43, Plan.PLUS: 56, Plan.PRO: 61}
MARKS = {"✓": True, "—": False}


def tables_of_the_plan_file() -> list[tuple[str, str, frozenset[Plan], str]]:
    """Section, title, plans and references of every row of a feature table, in order."""
    rows, section, in_features = [], "", False
    for line in PLAN_FILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line.removeprefix("## ").strip()
        if not line.startswith("|"):
            in_features = False
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells == ["الميزة", "Basic", "Plus", "Pro", "المرجع"]:
            in_features = True
        elif in_features and not set(cells[0]) <= set(":-"):
            title, *marks, references = cells
            # A mark that is neither of the two fails here rather than reading as "locked".
            plans = frozenset(plan for plan, mark in zip(Plan, marks, strict=True) if MARKS[mark])
            rows.append((section, title, plans, references))

    return rows


def test_the_catalogue_is_the_plan_file_row_by_row():
    catalogue = [
        (
            feature.section,
            feature.title,
            frozenset(plan for plan in Plan if feature.key in features_in(plan)),
            feature.references,
        )
        for feature in FEATURES.values()
    ]

    assert catalogue == tables_of_the_plan_file()


def test_the_counts_are_43_then_56_then_61():
    assert {plan: len(features_in(plan)) for plan in Plan} == EXPECTED
    assert [(plan.feature_count, plan.added_count) for plan in read_catalogue().plans] == [(43, 43), (56, 13), (61, 5)]


def test_each_plan_holds_everything_the_one_before_it_does():
    assert features_in(Plan.BASIC) < features_in(Plan.PLUS) < features_in(Plan.PRO) == set(FEATURES)


def test_the_limits_are_the_numbers_the_file_gives():
    limits = {key: feature.fixed_limits for key, feature in FEATURES.items() if feature.fixed_limits}

    assert limits == {
        "practice.hints": (FixedLimit(2, "question"),),
        "rights.devices": (FixedLimit(MAX_DEVICES, "registered_devices"), FixedLimit(1, "active_study_sessions")),
    }
    assert "تلميحان للسؤال كحد أقصى" in FEATURES["practice.hints"].title
    assert "ثلاثة أجهزة" in FEATURES["rights.devices"].title


def test_a_quota_is_only_for_a_counted_feature_the_plan_opens():
    for (plan, key), limit in PERIOD_QUOTAS.items():
        assert feature_of(key).unit is not None
        assert key in features_in(plan)
        assert limit > 0


def test_keys_fit_their_column():
    assert max(map(len, FEATURES)) <= FEATURE_KEY_MAX_LENGTH


def test_an_unknown_key_fails_when_the_route_is_declared():
    with pytest.raises(ValueError, match=r"book\.nothing"):
        require_feature("book.nothing")


@pytest.mark.parametrize("consented", [True, False])
@pytest.mark.parametrize("plan", [None, *Plan])
def test_the_trial_lesson_opens_what_basic_has_and_no_more(plan: Plan | None, consented: bool):
    standing = Standing(consented=consented, plan=plan)
    opened = {key for key, feature in FEATURES.items() if refusal(standing, feature, trial_lesson=True) is None}

    assert opened == features_in(Plan.BASIC) | (features_in(plan) if plan and consented else frozenset())
