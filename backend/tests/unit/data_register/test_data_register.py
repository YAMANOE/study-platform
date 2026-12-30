"""Every table and every store has a card in the register of data ownership (D208, D209).

Read from the models, as ``tests/unit/boundaries`` does, so it needs no database.
"""

import copy
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Column, Integer, MetaData, Table

from scripts.data_register import (
    APPROVED,
    FIELDS,
    PAGE,
    REGISTER,
    model_metadata,
    problems_in,
    read_register,
    render,
)
from src.infrastructure.config.settings import settings

PLAN = Path(__file__).resolve().parents[4] / "docs" / "plan"
SHEET = "s08_practice.sheet"

Register = dict[str, Any]


@pytest.fixture(scope="module")
def metadata() -> MetaData:
    return model_metadata()


@pytest.fixture
def register() -> Register:
    return copy.deepcopy(read_register())


def test_the_register_is_right(register: Register, metadata: MetaData):
    assert problems_in(register, metadata) == []


def test_the_page_is_up_to_date(register: Register):
    assert PAGE.read_text(encoding="utf-8") == render(register), "run: python scripts/data_register.py"


def test_every_approved_word_is_in_the_plan():
    """The scale is the owners'. A word that is not in 28-Data.md was made up here, or taken out there."""
    text = (PLAN / "28-Data.md").read_text(encoding="utf-8")

    assert [word for words in APPROVED.values() for word in words if word not in text] == []


def test_every_decision_named_is_in_the_log():
    log = set(re.findall(r"^\*\*(D\d+)\*\*", (PLAN / "00-Progress.md").read_text(encoding="utf-8"), re.MULTILINE))
    named = set(re.findall(r"\bD\d{2,3}\b", REGISTER.read_text(encoding="utf-8")))

    assert named
    assert named - log == set()


def test_every_place_the_settings_name_has_a_card(register: Register):
    """The settings are how this program is told of a place to keep things, so a new one shows up here."""
    places = [name for name in type(settings).model_fields if re.search(r"(_REDIS_DB|_STORAGE_DIR|LOG_FILE_PATH)$", name)]
    where = " ".join(store["where"] for store in register["store"].values())

    assert len(places) >= 5
    assert [name for name in places if name not in where] == []


# --- the check itself -------------------------------------------------------------------------------------------------


def test_a_table_without_a_card_is_found(register: Register):
    models = MetaData()
    for table in model_metadata().tables.values():
        table.to_metadata(models)
    Table("seat", models, Column("id", Integer, primary_key=True), schema="s02_schools")

    assert problems_in(register, models) == ["s02_schools.seat: the table has no card in data_register.toml"]


def test_a_card_for_a_table_that_is_gone_is_found(register: Register, metadata: MetaData):
    register["table"]["s08_practice.gone"] = {**register["table"][SHEET]}

    assert "s08_practice.gone: the card names a table that no model declares" in problems_in(register, metadata)


@pytest.mark.parametrize("field", FIELDS)
def test_a_card_that_lacks_a_field_is_found(register: Register, metadata: MetaData, field: str):
    del register["table"][SHEET][field]

    assert f"{SHEET}: it lacks {field}" in problems_in(register, metadata)


def test_a_store_without_its_place_is_found(register: Register, metadata: MetaData):
    del register["store"]["logs"]["where"]

    assert problems_in(register, metadata) == ["logs: it lacks where"]


@pytest.mark.parametrize("field", APPROVED)
def test_a_value_that_is_not_approved_is_found(register: Register, metadata: MetaData, field: str):
    register["table"][SHEET][field] = "سرّي"

    assert f"{SHEET}: {field} is 'سرّي', which 28-Data.md does not approve" in problems_in(register, metadata)


def test_sensitivity_cannot_be_left_open(register: Register, metadata: MetaData):
    register["table"][SHEET]["sensitivity"] = "open (D209): not looked at yet"

    assert len(problems_in(register, metadata)) == 1


def _change(field: str, value: object) -> Callable[[Register], None]:
    return lambda register: register["table"][SHEET].update({field: value})


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (_change("purpose", " "), "purpose is empty"),
        (_change("keep", "open"), "keep is open without saying which decision settles it and why"),
        (_change("keep", "Open: later"), "keep is open without saying which decision settles it and why"),
        (_change("retention", "a year"), "retention is not a field of a card"),
        (_change("relations", ["s01_identity.pupil"]), "relations names s01_identity.pupil, which has no card"),
        (_change("owner", "s09_exams"), "owner is not s08_practice, whose schema the table is in (D250)"),
        (_change("version", "none"), "version does not mention the column revision"),
        (_change("version", "`revision` and `edition`"), "version names the column edition, which the table does not have"),
        (_change("loss", "يمكن إعادة بنائه"), "rebuilt_from has to name the original when it can be rebuilt, and only then"),
        (_change("nature", "قابلة لإعادة البناء"), "a copy that can be rebuilt has a loss that says otherwise"),
    ],
)
def test_a_wrong_card_is_found(register: Register, metadata: MetaData, change: Callable[[Register], None], problem: str):
    change(register)

    assert f"{SHEET}: {problem}" in problems_in(register, metadata)


def test_a_relation_a_foreign_key_proves_cannot_be_left_out(register: Register, metadata: MetaData):
    register["table"]["s08_practice.archived_sheet"]["relations"] = []

    assert problems_in(register, metadata) == [
        f"s08_practice.archived_sheet: relations lacks {SHEET}, which a foreign key points at"
    ]


def test_a_missing_kind_names_its_module_and_its_decisions(register: Register, metadata: MetaData):
    register["missing"] = [{"kind": "Tickets", "module": "support", "decisions": ["D38"]}, {"kind": "Seats"}]

    assert problems_in(register, metadata) == [
        "missing, Tickets: 'support' is no module",
        "missing, Seats: it needs kind, module and decisions, and nothing else",
    ]
