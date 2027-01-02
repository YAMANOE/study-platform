"""Who may bring an exam in from a file, and what stops one. The words are made up."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.config.base import EnvironmentOption
from src.infrastructure.config.settings import settings
from src.modules.s07_quality.exam_release import ExamRelease, ReleaseError, read_release
from src.modules.s07_quality.protected_wording import ProtectedWording
from src.modules.s09_exams.load import check_ledger, check_wording, main
from tests.integration.exams.helpers import SVG, release

LINE = {"generator_agent": "writer", "checker_agent": "checker", "recorded_by": "orchestrator", "use": "full"}


@pytest.fixture
def exam(tmp_path: Path) -> Path:
    file = tmp_path / "exam.json"
    file.write_text(json.dumps(release()))
    return file


def ledger(exam: Path, **changes: str) -> Path:
    file = exam.with_name("ledger.jsonl")
    file.write_text(json.dumps({**LINE, "exam_sha256": hashlib.sha256(exam.read_bytes()).hexdigest(), **changes}))
    return file


@pytest.mark.parametrize(
    "changes", [{"use": "practice_only"}, {"exam_sha256": "0"}, {"recorded_by": "writer"}, {"checker_agent": "Writer"}]
)
def test_an_exam_needs_a_line_of_the_ledger_with_full_use(exam: Path, changes: dict[str, str]):
    check_ledger(exam, ledger(exam))
    with pytest.raises(ReleaseError):
        check_ledger(exam, ledger(exam, **changes))
    with pytest.raises(ReleaseError, match="--ledger"):
        check_ledger(exam, None)


@pytest.mark.parametrize(
    "changed",
    [
        {"text": "ما معنى قلم أزرق كبير؟"},
        {"solution": ["قلم أزرق کبیر"]},
        {"figure": {"svg": SVG.replace("</svg>", "<text>قلم أزرق كبير</text></svg>")}},
        {"idea": "قلم أزرق كبير"},
        {"text": "عنده قلم", "solution": ["أزرق كبير"]},
    ],
)
def test_words_of_a_verse_stop_an_exam(changed: dict[str, Any]):
    wording = ProtectedWording(["قلم أزرق كبير"])
    made = release()
    check_wording(ExamRelease.model_validate(made), wording)
    made["questions"][0] |= changed
    with pytest.raises(ReleaseError, match="q1"):
        check_wording(ExamRelease.model_validate(made), wording)


def test_a_broken_file_does_not_print_what_it_says(tmp_path: Path):
    (tmp_path / "exam.json").write_text(json.dumps(release(title=["قلم أزرق كبير"]), ensure_ascii=False))
    with pytest.raises(ReleaseError) as error:
        read_release(tmp_path / "exam.json")

    assert "title" in str(error.value) and "أزرق" not in str(error.value)


async def test_an_unreviewed_exam_stays_on_a_developers_machine(
    exam: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(settings, "ENVIRONMENT", EnvironmentOption.PRODUCTION)
    with pytest.raises(SystemExit):
        await main(["--exam", str(exam), "--unreviewed", "--scripture-digests", str(exam.parent)])

    assert "developer" in capsys.readouterr().err
