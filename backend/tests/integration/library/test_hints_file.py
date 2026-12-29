"""Loading a file of prepared hints beside the solutions (D93, D96). The hints themselves are S08's (D200)."""

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library.exceptions import LoadError
from src.modules.s05_library.load import LoadReport, load
from src.modules.s08_practice.ledger import LEDGER
from src.modules.s08_practice.models import QuestionHints
from tests.integration.library.conftest import BOOK, Shelf, record

QUESTION = f"{BOOK}/p010/q1"
HINTS = [{"level": 1, "text": "ابدأ من $x$"}, {"level": 2, "text": "ثم اجمع"}]


async def load_with(shelf: Shelf, db: AsyncSession, hints: Any) -> LoadReport:
    file: Path = shelf.book_meta.parent / "hints.json"
    file.write_text(hints if isinstance(hints, str) else json.dumps(hints))

    return await load(
        db, records=shelf.records, pages=shelf.pages, book_meta=shelf.book_meta, storage=shelf.storage, hints=file
    )


async def test_the_same_changes_nothing_and_a_change_is_a_new_version(shelf: Shelf, db_session: AsyncSession):
    changed = [HINTS[0], {"level": 2, "text": "ثم اطرح"}]
    first = await load_with(shelf, db_session, {QUESTION: HINTS})
    again = await load_with(shelf, db_session, {QUESTION: HINTS})
    other = await load_with(shelf, db_session, {QUESTION: changed})
    await shelf.load(db_session)

    assert (first.hints_added, first.hints_unchanged) == (1, 0)
    assert again == LoadReport(books_unchanged=1, pages_unchanged=3, hints_unchanged=1)
    assert other == LoadReport(books_unchanged=1, pages_unchanged=3, hints_replaced=1)
    row = (await db_session.scalars(select(QuestionHints).execution_options(populate_existing=True))).one()
    assert (row.activity_id, row.version, row.content) == (QUESTION, 2, changed)
    outbox = LEDGER.outbox
    events = await db_session.scalars(
        select(outbox.c.record_version).where(outbox.c.event_type == "HintsPublished").order_by(outbox.c.position)
    )
    assert list(events) == [1, 2]


@pytest.mark.parametrize(
    "hints",
    [
        "not json",
        {"../q1": HINTS},
        {f"{BOOK}/p010/nope": HINTS},
        {f"{BOOK}/p013/q1": HINTS},
        {f"{BOOK}/p010/ex1": HINTS},
        {QUESTION: HINTS[:1]},
        {QUESTION: [*HINTS, {"level": 2, "text": "ثالث"}]},
        {QUESTION: HINTS[::-1]},
        {QUESTION: [HINTS[0], {"level": 3, "text": "ثالث"}]},
        {QUESTION: [HINTS[0], {"level": 2, "text": " "}]},
        {QUESTION: [HINTS[0], {"level": 2, "text": "$x"}]},
        {QUESTION: [HINTS[0], {"level": 2, "text": "a\0b"}]},
        {QUESTION: [HINTS[0], {**HINTS[1], "extra": 1}]},
        {QUESTION: HINTS, f"{BOOK}/p010/nope": HINTS},
    ],
)
async def test_one_bad_hint_stops_the_whole_load(shelf: Shelf, db_session: AsyncSession, hints: Any):
    with pytest.raises(LoadError):
        await load_with(shelf, db_session, hints)

    assert await db_session.scalar(select(func.count()).select_from(QuestionHints)) == 0


async def test_a_question_the_book_solves_takes_no_hints(shelf: Shelf, db_session: AsyncSession):
    page = record(10)
    step = next(element for element in page["elements"] if element["type"] == "solution_step")
    step["parent_id"] = QUESTION
    page["relations"][0]["target"] = QUESTION
    shelf.put(10, page)

    with pytest.raises(LoadError, match="D253"):
        await load_with(shelf, db_session, {QUESTION: HINTS})


async def test_a_question_on_two_pages_has_its_hints_where_it_starts(shelf: Shelf, db_session: AsyncSession):
    page = record(10)
    tail = f"{BOOK}/p011/q1"
    page["relations"].append({"type": "continues_on_next_page", "source": QUESTION, "target": tail})
    shelf.put(10, page)

    await load_with(shelf, db_session, {tail: HINTS})
    assert await db_session.scalar(select(QuestionHints.activity_id)) == QUESTION

    with pytest.raises(LoadError, match="one question"):
        await load_with(shelf, db_session, {QUESTION: HINTS, tail: HINTS})
