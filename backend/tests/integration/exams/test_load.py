"""Loading an exam from a file: who vouches for it, and no typed verse (D258, D279). Every word here is made up."""

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s07_quality.exam_release import ExamRelease, ReleaseError
from src.modules.s09_exams import load as loader
from src.modules.s09_exams.load import load
from src.modules.s09_exams.models import Exam
from src.modules.s09_exams.publish import publish_exam
from src.modules.s10_assistant import scripture
from tests.integration.exams.helpers import SVG, question, release
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.unit.s07_quality.test_protected_wording import write_digests

LINE = {"generator_agent": "writer", "checker_agent": "checker", "recorded_by": "orchestrator", "use": "exam"}
RUN = "قلم ازرق دفتر"
"""Stands for three words of a hadith, whose digests are made without any alif, and ``ON_PAGE`` for what the lesson's page
prints."""
ON_PAGE = "مسطرة خشبية طويلة"

Load = Callable[..., Any]


@pytest.fixture
async def load_file(shelf: Shelf, db_session: AsyncSession, tmp_path: Path) -> Load:  # noqa: F811
    """Load ``release`` with a good line and good digests, but for what is changed."""
    await shelf.load(db_session)
    (tmp_path / "quoted").mkdir()
    digests = write_digests(tmp_path / "quoted", runs=RUN.replace("ا", ""), on_page=ON_PAGE)

    async def run(line: dict[str, Any] | None = LINE, lines_after: str = "", **more: Any) -> str:
        made = release(**{"kind": "lesson", "lesson": {"book_id": BOOK, "first_page": 10}} | more)
        exam, ledger = tmp_path / "exam.json", tmp_path / "ledger.jsonl"
        exam.write_text(json.dumps(made, ensure_ascii=False))
        named = {"exam_sha256": hashlib.sha256(exam.read_bytes()).hexdigest()} | (line or {})
        ledger.write_text("" if line is None else json.dumps(named) + "\n" + lines_after)
        return await load(db_session, exam, digests, ledger=ledger)

    return run


async def stored(db: AsyncSession) -> list[str]:
    return list(await db.scalars(select(Exam.review_status)))


async def test_an_exam_that_someone_vouches_for(load_file: Load, db_session: AsyncSession):
    assert "added" in await load_file()
    assert "unchanged" in await load_file()
    assert await stored(db_session) == ["reviewed"]


@pytest.mark.parametrize(
    "line",
    [
        None,
        LINE | {"exam_sha256": "0" * 64},
        LINE | {"checker_agent": " Writer "},
        LINE | {"checker_agent": ["writer"]},
        LINE | {"checker_agent": ""},
        LINE | {"generator_agent": "Orchestrator"},
        LINE | {"recorded_by": "someone"},
        LINE | {"use": "full"},
        {name: value for name, value in LINE.items() if name != "use"},
    ],
)
async def test_no_line_or_a_wrong_one_loads_nothing(load_file: Load, db_session: AsyncSession, line: Any):
    with pytest.raises(ReleaseError):
        await load_file(line)
    assert await stored(db_session) == []


async def test_the_ledger_is_asked_for(tmp_path: Path, db_session: AsyncSession):
    exam = tmp_path / "exam.json"
    exam.write_text(json.dumps(release()))

    with pytest.raises(ReleaseError, match="--ledger"):
        await load(db_session, exam, write_digests(tmp_path))


@pytest.mark.parametrize(
    "changed",
    [
        {"text": f"قال {RUN} كبير"},
        {"solution": [RUN]},
        {"idea": RUN},
        {"figure": {"svg": SVG.replace("</svg>", f"<text>{RUN}</text></svg>")}},
        {"figure": {"svg": SVG.replace("<path", f'<path aria-label="{RUN}"')}},
        {"figure": {"svg": SVG, "description": RUN}},
        {"figure": {"svg": SVG.replace("</svg>", f"<!-- {RUN} --></svg>")}},
        {"text": "قلم", "solution": ["ازرق دفتر"]},
        {"text": ON_PAGE},
        {"text": "ق\u200bلم"},
        {"text": "\ufed7ﻠﻢ"},
        {"text": "\u06a9تاب"},
    ],
)
async def test_words_of_a_verse_or_a_hadith_are_found_wherever_they_stand(
    load_file: Load, db_session: AsyncSession, changed: dict[str, Any]
):
    with pytest.raises(ReleaseError, match="q1") as refused:
        await load_file(questions=[question(1) | changed])

    assert not [word for word in RUN.split() if word in str(refused.value)]
    assert await stored(db_session) == []


async def test_chance_is_cleared_for_one_question_of_one_exam(load_file: Load, db_session: AsyncSession, tmp_path: Path):
    """Two everyday words that the page also prints. The refusal names what to clear, and never the words."""
    alike = [question(1, text="عنده مسطرة خشبية"), question(2)]
    with pytest.raises(ReleaseError, match=r"q1 \(not certain: ") as refused:
        await load_file(questions=alike)
    runs = re.findall(r"\b[0-9a-f]{10}\b", str(refused.value))
    line = {"id": "TEST-1/q1", "runs": runs, "reason": "everyday words", "by": "a reader", "judged_on": "page picture"}
    (tmp_path / "quoted" / "cleared.jsonl").write_text(json.dumps(line))

    with pytest.raises(ReleaseError, match="q2"):
        await load_file(questions=[question(1), question(2, text="عنده مسطرة خشبية")])
    assert "added" in await load_file(questions=alike)


async def test_the_quran_is_looked_for_whoever_stores_an_exam(db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    made_up = ["كلمه", "اخري", "بعدها", "كلمه"]
    monkeypatch.setattr(scripture, "_digests", lambda: scripture.digest(made_up))
    exam = ExamRelease.model_validate(release(questions=[question(1, text=" ".join(made_up))]))

    with pytest.raises(ReleaseError, match="verse"):
        await publish_exam(db_session, exam, allow_unreviewed=True)


async def test_an_unreviewed_exam_is_for_development_and_says_so(
    tmp_path: Path, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    exam = tmp_path / "exam.json"
    exam.write_text(json.dumps(release()))

    monkeypatch.setattr(loader, "in_development", lambda: False)
    with pytest.raises(ReleaseError, match="development only"):
        await load(db_session, exam, write_digests(tmp_path, runs=RUN.replace("ا", "")), unreviewed=True)
    assert await db_session.scalar(select(func.count()).select_from(Exam)) == 0
    monkeypatch.setattr(loader, "in_development", lambda: True)
    assert "not approved" in await load(db_session, exam, write_digests(tmp_path, runs=RUN.replace("ا", "")), unreviewed=True)
    # The names in the file are nobody's word.
    assert await stored(db_session) == ["unreviewed"]
