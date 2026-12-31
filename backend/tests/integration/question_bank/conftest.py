from pathlib import Path

import pytest

from tests.integration.library.conftest import shelf  # noqa: F401
from tests.integration.question_bank.helpers import Sets


@pytest.fixture
def sets(tmp_path: Path) -> Sets:
    return Sets(tmp_path)
