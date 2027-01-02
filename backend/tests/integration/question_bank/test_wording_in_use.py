"""What the security review of 2 January 2027 found: a question already with students, drawings, labels, and full use."""

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s07_quality import question_files, question_gate
from src.modules.s07_quality.exceptions import QuestionLoadError
from src.modules.s07_quality.load_questions import load, main
from src.modules.s07_quality.protected_wording import RUN_FILES, VERSE_ONLY_FILE, word_digests
from src.modules.s07_quality.question_rules import OptionsOnly, Reason, State, Use
from src.modules.s10_assistant.scripture import digest
from tests.integration.library.conftest import BOOK, Shelf
from tests.integration.question_bank.helpers import PASSED, Sets, fill_library, question, verdict
from tests.integration.question_bank.test_load import CLEARED, reasons_of, usable, write_digests


@pytest.fixture(autouse=True)
async def library(shelf: Shelf, db_session: AsyncSession) -> None:
    await fill_library(shelf, db_session)


def one_word(directory: Path) -> None:
    (directory / VERSE_ONLY_FILE).write_bytes(b"".join(word_digests(f"{BOOK}/p010", "قوارب")))


def run_between_fields(directory: Path) -> None:
    (directory / RUN_FILES[0]).write_bytes(digest(["كلمت", "مصنوعه", "هن"]))


@pytest.mark.parametrize("newer", [one_word, run_between_fields])
@pytest.mark.parametrize("with_verdicts", [True, False])
async def test_what_newer_digests_suspect_leaves_the_students_at_once(
    sets: Sets, db_session: AsyncSession, tmp_path: Path, newer: Any, with_verdicts: bool
):
    digests = write_digests(tmp_path)
    asked = [question(1, text="كم قاربًا في القوارب؟ كلمات", hints=["مصنوعة هنا", "تلميح ثانٍ"]), question(2)]
    await sets.load(db_session, asked, scripture_digests=digests)
    assert await usable(db_session, Use.PRACTICE) == ["GM-001", "GM-002"]

    newer(digests)
    if with_verdicts:
        report = await sets.load(db_session, asked, scripture_digests=digests)
    else:
        report = await load(db_session, generated=sets.generated(asked), scripture_digests=digests)
    assert await usable(db_session, Use.PRACTICE) == ["GM-002"]
    assert report.held_for_wording == ["GM-001"]
    first = (await question_gate.read_history(db_session, "GM-001")).versions[-1]
    assert (first.state, [one.reason for one in first.reasons]) == (State.HELD, [Reason.WORDING_SUSPECTED])
    assert first.content is not None

    # A checker who looked gives it back, and the next load without one leaves it.
    looked = {**verdict("GM-001"), **CLEARED, "wording_cleared_in": ["stem", "hint 1"]}
    await sets.load(db_session, asked, [looked, verdict("GM-002")], name="looked", scripture_digests=digests)
    assert await usable(db_session, Use.PRACTICE) == ["GM-001", "GM-002"]
    await load(db_session, generated=sets.generated(asked), scripture_digests=digests, name="later")
    assert await usable(db_session, Use.PRACTICE) == ["GM-001", "GM-002"]


async def test_a_repair_nobody_checked_does_not_shield_the_version_in_use(sets: Sets, db_session: AsyncSession, tmp_path: Path):
    digests = write_digests(tmp_path)
    await sets.load(db_session, [question(1, text="كم قاربًا في القوارب؟")], scripture_digests=digests)
    one_word(digests)
    await load(db_session, generated=sets.generated([question(1)]), scripture_digests=digests)

    assert await usable(db_session, Use.PRACTICE) == []


DRAWING = '<svg xmlns="http://www.w3.org/2000/svg"><text>{}</text></svg>'


def drawn(sets: Sets, words: str = "1") -> tuple[Path, Path]:
    generated = sets.generated([question(1, figure={"file": "1.svg"})])
    (generated / "1.svg").write_text(DRAWING.format(words))
    return generated, sets.checked([verdict("GM-001")])


async def test_a_drawing_changed_after_the_check_stops_the_load(sets: Sets, db_session: AsyncSession):
    generated, checked = drawn(sets)
    ledger = sets.ledger(generated, checked)
    (generated / "1.svg").write_text(DRAWING.format("2"))
    with pytest.raises(QuestionLoadError, match="changed since the checker handed back: figures"):
        await load(db_session, generated=generated, checked=checked, ledger=ledger)
    with pytest.raises(QuestionLoadError, match="figures"):
        await load(
            db_session, generated=generated, checked=checked, ledger=sets.ledger(generated, checked, figures_sha256=None)
        )


@pytest.mark.parametrize("words", ["كلمات مصنوعة هنا", "كلمات</text><!-- x --><text>مصنوعة هنا", "&#x643;لمات مصنوعة هنا"])
async def test_the_words_of_a_drawing_are_compared_too(sets: Sets, db_session: AsyncSession, tmp_path: Path, words: str):
    digests = write_digests(tmp_path)
    run_between_fields(digests)
    generated, checked = drawn(sets, words)
    await load(
        db_session, generated=generated, checked=checked, ledger=sets.ledger(generated, checked), scripture_digests=digests
    )

    assert (await question_gate.read_history(db_session, "GM-001")).versions[0].content is None


async def _stored(db: AsyncSession) -> str:
    tables = ("s06_content_prep.generated_question_version", "s07_quality.question_check", "s07_quality.question_release")
    rows = [(await db.execute(text(f"SELECT t::text FROM {table} t"))).scalars().all() for table in tables]
    reports = (await db.execute(text("SELECT report::text FROM s07_quality.question_load"))).scalars().all()
    return "".join(one for some in (*rows, reports) for one in some)


RUN = "كلمات مصنوعة هنا"


@pytest.mark.parametrize(
    ("changed", "said", "state"),
    [
        ({"skill": RUN}, {}, State.HELD),
        ({"difficulty": RUN}, {}, State.HELD),
        # A remark on the question is dropped, and the question stays.
        ({"repair": {"was": [RUN]}}, {}, State.CONFIRMED),
        ({"status": f"محجوز: {RUN}"}, {}, State.HELD),
        ({}, {"verdict": f"محجوز: {RUN}"}, State.HELD),
    ],
)
async def test_no_label_remark_or_verdict_keeps_the_words(
    sets: Sets, db_session: AsyncSession, tmp_path: Path, changed: dict[str, Any], said: dict[str, Any], state: State
):
    digests = write_digests(tmp_path)
    run_between_fields(digests)
    await sets.load(db_session, [question(1, **changed)], [{**verdict("GM-001"), **said}], scripture_digests=digests)

    assert (await reasons_of(db_session, "GM-001"))[0] == state
    assert "مصنوعة" not in await _stored(db_session)


async def test_words_stored_before_they_were_known_leave_the_labels_and_the_remarks(
    sets: Sets, db_session: AsyncSession, tmp_path: Path
):
    digests = write_digests(tmp_path)
    asked = [question(1, skill=RUN), question(2, repair=RUN)]
    await sets.load(db_session, asked, scripture_digests=digests)
    run_between_fields(digests)
    await sets.load(db_session, asked, scripture_digests=digests)

    assert "مصنوعة" not in await _stored(db_session)
    assert await usable(db_session, Use.PRACTICE) == ["GM-002"]


@pytest.mark.parametrize("letter", ["\u06a9", "\u06cc", "\ufe8d", "\u200b", "\u200f"])
async def test_a_question_with_letters_that_only_look_right_is_refused(sets: Sets, db_session: AsyncSession, letter: str):
    report = await sets.load(db_session, [question(1, hints=[f"تلميح {letter}", "آخر"]), question(2)])

    assert [(one.question_id, one.code) for one in report.refused] == [("GM-001", "shape")]
    assert "hint 1" in report.refused[0].detail


async def test_what_a_file_says_wrongly_is_not_printed(sets: Sets, db_session: AsyncSession):
    with pytest.raises(QuestionLoadError) as unknown:
        await sets.load(db_session, [question(1)], [verdict("GM-001", RUN)])
    with pytest.raises(QuestionLoadError) as pairs:
        await sets.load(db_session, [question(1)], leaks_earlier_to_later=[["GM-001", f"{RUN}-1"]])
    wrong = [question(1, depends_on=RUN), question(2, book_page=RUN), {**question(3), "id": RUN}, question(4, lesson=RUN)]
    report = await sets.load(db_session, [*wrong, question(5, book=RUN)], [])

    assert "GM-001" in str(unknown.value)
    assert all("مصنوعة" not in one for one in (str(unknown.value), str(pairs.value), report.model_dump_json()))


async def test_full_use_is_taken_back_as_often_as_it_is_given(sets: Sets, db_session: AsyncSession):
    for use, mastery in (("practice_only", []), ("full", ["GM-001"]), ("practice_only", []), ("full", ["GM-001"])):
        report = await sets.load(db_session, [question(1)], said={"use": use}, **PASSED)
        assert (await usable(db_session, Use.MASTERY), report.repeated) == (mastery, False)
        assert (await sets.load(db_session, [question(1)], said={"use": use}, **PASSED)).repeated


async def test_full_use_is_asked_for_in_the_command_too(sets: Sets, db_session: AsyncSession):
    generated, checked = sets.generated([question(1)]), sets.checked([verdict("GM-001")], **PASSED)
    ledger = sets.ledger(generated, checked)
    report = await load(db_session, generated=generated, checked=checked, ledger=ledger)
    assert report.ledger is not None and report.ledger.recorded_by == "orchestrator"
    assert await usable(db_session, Use.MASTERY) == []

    narrow = sets.ledger(generated, checked, use="practice_only")
    with pytest.raises(QuestionLoadError, match="--full"):
        await load(db_session, generated=generated, checked=checked, ledger=narrow, full=True)


async def test_a_gate_run_on_a_part_or_on_a_few_opens_nothing(
    sets: Sets, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    part = {"options_only_gate": {"result": "passed", "guessed": 0, "tried": 1}}
    generated = sets.generated([question(1), question(2)])
    checked = sets.checked([verdict("GM-001")], **part)
    with pytest.raises(QuestionLoadError, match="passed on 1 questions, and the set has 2"):
        await load(db_session, generated=generated, checked=checked, ledger=sets.ledger(generated, checked), full=True)

    monkeypatch.setattr(question_files, "GATE_MIN_TRIED", 30)
    report = await sets.load(db_session, [question(1)], **PASSED)
    assert (report.options_only, set(report.uses)) == (OptionsOnly.NOT_MEASURED, {Use.PRACTICE, Use.SIMILAR})


def test_the_command_prints_the_hashes_for_the_ledger(sets: Sets, capsys: pytest.CaptureFixture[str]):
    generated, checked = drawn(sets)
    assert main(["--generated", str(generated), "--checked", str(checked), "--hashes"]) == 0

    assert set(json.loads(capsys.readouterr().out)) == {
        "generated_sha256",
        "compare_sha256",
        "summary_sha256",
        "figures_sha256",
    }
