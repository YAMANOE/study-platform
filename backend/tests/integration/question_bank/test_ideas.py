"""The ideas of a lesson, grouped by one agent and placed again by another that did not see the grouping."""

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s06_content_prep import ideas
from src.modules.s06_content_prep.ideas import IdeaFileError
from src.modules.s06_content_prep.models import Idea, QuestionIdea
from src.modules.s07_quality.question_gate import usable_among
from src.modules.s07_quality.question_rules import Use
from tests.integration.library.conftest import BOOK, Shelf
from tests.integration.question_bank.helpers import FIRST_PAGE, Sets, fill_library, question

ONE, TWO = f"{BOOK}/p010/i1", f"{BOOK}/p010/i2"
IDEAS = [
    {"id": ONE, "name": "فكرة أولى", "covers": "الجمع بعدد صغير", "pages": [10]},
    {"id": TWO, "name": "فكرة ثانية", "covers": "الجمع بعدد كبير", "pages": [11, 12]},
]
COUNT = 10


def places(**changed: Any) -> list[dict[str, Any]]:
    """The first five questions are of the first idea, and the rest of the second."""
    found = [{"id": f"GM-{number:03d}", "idea": ONE if number <= COUNT // 2 else TWO} for number in range(1, COUNT + 1)]
    for one in found:
        one |= changed.get(one["id"].replace("-", ""), {})
    return found


class Files:
    def __init__(self, root: Path) -> None:
        self.root = root

    def write(self, name: str, questions: list[dict[str, Any]], given: list[dict[str, Any]] | None = None, **more: Any) -> Path:
        content = {"book_id": BOOK, "lesson_first_page": FIRST_PAGE, "questions": questions, **more}
        path = self.root / f"{name}.json"
        path.write_text(json.dumps(content if given is None else content | {"ideas": given}, ensure_ascii=False))
        return path


@pytest.fixture
async def files(shelf: Shelf, sets: Sets, db_session: AsyncSession, tmp_path: Path) -> Files:
    await fill_library(shelf, db_session)
    await sets.load(db_session, [question(number) for number in range(1, COUNT + 1)])
    return Files(tmp_path)


async def standing(db: AsyncSession) -> dict[str, list[str]]:
    rows = await db.execute(select(QuestionIdea.question_id, QuestionIdea.idea_id).order_by(QuestionIdea.main.desc()))
    found: dict[str, list[str]] = {}
    for question_id, idea_id in rows:
        found.setdefault(question_id, []).append(idea_id)
    return found


async def states(db: AsyncSession) -> dict[str, str]:
    return dict((await db.execute(select(Idea.id, Idea.state))).tuples().all())


async def test_only_what_both_agents_say_is_kept(files: Files, db_session: AsyncSession):
    grouped = files.write("ideas", places(GM001={"also": [TWO]}, GM002={"also": [TWO]}), IDEAS)
    placed = files.write("placed", places(GM001={"also": [TWO]}, GM010={"idea": ONE}))

    found = await ideas.load(db_session, grouped, placed)
    again = await ideas.load(db_session, grouped, placed)

    assert found == again
    assert (found.agreement, found.differ) == (0.9, [("GM-010", TWO, ONE)])
    kept = await standing(db_session)
    assert "GM-010" not in kept
    assert (kept["GM-001"], kept["GM-002"], kept["GM-009"]) == ([ONE, TWO], [ONE], [TWO])
    questions = await ideas.questions_of(db_session, [ONE, TWO])
    assert {idea: len(found) for idea, found in questions.items()} == {ONE: 5, TWO: 4}


async def test_only_what_may_prove_mastery_is_counted(files: Files, sets: Sets, db_session: AsyncSession):
    """The set came without the options-only gate, so it is for practice alone."""
    names = [one["id"] for one in places()]
    assert await usable_among(db_session, Use.MASTERY, names) == set()
    assert await usable_among(db_session, Use.PRACTICE, names) == set(names)


async def test_under_nine_in_ten_nothing_is_kept_and_no_idea_twice_is_no_agreement(files: Files, db_session: AsyncSession):
    nobody = {"GM009": {"idea": None}, "GM010": {"idea": None}}

    with pytest.raises(IdeaFileError, match="8 of 10"):
        await ideas.load(db_session, files.write("ideas", places(**nobody), IDEAS), files.write("placed", places(**nobody)))

    assert await states(db_session) == {}


async def test_the_second_agent_is_given_nothing_of_the_grouping(files: Files, db_session: AsyncSession):
    grouped = ideas.read_grouped(files.write("ideas", places(), IDEAS))

    given = await ideas.questions_to_place(db_session, grouped)

    assert set(given) == {"book_id", "lesson_first_page", "ideas", "questions"}
    assert {frozenset(one) for one in given["questions"]} == {frozenset({"id", "stem", "passage", "figure", "options"})}
    assert {frozenset(option) for one in given["questions"] for option in one["options"]} == {frozenset({"id", "text"})}
    said = ideas.written({"questions": given["questions"]})
    assert not [word for word in ("مهارة", "تلميح", "نسيان", "/i1", "/i2") if word in said]
    assert sorted(one["id"] for one in given["questions"]) == [one["id"] for one in places()]
    assert [one["id"] for one in given["questions"]] != [one["id"] for one in places()]
    first = await ideas.questions_to_group(db_session, BOOK, FIRST_PAGE)
    assert first["questions"][0]["skill"] == "مهارة 1"


async def test_an_idea_is_joined_and_never_taken_away(files: Files, db_session: AsyncSession):
    placed = files.write("placed", places())
    await ideas.load(db_session, files.write("ideas", places(), IDEAS), placed)
    assert await ideas.registered_among(db_session, [ONE, TWO]) == set()
    assert await ideas.confirm(db_session, BOOK, FIRST_PAGE) == 2
    assert await ideas.registered_among(db_session, [ONE, TWO, "فكرة أولى"]) == {ONE, TWO}
    all_one = [one | {"idea": ONE} for one in places()]

    with pytest.raises(IdeaFileError, match="not taken away"):
        await ideas.load(db_session, files.write("ideas", all_one, IDEAS[:1]), files.write("placed", all_one))
    await db_session.rollback()
    joined = [IDEAS[0], IDEAS[1] | {"merged_into": ONE}]
    await ideas.load(db_session, files.write("ideas", all_one, joined), files.write("placed", all_one))

    assert await states(db_session) == {ONE: "confirmed", TWO: "proposed"}
    assert await ideas.confirm(db_session, BOOK, FIRST_PAGE) == 1
    assert await ideas.registered_among(db_session, [ONE, TWO]) == {ONE}
    assert set(map(tuple, (await standing(db_session)).values())) == {(ONE,)}


@pytest.mark.parametrize(
    ("first", "second", "given", "said"),
    [
        (places()[1:], places()[1:], IDEAS, "left out"),
        (places(), places()[1:], IDEAS, "one file alone"),
        (places(), places(GM001={"idea": f"{BOOK}/p010/i9"}), IDEAS, "no open idea"),
        (places(), places(), [IDEAS[0], IDEAS[1] | {"pages": [13]}], "not of this lesson"),
        (places(), places(), [IDEAS[0], IDEAS[1] | {"name": "فكرة أولى"}], "one name"),
        (places(), places(), [IDEAS[0], IDEAS[1] | {"id": f"{BOOK}/p013/i2"}], "an idea of this lesson"),
        (places(GM001={"also": [ONE]}), places(), IDEAS, "twice"),
    ],
)
async def test_files_that_break_a_rule_change_nothing(
    files: Files, db_session: AsyncSession, first: Any, second: Any, given: Any, said: str
):
    with pytest.raises(IdeaFileError, match=said):
        await ideas.load(db_session, files.write("ideas", first, given), files.write("placed", second))

    await db_session.rollback()
    assert (await states(db_session), await standing(db_session)) == ({}, {})
