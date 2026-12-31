"""Covers: stored by the command, read over HTTP. The pictures are made here."""

from io import BytesIO
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s05_library import covers
from src.modules.s05_library.exceptions import LoadError, NoCoverError
from tests.integration.library.conftest import BOOK, Shelf
from tests.integration.skeleton.test_students import register, sign_in

LIBRARY = "/api/v1/library"
UNLOADED = "OTHER_SE1"
"""A book whose pages are not here."""

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


def webp(shade: int = 200) -> bytes:
    made = BytesIO()
    Image.new("RGB", (30, 40), (shade, shade, 40)).save(made, "WEBP", lossless=True)
    return made.getvalue()


@pytest.fixture
def given(tmp_path: Path) -> Path:
    folder = tmp_path / "given"
    folder.mkdir()
    for book in (BOOK, UNLOADED):
        (folder / f"{book}.webp").write_bytes(webp())
    return folder


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> AsyncClient:
    """Signed in, and with neither consent nor a plan."""
    await shelf.load(db_session)
    await register(client)
    await sign_in(client)
    return client


async def test_the_cover_of_a_book_loaded_or_not(student: AsyncClient, shelf: Shelf, given: Path):
    assert covers.main([str(given)]) == 0

    addresses = {book: f"{LIBRARY}/books/{book}/cover" for book in (UNLOADED, BOOK)}
    listed = (await student.get(f"{LIBRARY}/covers")).json()
    assert listed == {"covers": [{"book_id": book, "cover_url": url} for book, url in addresses.items()]}
    [book] = (await student.get(f"{LIBRARY}/books")).json()["books"]
    assert book["cover_url"] == addresses[BOOK]

    for url in addresses.values():
        answer = await student.get(url)
        assert (answer.status_code, answer.headers["Content-Type"], answer.content) == (200, "image/webp", webp())
        assert answer.headers["Cache-Control"] == "private, no-cache"
        again = await student.get(url, headers={"If-None-Match": answer.headers["ETag"]})
        assert (again.status_code, again.content) == (304, b"")

    student.cookies.clear()
    assert (await student.get(addresses[BOOK])).status_code == 401
    assert (await student.get(f"{LIBRARY}/covers")).status_code == 401


async def test_a_book_without_a_cover(student: AsyncClient):
    assert (await student.get(f"{LIBRARY}/covers")).json() == {"covers": []}
    assert (await student.get(f"{LIBRARY}/books")).json()["books"][0]["cover_url"] is None
    for book in (BOOK, "NONE", "%2e%2e", "a.b", "x" * 300):
        answer = await student.get(f"{LIBRARY}/books/{book}/cover")
        assert answer.status_code == 404, book
    assert (await student.get(f"{LIBRARY}/books/{BOOK}/cover")).json()["code"] == "no_cover"


@pytest.mark.parametrize("name", ["..", "../given/TEST_SE1", "", "a\0b", "TEST_SE1.webp"])
def test_only_the_id_of_a_book_names_a_file(shelf: Shelf, given: Path, name: str):
    covers.load_covers(given, shelf.storage)
    with pytest.raises(NoCoverError):
        covers.find_cover(shelf.storage, name)


async def test_a_new_cover_takes_the_place_of_the_old(student: AsyncClient, shelf: Shelf, given: Path):
    assert set(covers.load_covers(given, shelf.storage).values()) == {"added"}
    before = await student.get(f"{LIBRARY}/books/{BOOK}/cover")
    (given / f"{UNLOADED}.webp").unlink()
    (given / f"{BOOK}.webp").write_bytes(webp(90))

    assert covers.load_covers(given, shelf.storage) == {BOOK: "replaced"}
    assert covers.load_covers(given, shelf.storage) == {BOOK: "unchanged"}
    after = await student.get(f"{LIBRARY}/books/{BOOK}/cover", headers={"If-None-Match": before.headers["ETag"]})
    assert (after.status_code, after.content) == (200, webp(90))
    assert covers.books_with_cover(shelf.storage) == [UNLOADED, BOOK]


@pytest.mark.parametrize(
    ("name", "content"),
    [("BOOK_1", b"not a picture"), ("BOOK_1", webp()[:-20]), ("BOOK 1", webp()), ("x" * 41, webp())],
    ids=["no picture", "cut short", "no book id", "too long"],
)
def test_one_bad_file_and_nothing_is_stored(shelf: Shelf, given: Path, name: str, content: bytes, capsys):
    (given / f"{name}.webp").write_bytes(content)
    with pytest.raises(LoadError):
        covers.load_covers(given, shelf.storage)
    assert covers.main([str(given)]) == 1
    assert name in capsys.readouterr().err
    assert covers.books_with_cover(shelf.storage) == []


def test_a_picture_of_another_kind_or_too_large_is_refused(shelf: Shelf, given: Path, monkeypatch: pytest.MonkeyPatch):
    made = BytesIO()
    Image.new("RGB", (3, 4)).save(made, "PNG")
    (given / "BOOK_1.webp").write_bytes(made.getvalue())
    with pytest.raises(LoadError):
        covers.load_covers(given, shelf.storage)
    (given / "BOOK_1.webp").unlink()
    monkeypatch.setattr(covers, "MAX_BYTES", 10)
    with pytest.raises(LoadError):
        covers.load_covers(given, shelf.storage)


def test_an_empty_folder_is_a_mistake(shelf: Shelf, tmp_path: Path):
    with pytest.raises(LoadError):
        covers.load_covers(tmp_path / "nowhere", shelf.storage)
