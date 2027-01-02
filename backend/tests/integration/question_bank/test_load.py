"""The loader: what it stores, what it holds, what it refuses, and what a second load does."""

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s06_content_prep.ledger import LEDGER as CONTENT_LEDGER
from src.modules.s06_content_prep.models import GeneratedQuestionVersion
from src.modules.s07_quality import question_gate
from src.modules.s07_quality.exceptions import QuestionLoadError
from src.modules.s07_quality.ledger import LEDGER
from src.modules.s07_quality.load_questions import load, main
from src.modules.s07_quality.models import QuestionCheck, QuestionLoad, QuestionRelease
from src.modules.s07_quality.protected_wording import (
    PAGE_FILE,
    RUN_FILES,
    page_digests,
)
from src.modules.s07_quality.question_rules import Grant, OptionsOnly, Reason, State, Stock, Use
from src.modules.s07_quality.schemas import LoadReport
from src.modules.s10_assistant.scripture import digest
from tests.integration.entitlements.helpers import events
from tests.integration.library.conftest import BOOK, Shelf, no_digests
from tests.integration.question_bank.helpers import (
    CONFIRMED,
    FAILED,
    FIRST_PAGE,
    NEXT_FIRST_PAGE,
    PASSED,
    Sets,
    fill_library,
    question,
    verdict,
)


@pytest.fixture(autouse=True)
async def library(shelf: Shelf, db_session: AsyncSession) -> None:
    await fill_library(shelf, db_session)


async def usable(db: AsyncSession, use: Use, first_page: int = FIRST_PAGE) -> list[str]:
    return [one.question_id for one in await question_gate.usable_in_lesson(db, use, BOOK, first_page)]


async def reasons_of(db: AsyncSession, question_id: str) -> tuple[State, set[Reason]]:
    newest = (await question_gate.read_history(db, question_id)).versions[0]
    return newest.state, {one.reason for one in newest.reasons}


def codes(report: LoadReport) -> dict[str, str]:
    return {one.question_id: one.code for one in report.refused}


# --- what is stored -----------------------------------------------------------------------------------------------


async def test_a_confirmed_question_is_stored_with_its_place(sets: Sets, db_session: AsyncSession):
    report = await sets.load(db_session, [question(1)])

    assert (report.added, report.states, report.refused) == (1, {State.CONFIRMED: 1}, [])
    kept = (await question_gate.read_history(db_session, "GM-001")).versions[0]
    assert (kept.version, kept.run, kept.pages, kept.first_page) == (1, "set", [10, 11], FIRST_PAGE)
    assert (kept.pattern_ids, kept.skill) == (["MATH-U1-2.1"], "مهارة 1")
    assert kept.content is not None
    assert (kept.content.answer, len(kept.content.hints), len(kept.content.solution)) == ("c", 2, 2)
    assert [one.why_wrong for one in kept.content.options] == ["نسيان الواحد", "جمع اثنين", None, "جمع عشرة"]
    assert await events(db_session, CONTENT_LEDGER) == [("CandidateReady", "GM-001", 1)]
    assert await events(db_session, LEDGER) == [("ReleaseApproved", "GM-001", 1)]


async def test_nothing_of_the_bank_or_the_proofs_is_stored(sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])

    for table in ("s06_content_prep.generated_question_version", "s07_quality.question_check", "s07_quality.question_load"):
        rows = (await db_session.execute(text(f"SELECT t::text FROM {table} t"))).scalars().all()
        assert rows and "SECRET" not in "".join(rows)


async def test_a_question_of_a_mixed_paper_stands_in_the_last_lesson_it_needs(sets: Sets, db_session: AsyncSession):
    mixed = question(7, unit=None, lesson=None, model=1, book_page="8,11")
    await sets.load(db_session, [question(9, lesson=3, book_page="11"), mixed])

    assert await usable(db_session, Use.PRACTICE, NEXT_FIRST_PAGE) == ["GM-009", "GM-007"]


async def test_a_lesson_named_in_words_is_found_by_its_pages(sets: Sets, db_session: AsyncSession):
    named = [question(1, unit=None, lesson="الأول", book_page="8"), question(2, unit=None, lesson="الأول", book_page="9,1")]
    report = await sets.load(db_session, named)

    assert await usable(db_session, Use.PRACTICE) == ["GM-001"]
    assert codes(report) == {"GM-002": "page_not_in_library"}


# --- the gate -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changed", "said", "state", "reason"),
    [
        ({}, verdict("GM-001", "محجوز: سبب"), State.HELD, Reason.CHECKER_HELD),
        ({}, verdict("GM-001", "يبقى محجوزًا"), State.HELD, Reason.CHECKER_HELD),
        ({}, verdict("GM-001", "مرفوض: سبب"), State.REJECTED, Reason.CHECKER_REJECTED),
        ({}, verdict("GM-001", my_answer="a", agree=False), State.HELD, Reason.ANSWERS_DIFFER),
        ({}, verdict("GM-001", my_answer="a"), State.HELD, Reason.ANSWERS_DIFFER),
        ({}, verdict("GM-001", my_answer="a", generator_answer="a"), State.HELD, Reason.ANSWERS_DIFFER),
        ({}, verdict("GM-001", student_without_specialist="لا"), State.HELD, Reason.SPECIALIST),
        ({"status": "محجوز: سبب"}, verdict("GM-001"), State.HELD, Reason.GENERATOR_HELD),
        ({"status": "فاشل: سبب"}, verdict("GM-001"), State.REJECTED, Reason.GENERATOR_FAILED),
        ({"book_page": "8,11"}, verdict("GM-001"), State.HELD, Reason.LATER_LESSON),
        ({"contains_verse_or_hadith": True}, verdict("GM-001"), State.HELD, Reason.VERSE_OR_HADITH),
        ({"needs_verse_image": True}, verdict("GM-001"), State.HELD, Reason.VERSE_OR_HADITH),
        ({}, verdict("GM-002"), State.GENERATED, Reason.NOT_CHECKED),
    ],
)
async def test_whatever_stands_against_a_question_keeps_it_from_students(
    sets: Sets, db_session: AsyncSession, changed: dict[str, Any], said: dict[str, Any], state: State, reason: Reason
):
    await sets.load(db_session, [question(1, **changed)], [said], **PASSED)

    assert await reasons_of(db_session, "GM-001") == (state, {reason})
    for use in Use:
        assert await usable(db_session, use) == []
        assert await question_gate.read_usable(db_session, use, "GM-001", 1) is None


async def test_maths_that_can_be_guessed_is_for_practice_alone(sets: Sets, db_session: AsyncSession):
    """The rule from the check of the first maths sets: 169 of 330 answers were found from the options."""
    report = await sets.load(db_session, [question(1)], checked=330, guess={"program_seeing_options_only": 169})

    assert (report.options_only, report.options_guessed, report.options_tried) == (OptionsOnly.FAILED, 169, 330)
    assert report.uses == {Use.PRACTICE: 1, Use.SIMILAR: 1}
    for use in (Use.EXAM, Use.MASTERY, Use.UNLOCK):
        assert await usable(db_session, use) == []
        assert await question_gate.read_usable(db_session, use, "GM-001", 1) is None

    # A later version of the set that passes the gate counts, and still is no stock for exams (D131).
    later = [verdict("GM-001", notes="second check")]
    passed = await sets.load(db_session, [question(1, text="كم $1+1$؟")], later, name="next", **PASSED)
    assert passed.uses == {Use.PRACTICE: 1, Use.SIMILAR: 1, Use.MASTERY: 1, Use.UNLOCK: 1}


async def test_an_exam_takes_from_its_own_stock_and_only_past_the_gate(sets: Sets, db_session: AsyncSession):
    guessed = await sets.load(db_session, [question(1)], stock=Stock.EXAM, name="guessed", **FAILED)
    passed = await sets.load(db_session, [question(2)], stock=Stock.EXAM, name="passed", **PASSED)

    assert (guessed.uses, passed.uses) == ({}, {Use.EXAM: 1, Use.MASTERY: 1, Use.UNLOCK: 1})
    assert (await usable(db_session, Use.EXAM), await usable(db_session, Use.PRACTICE)) == (["GM-002"], [])


async def test_a_set_nobody_measured_does_not_count(sets: Sets, db_session: AsyncSession):
    report = await sets.load(db_session, [question(1)])

    assert (report.options_only, set(report.uses)) == (OptionsOnly.NOT_MEASURED, {Use.PRACTICE, Use.SIMILAR})


async def test_a_passing_mark_the_numbers_deny_stops_the_load(sets: Sets, db_session: AsyncSession):
    with pytest.raises(QuestionLoadError, match="51 of 100"):
        await sets.load(db_session, [question(1)], options_only_gate={"result": "passed", "guessed": 51, "tried": 100})


@pytest.mark.parametrize(
    "change",
    [
        "state = 'held'",
        "needs_specialist = true",
        "allow_exam = true",
        "allow_mastery = true",
        "allow_unlock = true",
        "stock = 'exam'",
        "state = 'withdrawn'",
    ],
)
async def test_the_database_itself_refuses_a_row_that_breaks_the_gate(sets: Sets, db_session: AsyncSession, change: str):
    await sets.load(db_session, [question(1)], **FAILED)

    with pytest.raises(IntegrityError):
        await db_session.execute(text(f"UPDATE s07_quality.question_release SET {change}"))
    await db_session.rollback()


# --- verses and hadiths -------------------------------------------------------------------------------------------

PASSAGE = "كلمات مصنوعة للفحص وحده دون أصل"
"""Made up, and marked in a made-up page record as a verse would be."""


@pytest.fixture
def page_records(tmp_path: Path) -> Path:
    directory = tmp_path / "page-records"
    directory.mkdir()
    marked = {"elements": [{"text": PASSAGE, "unresolved": "[QURAN] ..."}, {"text": "نجمع العددين معًا", "unresolved": None}]}
    (directory / f"{BOOK}-p010.json").write_text(json.dumps(marked, ensure_ascii=False))
    return directory


@pytest.mark.parametrize(
    "changed",
    [
        {"text": "ما معنى «كلماتٌ مصنوعةٌ للفحص»؟"},
        {"solution": ["وكلمات مصنوعة للفحص وحده"]},
        {"hints": ["انظر إلى: مصنوعة للفحص وحده", "تلميح ثانٍ"]},
    ],
)
async def test_the_words_of_a_verse_are_not_stored(
    sets: Sets, db_session: AsyncSession, page_records: Path, changed: dict[str, Any]
):
    report = await sets.load(db_session, [question(1, **changed), question(2)], page_records=page_records)

    assert report.protected_passages == 1
    assert await reasons_of(db_session, "GM-001") == (State.HELD, {Reason.WORDING_REMOVED})
    kept = (await question_gate.read_history(db_session, "GM-001")).versions[0]
    assert kept.content is None
    assert kept.protected_place is not None and kept.protected_place.page == 10
    rows = (await db_session.execute(text("SELECT t::text FROM s06_content_prep.generated_question_version t"))).scalars()
    assert "مصنوعة" not in "".join(rows)
    assert await usable(db_session, Use.PRACTICE) == ["GM-002"]


async def test_nothing_is_loaded_when_the_digests_are_missing(sets: Sets, db_session: AsyncSession, tmp_path: Path):
    with pytest.raises(QuestionLoadError, match="protected wording"):
        await sets.load(db_session, [question(1)], scripture_digests=tmp_path)


def write_digests(directory: Path, on_page: str = "") -> Path:
    no_digests(directory)
    on_it = [one for count in (1, 2) for one in page_digests(f"{BOOK}/p010", on_page, count)]
    (directory / PAGE_FILE).write_bytes(b"".join(on_it))
    return directory


CLEARED = {"text_contains_verse_or_hadith_wording": False}


@pytest.mark.parametrize(
    ("text", "hint", "said", "state"),
    [
        ("ما معنى كلمات مصنوعة هنا؟", "تلميح", {}, State.HELD),
        ("ما معنى كلمات مصنوعة هنا؟", "تلميح", CLEARED, State.CONFIRMED),
        # The same passage in a row, or cut between two fields: the checker's file does not release it.
        ("ما معنى كلمات مصنوعة لا أصل هنا؟", "تلميح", CLEARED, State.HELD),
        ("ما معنى كلمات مصنوعة هنا؟", "لا أصل", CLEARED, State.HELD),
    ],
)
async def test_a_checker_clears_two_words_of_the_lesson_and_no_passage(
    sets: Sets, db_session: AsyncSession, tmp_path: Path, text: str, hint: str, said: dict[str, Any], state: State
):
    digests = write_digests(tmp_path, "كلمات مصنوعة لا أصل لها")
    quoting = question(1, text=text, hints=[hint, "تلميح ثانٍ"], book_page="9")
    await sets.load(db_session, [quoting], [{**verdict("GM-001"), **said}], scripture_digests=digests)

    assert (await reasons_of(db_session, "GM-001"))[0] == state


async def test_words_the_checker_found_are_not_stored_either(sets: Sets, db_session: AsyncSession):
    said = verdict("GM-001", "محجوز: خياران فيهما كلمتان متتاليتان من السورة")
    await sets.load(db_session, [question(1)], [said])

    assert (await question_gate.read_history(db_session, "GM-001")).versions[0].content is None


async def test_words_found_after_the_question_was_stored_are_taken_out(sets: Sets, db_session: AsyncSession):
    await load(db_session, generated=sets.generated([question(1)]))
    await sets.load(db_session, [question(1)], [verdict("GM-001", "محجوز: فيه كلمتان متتاليتان من السورة")])

    versions = (await question_gate.read_history(db_session, "GM-001")).versions
    assert [(one.version, one.content, one.protected_place is not None) for one in versions] == [
        (2, None, True),
        (1, None, True),
    ]


async def test_a_suspicion_takes_nothing_from_the_version_in_use(sets: Sets, db_session: AsyncSession, tmp_path: Path):
    digests = write_digests(tmp_path, "كلمات مصنوعة لا أصل لها")
    await sets.load(db_session, [question(1)], scripture_digests=digests)
    suspected = question(1, text="ما معنى كلمات مصنوعة هنا؟", repair="نص جديد")
    await sets.load(db_session, [suspected], [], scripture_digests=digests)

    versions = (await question_gate.read_history(db_session, "GM-001")).versions
    assert sorted(one.content is None for one in versions) == [False, True]
    assert await usable(db_session, Use.PRACTICE) == ["GM-001"]

    # The checker looked and says it is no quotation: the words come with the same file, and the question can be used.
    await sets.load(db_session, [suspected], [{**verdict("GM-001"), **CLEARED}], scripture_digests=digests)
    versions = (await question_gate.read_history(db_session, "GM-001")).versions
    assert await usable(db_session, Use.PRACTICE) == ["GM-001"]
    assert all(one.content is not None for one in versions if one.is_current)


async def test_wording_found_later_takes_the_question_from_the_students(
    sets: Sets, db_session: AsyncSession, page_records: Path
):
    """The checker's file is the same, and was read for the version in use before its words were known."""
    quoting = [question(1, solution=["وكلمات مصنوعة للفحص وحده"]), question(2)]
    await sets.load(db_session, quoting)
    assert await usable(db_session, Use.PRACTICE) == ["GM-001", "GM-002"]
    await sets.load(db_session, quoting, page_records=page_records)

    assert await usable(db_session, Use.PRACTICE) == ["GM-002"]
    state, reasons = await reasons_of(db_session, "GM-001")
    assert (state, Reason.WORDING_REMOVED in reasons) == (State.HELD, True)
    assert all(one.content is None for one in (await question_gate.read_history(db_session, "GM-001")).versions)


async def test_the_pointer_to_the_picture_is_kept(sets: Sets, db_session: AsyncSession):
    region = {"page": 11, "element": f"{BOOK}/p011/p1", "boxes": [[0.1, 0.2, 0.3, 0.4]], "box_source": "measured"}
    await sets.load(db_session, [question(1, contains_verse_or_hadith=True, protected_region=region)])

    place = (await question_gate.read_history(db_session, "GM-001")).versions[0].protected_place
    assert place is not None
    assert (place.page, place.element, place.boxes) == (11, f"{BOOK}/p011/p1", [(0.1, 0.2, 0.3, 0.4)])


async def test_a_religious_subject_needs_the_checkers_word_on_a_specialist(
    sets: Sets, shelf: Shelf, db_session: AsyncSession, tmp_path: Path
):
    await fill_library(shelf, db_session, title="التربية الإسلامية")
    cleared = verdict("GM-002", student_without_specialist="الآن")
    await sets.load(
        db_session, [question(1), question(2)], [verdict("GM-001"), cleared], scripture_digests=write_digests(tmp_path)
    )

    assert await reasons_of(db_session, "GM-001") == (State.HELD, {Reason.SPECIALIST})
    assert await usable(db_session, Use.PRACTICE) == ["GM-002"]


@pytest.mark.parametrize("title", ["التربية الإسلامية", "اللغة العربية"])
async def test_a_subject_whose_books_quote_scripture_needs_the_digests(
    sets: Sets, shelf: Shelf, db_session: AsyncSession, title: str
):
    await fill_library(shelf, db_session, title=title)

    with pytest.raises(QuestionLoadError, match="--scripture-digests is needed"):
        await sets.load(db_session, [question(1)])


# --- what is refused ----------------------------------------------------------------------------------------------


def _without(key: str) -> dict[str, Any]:
    return {name: value for name, value in question(1).items() if name != key}


def _options(*correct: str) -> list[dict[str, Any]]:
    return [
        {"id": one["id"], "text": one["text"], "correct": one["id"] in correct}
        | ({} if one["id"] in correct else {"misconception": "سبب"})
        for one in question(1)["options"]
    ]


@pytest.mark.parametrize(
    ("entry", "code"),
    [
        (_without("text"), "shape"),
        (question(1, text="  "), "shape"),
        (question(1, text="كم $1+1؟"), "shape"),
        (question(1, id="Q1"), "shape"),
        (question(1, options=_options("c", "a")), "shape"),
        (question(1, options=_options("a")), "shape"),
        (question(1, options=_options()), "shape"),
        (question(1, options=_options("c")[:3]), "shape"),
        (question(1, options=[{**one, "misconception": None} for one in question(1)["options"]]), "shape"),
        (question(1, options=[{**one, "text": "$1$"} for one in question(1)["options"]]), "shape"),
        (question(1, hints=["واحد"]), "shape"),
        (question(1, hints=["واحد", ""]), "shape"),
        (question(1, hints=["واحد", "واحد"]), "shape"),
        (question(1, solution=[]), "shape"),
        (question(1, status="راجعه معلّم"), "shape"),
        (question(1, parallels="نص السؤال في البنك"), "shape"),
        (question(1, figure={"file": "figures/none.svg"}), "shape"),
        (question(1, figure={"file": "../../../outside.svg"}), "shape"),
        (question(1, book_page="ثمانية"), "shape"),
        (question(1, book="OTHER_SE1"), "book_not_in_library"),
        (question(1, book_page="8,30"), "page_not_in_library"),
        (question(1, lesson=9), "lesson_not_in_library"),
        (question(1, depends_on="GM-002"), "order"),
    ],
)
async def test_a_broken_record_is_refused_alone(sets: Sets, db_session: AsyncSession, entry: dict[str, Any], code: str):
    report = await sets.load(db_session, [entry, question(2)])

    # What is no id is not repeated.
    assert codes(report) == {entry["id"] if entry["id"] == "GM-001" else "entry 1": code}
    assert "كم" not in "".join(one.detail for one in report.refused)
    assert await usable(db_session, Use.PRACTICE) == ["GM-002"]


async def test_an_id_or_a_place_taken_twice_is_refused(sets: Sets, db_session: AsyncSession):
    twice = await sets.load(db_session, [question(1), question(1, sequence=5), question(2)], [], name="twice")
    same_place = await sets.load(db_session, [question(3), question(4, sequence=3)], [], name="place")

    assert [(one.question_id, one.code) for one in twice.refused] == [("GM-001", "shape"), ("GM-001", "shape")]
    assert codes(same_place) == {"GM-004": "order"}


async def test_a_question_may_depend_on_one_before_it(sets: Sets, db_session: AsyncSession):
    assert (await sets.load(db_session, [question(1), question(2, depends_on="GM-001")])).refused == []


async def test_files_that_are_no_set_load_nothing(sets: Sets, db_session: AsyncSession):
    for questions, verdicts in (
        ([], []),
        ([question(1)], [verdict("GM-001", "رأي آخر")]),
        ([question(1)], [verdict("GM-001"), verdict("GM-001")]),
    ):
        with pytest.raises(QuestionLoadError):
            await sets.load(db_session, questions, verdicts)
    assert await db_session.scalar(select(func.count()).select_from(GeneratedQuestionVersion)) == 0


async def test_a_drawing_is_stored_and_one_that_runs_is_refused(sets: Sets, db_session: AsyncSession):
    good, bad = (question(number, figure={"file": f"{number}.svg", "png": "x", "spec": "y"}) for number in (1, 2))
    directory = sets.generated([good, bad])
    (directory / "1.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>')
    (directory / "2.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>')
    report = await sets.load(db_session, [good, bad])

    assert codes(report) == {"GM-002": "shape"}
    content = (await question_gate.read_history(db_session, "GM-001")).versions[0].content
    assert content is not None and content.figure is not None


# --- order inside a lesson (D66) ----------------------------------------------------------------------------------


async def test_a_question_an_earlier_one_gives_away_is_held_whatever_the_verdict(sets: Sets, db_session: AsyncSession):
    three = [question(1), question(2), question(3)]
    await sets.load(db_session, three, leaks_earlier_to_later=[["001", "003", "النص"]], leaks_later_to_earlier=[])

    assert await reasons_of(db_session, "GM-003") == (State.HELD, {Reason.REVEALED_EARLIER})
    assert await usable(db_session, Use.PRACTICE) == ["GM-001", "GM-002"]


async def test_a_later_one_that_gives_an_earlier_away_is_kept_and_remembered(sets: Sets, db_session: AsyncSession):
    await sets.load(
        db_session,
        [question(1), question(2), question(3)],
        leaks_later_to_earlier=[["001", "002"]],
        same_fact_pairs=[["001", "003"]],
    )

    assert await usable(db_session, Use.PRACTICE) == ["GM-001", "GM-002", "GM-003"]
    assert await question_gate.reveals_among(db_session, ["GM-001", "GM-002", "GM-003"]) == {
        ("GM-002", "GM-001"),
        ("GM-001", "GM-003"),
        ("GM-003", "GM-001"),
    }


# --- loading again ------------------------------------------------------------------------------------------------


async def _snapshot(db: AsyncSession) -> list[int]:
    tables = (GeneratedQuestionVersion, QuestionCheck, QuestionRelease)
    counts = [await db.scalar(select(func.count()).select_from(table)) or 0 for table in tables]
    return [*counts, len(await events(db, LEDGER)), len(await events(db, CONTENT_LEDGER))]


async def test_the_same_files_twice_change_nothing(sets: Sets, db_session: AsyncSession):
    two = [question(1), question(2, book="OTHER_SE1")]
    first = await sets.load(db_session, two)
    before = await _snapshot(db_session)
    again = await sets.load(db_session, two)

    assert (again.repeated, again.operation_id, again.unchanged) == (True, first.operation_id, 1)
    assert await _snapshot(db_session) == before == [1, 1, 1, 1, 1]


async def test_a_refused_question_comes_in_once_its_book_is_there(sets: Sets, shelf: Shelf, db_session: AsyncSession):
    beyond = [question(1, unit=1, lesson=3, book_page="13")]
    assert codes(await sets.load(db_session, beyond)) == {"GM-001": "page_not_in_library"}
    content = json.loads((shelf.records / f"{BOOK}-p014.json").read_text().replace("p014", "p015"))
    content["page"] |= {"pdf_page_index": 15, "printed_page_number": "13"}
    shelf.put(15, content)
    await shelf.load(db_session)

    assert (await sets.load(db_session, beyond)).added == 1


async def test_a_repaired_question_is_another_version_and_the_first_stays(sets: Sets, db_session: AsyncSession):
    old = [question(1), question(2)]
    await sets.load(db_session, old, [verdict("GM-001", "محجوز: تلميح"), verdict("GM-002")])
    repaired = [question(1, hints=["جديد", "وجديد"], repair={"what": "hints"}), question(2)]
    report = await sets.load(db_session, repaired, [verdict("GM-001")], name="repair")

    assert (report.new_versions, report.unchanged, report.states) == (1, 1, {State.CONFIRMED: 2})
    versions = (await question_gate.read_history(db_session, "GM-001")).versions
    assert [(one.version, one.is_current, one.state, one.run) for one in versions] == [
        (2, True, State.CONFIRMED, "repair"),
        (1, False, State.HELD, "set"),
    ]
    assert versions[1].content is not None and versions[1].content.hints[0] == "تلميح أول 1"
    assert await usable(db_session, Use.PRACTICE) == ["GM-001", "GM-002"]

    # The first files again: what they say is version 1, and nothing goes back to it.
    await sets.load(db_session, old, [verdict("GM-001", "محجوز: تلميح"), verdict("GM-002")])
    assert [(one.version, one.is_current) for one in (await question_gate.read_history(db_session, "GM-001")).versions] == [
        (2, True),
        (1, False),
    ]


async def test_an_old_verdict_says_nothing_about_a_repair(sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1), question(2)])
    # The same compare.json beside changed questions.
    report = await sets.load(db_session, [question(1, text="كم $1+1$؟"), question(2)], name="repair")

    assert report.waiting_versions == ["GM-001"]
    kept = (await question_gate.read_history(db_session, "GM-001")).versions
    assert [(one.version, one.is_current, one.state) for one in kept] == [
        (2, False, State.GENERATED),
        (1, True, State.CONFIRMED),
    ]
    assert [one.version for one in await question_gate.usable_in_lesson(db_session, Use.PRACTICE, BOOK, FIRST_PAGE)] == [1, 1]


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ({"compare_sha256": "0"}, "no line"),
        ({"generated_sha256": "0"}, "changed since the checker handed back: generated"),
        ({"summary_sha256": "0"}, "changed since the checker handed back: summary"),
        ({"checker_agent": "writer"}, "three different ones"),
        ({"checker_agent": " Writer\u200f "}, "three different ones"),
        ({"checker_agent": ""}, "three different ones"),
        ({"checker_agent": ["a"]}, "three different ones"),
        ({"recorded_by": None}, "three different ones"),
        ({"recorded_by": "Checker"}, "three different ones"),
        ({"recorded_by": "someone"}, "only the orchestrator"),
        ({"use": "everything"}, "use is neither"),
        ({"use": "exam"}, "for the file of an exam"),
    ],
)
async def test_verdicts_the_ledger_does_not_vouch_for_stop_the_load(
    sets: Sets, db_session: AsyncSession, line: dict[str, str], why: str
):
    generated, checked = sets.generated([question(1)]), sets.checked([verdict("GM-001")])
    with pytest.raises(QuestionLoadError, match=why):
        await load(db_session, generated=generated, checked=checked, ledger=sets.ledger(generated, checked, **line))

    assert await db_session.scalar(select(func.count()).select_from(QuestionLoad)) == 0


@pytest.mark.parametrize("line", [{"use": "practice_only"}, {"use": None}])
async def test_a_set_given_for_practice_opens_neither_mastery_nor_exams(
    sets: Sets, db_session: AsyncSession, line: dict[str, str | None]
):
    generated, checked = sets.generated([question(1)]), sets.checked([verdict("GM-001")], **PASSED)
    ledger = sets.ledger(generated, checked, **line)
    with pytest.raises(QuestionLoadError, match="practice only"):
        await load(db_session, generated=generated, checked=checked, ledger=ledger, stock=Stock.EXAM)
    report = await load(db_session, generated=generated, checked=checked, ledger=ledger)

    assert (report.options_only, report.grant) == (OptionsOnly.PASSED, Grant.PRACTICE_ONLY)
    assert report.uses == {Use.PRACTICE: 1, Use.SIMILAR: 1}


async def test_full_use_that_is_taken_back_closes_mastery(sets: Sets, db_session: AsyncSession):
    generated, checked = sets.generated([question(1)]), sets.checked([verdict("GM-001")], **PASSED)
    await load(db_session, generated=generated, checked=checked, ledger=sets.ledger(generated, checked), full=True)
    assert await usable(db_session, Use.MASTERY) == ["GM-001"]
    narrowed = sets.ledger(generated, checked, use="practice_only")
    await load(db_session, generated=generated, checked=checked, ledger=narrowed)

    assert (await usable(db_session, Use.MASTERY), await usable(db_session, Use.PRACTICE)) == ([], ["GM-001"])


async def test_a_run_that_two_fields_make_by_chance_waits_for_the_checker(sets: Sets, db_session: AsyncSession, tmp_path: Path):
    digests = write_digests(tmp_path)
    (digests / RUN_FILES[0]).write_bytes(digest(["كلمت", "مصنوعه", "هن"]))
    meeting = question(1, text="ما معنى كلمات", hints=["مصنوعة هنا", "تلميح ثانٍ"])
    await sets.load(db_session, [meeting], scripture_digests=digests)
    assert (await reasons_of(db_session, "GM-001"))[0] == State.HELD
    # «None» alone is not enough: the checker names the two fields it read together.
    await sets.load(db_session, [meeting], [{**verdict("GM-001"), **CLEARED}], scripture_digests=digests, name="plain")
    assert (await reasons_of(db_session, "GM-001"))[0] == State.HELD
    named = {**verdict("GM-001"), **CLEARED, "wording_cleared_in": ["stem", "hint 1"]}
    await sets.load(db_session, [meeting], [named], scripture_digests=digests, name="cleared")
    assert (await reasons_of(db_session, "GM-001"))[0] == State.CONFIRMED


async def test_a_pair_may_name_a_question_of_the_set_nobody_judged_again(sets: Sets, db_session: AsyncSession):
    pair = {"leaks_earlier_to_later": [["GM-001", "GM-002"]]}
    await sets.load(db_session, [question(1), question(2)], [verdict("GM-002")], **pair)

    assert await reasons_of(db_session, "GM-002") == (State.HELD, {Reason.REVEALED_EARLIER})


async def test_verdicts_need_a_ledger_that_can_be_read(sets: Sets, db_session: AsyncSession, tmp_path: Path):
    generated, checked = sets.generated([question(1)]), sets.checked([verdict("GM-001")])
    with pytest.raises(QuestionLoadError, match="--ledger"):
        await load(db_session, generated=generated, checked=checked)
    for content in ("not json", "[]"):
        (tmp_path / "broken.jsonl").write_text(content)
        with pytest.raises(QuestionLoadError, match="broken"):
            await load(db_session, generated=generated, checked=checked, ledger=tmp_path / "broken.jsonl")


async def test_questions_repaired_after_the_check_are_not_loaded_with_its_verdicts(sets: Sets, db_session: AsyncSession):
    generated, checked = sets.generated([question(1)]), sets.checked([verdict("GM-001")])
    ledger = sets.ledger(generated, checked)
    sets.generated([question(1, repair="hints")])
    with pytest.raises(QuestionLoadError, match="generated"):
        await load(db_session, generated=generated, checked=checked, ledger=ledger)


async def test_a_later_verdict_on_the_same_words_takes_a_question_back(sets: Sets, db_session: AsyncSession):
    await sets.load(db_session, [question(1)])
    await sets.load(db_session, [question(1)], [verdict("GM-001", "محجوز: خطأ")], name="again")

    assert await usable(db_session, Use.PRACTICE) == []
    assert await events(db_session, LEDGER) == [("ReleaseApproved", "GM-001", 1), ("ReleaseWithdrawn", "GM-001", 1)]
    assert await db_session.scalar(select(func.count()).select_from(QuestionCheck)) == 2


async def test_a_set_without_a_checker_waits(sets: Sets, db_session: AsyncSession):
    report = await load(db_session, generated=sets.generated([question(1)]))

    assert (report.states, report.uses) == ({State.GENERATED: 1}, {})
    # And takes no verdict away from a question that has one.
    await sets.load(db_session, [question(1)], [verdict("GM-001", CONFIRMED)])
    await load(db_session, generated=sets.generated([question(1)]), name="unchecked")
    assert await usable(db_session, Use.PRACTICE) == ["GM-001"]


def test_the_command_says_what_is_wrong(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    assert main(["--generated", str(tmp_path)]) == 1
    assert "Nothing was loaded" in capsys.readouterr().err
