from pathlib import Path

import pytest

from src.modules.s07_quality import question_files
from tests.integration.library.conftest import shelf  # noqa: F401
from tests.integration.question_bank.helpers import Sets


@pytest.fixture(autouse=True)
def a_set_of_one_can_be_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(question_files, "GATE_MIN_TRIED", 1)


@pytest.fixture
def sets(tmp_path: Path) -> Sets:
    return Sets(tmp_path)
