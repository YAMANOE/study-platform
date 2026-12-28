"""Loading pages into the library: once, again, changed, and refused."""

import asyncio
import hashlib

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.modules.s05_library.exceptions import LoadError
from src.modules.s05_library.ledger import LEDGER
from src.modules.s05_library.load import LoadReport
from src.modules.s05_library.models import BookEdition, BookPage
from src.wiring.events import LEDGERS
from tests.integration.library.conftest import BOOK, Shelf, png, record


async def page_row(db: AsyncSession, page: int) -> BookPage:
    found = await db.get(BookPage, (BOOK, page), populate_existing=True)
    assert found is not None
    return found


async def events(db: AsyncSession) -> list[tuple[str, str, int]]:
    outbox = LEDGER.outbox
    rows = await db.execute(
        select(outbox.c.event_type, outbox.c.record_id, outbox.c.record_version).order_by(outbox.c.position)
    )
    return [tuple(row) for row in rows]  # type: ignore[misc]


async def test_a_load_stores_the_pages_unreviewed_with_an_event_each(shelf: Shelf, db_session: AsyncSession):
    report = await shelf.load(db_session)

    assert (report.books_added, report.pages_added) == (1, 3)
    row = await page_row(db_session, 10)
    assert (row.printed_page_number, row.image_width, row.image_height) == ("8", 6, 8)
    assert (row.review_status, row.version) == ("unreviewed", 1)
    assert await events(db_session) == [("BookPublished", BOOK, 1)] + [
        ("PagePublished", f"{BOOK}/p0{page}", 1) for page in (10, 11, 12)
    ]
    assert LEDGER in LEDGERS


async def test_the_image_is_stored_untouched_under_its_hash(shelf: Shelf, db_session: AsyncSession):
    await shelf.load(db_session)
    row = await page_row(db_session, 10)
    stored = (shelf.storage / row.image_file).read_bytes()

    assert stored == png(shade=10)
    assert row.image_hash == hashlib.sha256(stored).hexdigest()
    assert row.image_hash in row.image_file


async def test_loading_again_changes_nothing(shelf: Shelf, db_session: AsyncSession):
    await shelf.load(db_session)
    before = [(await page_row(db_session, page)).updated_at for page in (10, 11, 12)]
    recorded = await events(db_session)

    report = await shelf.load(db_session)

    assert report == LoadReport(books_unchanged=1, pages_unchanged=3)
    assert [(await page_row(db_session, page)).updated_at for page in (10, 11, 12)] == before
    assert await events(db_session) == recorded
    assert await db_session.scalar(select(func.count()).select_from(BookPage)) == 3


async def test_loading_again_keeps_a_review_and_restores_a_lost_image(shelf: Shelf, db_session: AsyncSession):
    await shelf.load(db_session)
    await db_session.execute(update(BookPage).values(review_status="reviewed"))
    await db_session.commit()
    image = shelf.storage / (await page_row(db_session, 10)).image_file
    image.unlink()

    await shelf.load(db_session)

    assert (await page_row(db_session, 10)).review_status == "reviewed"
    assert image.read_bytes() == png(shade=10)


@pytest.mark.parametrize("change", ["record", "image"])
async def test_a_changed_page_replaces_the_old_one(shelf: Shelf, db_session: AsyncSession, change: str):
    await shelf.load(db_session)
    await db_session.execute(update(BookPage).values(review_status="reviewed"))
    await db_session.commit()
    if change == "record":
        shelf.put(11, record(11, text="نص مصحّح"))
    else:
        shelf.put(11, image=png(9, 12))

    report = await shelf.load(db_session)

    assert (report.pages_replaced, report.pages_unchanged) == (1, 2)
    changed, untouched = await page_row(db_session, 11), await page_row(db_session, 10)
    assert (changed.version, changed.review_status) == (2, "unreviewed")
    assert (untouched.version, untouched.review_status) == (1, "reviewed")
    assert (await events(db_session))[-1] == ("PagePublished", f"{BOOK}/p011", 2)
    if change == "record":
        assert changed.record["elements"][1]["text"] == "نص مصحّح"
    else:
        assert (changed.image_width, changed.image_height) == (9, 12)


async def test_a_changed_description_updates_the_book(shelf: Shelf, db_session: AsyncSession):
    await shelf.load(db_session)
    shelf.describe(curriculum_version="2026/2027")

    report = await shelf.load(db_session)
    book = await db_session.get(BookEdition, BOOK)

    assert (report.books_changed, report.pages_unchanged) == (1, 3)
    assert book is not None and (book.curriculum_version, book.version) == ("2026/2027", 2)


async def test_another_source_file_needs_another_book_id(shelf: Shelf, db_session: AsyncSession):
    """D45: a new edition never replaces the one students already have notes on."""
    await shelf.load(db_session)
    other = "b" * 64
    shelf.describe(source_file_hash=other)
    for page in (10, 11, 12):
        content = record(page)
        content["page"]["file_version"] = other
        shelf.put(page, content)

    with pytest.raises(LoadError, match="new edition"):
        await shelf.load(db_session)

    assert (await page_row(db_session, 10)).version == 1


def _break_record(shelf: Shelf) -> None:
    content = record(11)
    content["elements"][0]["bbox"] = [0.9, 0.1, 0.1, 0.2]
    shelf.put(11, content)


def _break_source(shelf: Shelf) -> None:
    shelf.describe(source_file_hash="b" * 64)


def _drop_image(shelf: Shelf) -> None:
    (shelf.pages / f"{BOOK}-p011.png").unlink()


def _cut_image(shelf: Shelf) -> None:
    shelf.put(11, image=png()[:-5])


def _unknown_book(shelf: Shelf) -> None:
    shelf.describe(id="OTHER")


def _past_the_end(shelf: Shelf) -> None:
    shelf.describe(page_count=11)


def _same_page_twice(shelf: Shelf) -> None:
    (shelf.records / "copy.json").write_bytes((shelf.records / f"{BOOK}-p010.json").read_bytes())


def _nul(shelf: Shelf) -> None:
    shelf.put(11, record(11, text="a\0b"))


@pytest.mark.parametrize(
    "spoil",
    [_break_record, _break_source, _drop_image, _cut_image, _unknown_book, _past_the_end, _same_page_twice, _nul],
)
async def test_one_bad_file_loads_nothing(shelf: Shelf, db_session: AsyncSession, spoil):
    spoil(shelf)

    with pytest.raises(LoadError):
        await shelf.load(db_session)

    assert await db_session.scalar(select(func.count()).select_from(BookPage)) == 0
    assert await events(db_session) == []


async def test_two_loads_at_once_write_each_page_once(shelf: Shelf, test_db_engine: AsyncEngine):
    sessions = async_sessionmaker(test_db_engine, expire_on_commit=False)

    async def one() -> LoadReport:
        async with sessions() as db:
            return await shelf.load(db)

    reports = await asyncio.gather(one(), one())

    assert sorted(report.pages_added for report in reports) == [0, 3]
    async with sessions() as db:
        assert len(await events(db)) == 4
