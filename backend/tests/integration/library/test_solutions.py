"""Solutions under unsolved questions: loading a file of them, and the page that carries them (D97, D98, D253)."""

import json
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library.exceptions import LoadError
from src.modules.s05_library.ledger import LEDGER
from src.modules.s05_library.load import LoadReport, load
from src.modules.s05_library.models import BookPage, QuestionSolution
from src.modules.s10_assistant import scripture
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import BOOK, Shelf, record
from tests.integration.skeleton.test_students import sign_in

QUESTION = f"{BOOK}/p010/q1"
GUIDE = {
    "source": "teacher_guide",
    "source_reference": "دليل تجريبي، صفحة 1",
    "result": "$4$",
    "steps": [{"index": 1, "text": "$2+2=4$", "reason": "بالجمع"}],
}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def load_with(shelf: Shelf, db: AsyncSession, solutions: Any) -> LoadReport:
    file: Path = shelf.book_meta.parent / "solutions.json"
    file.write_text(solutions if isinstance(solutions, str) else json.dumps(solutions))

    return await load(
        db, records=shelf.records, pages=shelf.pages, book_meta=shelf.book_meta, storage=shelf.storage, solutions=file
    )


async def published(db: AsyncSession) -> list[int]:
    outbox = LEDGER.outbox
    found = await db.scalars(
        select(outbox.c.record_version).where(outbox.c.event_type == "SolutionPublished").order_by(outbox.c.position)
    )
    return list(found)


async def test_loading_is_idempotent_and_a_change_is_a_new_version(shelf: Shelf, db_session: AsyncSession):
    first = await load_with(shelf, db_session, {QUESTION: GUIDE})
    again = await load_with(shelf, db_session, {QUESTION: GUIDE})
    changed = await load_with(shelf, db_session, {QUESTION: {**GUIDE, "result": "$5$"}})
    without = await shelf.load(db_session)

    assert (first.solutions_added, first.solutions_unchanged) == (1, 0)
    assert again == LoadReport(books_unchanged=1, pages_unchanged=3, solutions_unchanged=1)
    assert changed.solutions_replaced == 1
    assert without.solutions_unchanged == 0
    row = (await db_session.scalars(select(QuestionSolution).execution_options(populate_existing=True))).one()
    assert (row.version, row.content["result"]) == (2, "$5$")
    assert await published(db_session) == [1, 2]


@pytest.mark.parametrize(
    "solutions",
    [
        "not json",
        {"../q1": GUIDE},
        {f"{BOOK}/p010/nope": GUIDE},
        {f"{BOOK}/p013/q1": GUIDE},
        {f"{BOOK}/p010/ex1": GUIDE},
        {QUESTION: {**GUIDE, "source": "a friend"}},
        {QUESTION: {**GUIDE, "source_reference": None}},
        {QUESTION: {**GUIDE, "result": None, "steps": []}},
        {QUESTION: {**GUIDE, "steps": [{"index": 2, "text": "$4$"}]}},
        {QUESTION: {**GUIDE, "extra": 1}},
        {QUESTION: {**GUIDE, "result": "a\0b"}},
        {QUESTION: {"source": "platform", "result": "$4$", "platform_explanation": []}},
    ],
)
async def test_a_bad_solution_stops_the_whole_load(shelf: Shelf, db_session: AsyncSession, solutions: Any):
    with pytest.raises(LoadError):
        await load_with(shelf, db_session, solutions)

    assert await db_session.scalar(select(func.count()).select_from(QuestionSolution)) == 0


async def test_a_question_the_book_solves_takes_no_solution(shelf: Shelf, db_session: AsyncSession):
    page = record(10)
    step = next(element for element in page["elements"] if element["type"] == "solution_step")
    step["parent_id"] = QUESTION
    page["relations"][0]["target"] = QUESTION
    shelf.put(10, page)

    with pytest.raises(LoadError, match="D253"):
        await load_with(shelf, db_session, {QUESTION: GUIDE})


async def test_the_page_carries_the_solution_on_questions_only(client: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    only_result = {
        "source": "teacher_guide",
        "source_reference": "دليل تجريبي، صفحة 2",
        "result": "$4$",
        "platform_explanation": [{"index": 1, "text": "$2+2=4$"}],
    }
    await load_with(shelf, db_session, {QUESTION: GUIDE, f"{BOOK}/p011/q1": only_result})
    await subscribed(client, db_session)
    await sign_in(client)

    async def elements(page: int) -> dict[str, Any]:
        body = (await client.get(f"/api/v1/library/books/{BOOK}/pages/{page}")).json()
        return {element["id"].rsplit("/", 1)[1]: element for element in body["elements"]}

    assert (await elements(10))["q1"]["solution"] == {**GUIDE, "platform_explanation": None}
    assert (await elements(11))["q1"]["solution"] == {
        **only_result,
        "steps": [],
        "platform_explanation": [{"index": 1, "text": "$2+2=4$", "reason": None}],
    }
    unsolved = await elements(12)
    assert unsolved["q1"]["solution"] is None
    assert [key for key, element in unsolved.items() if "solution" in element] == ["q1"]


@pytest.mark.parametrize("where", ["a record", "a solution"])
async def test_typed_scripture_stops_the_whole_load(
    shelf: Shelf, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, where: str
):
    """The words are made up, and so is the list they are on."""
    invented = "سلم معدني طويل لامع"
    monkeypatch.setattr(scripture, "_digests", lambda: scripture.digest(invented.split()))
    if where == "a record":
        shelf.put(11, record(11, text=f"قرأ: {invented}"))
    reason = invented if where == "a solution" else "بالجمع"

    with pytest.raises(LoadError, match="words of the Quran"):
        await load_with(shelf, db_session, {QUESTION: {**GUIDE, "steps": [{**GUIDE["steps"][0], "reason": reason}]}})
    assert await db_session.scalar(select(func.count()).select_from(BookPage)) == 0
