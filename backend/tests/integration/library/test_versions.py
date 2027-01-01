"""The lighter versions of a page's image: made from the original, chosen for the browser, and never needed."""

import hashlib
from io import BytesIO
from pathlib import Path

import pytest
from anyio import to_thread
from httpx import AsyncClient, Response
from PIL import Image, ImageChops, ImageDraw, ImageStat
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.config.settings import settings
from src.modules.s05_library import versions
from src.modules.s05_library.models import BookPage
from src.modules.s05_library.versions import RECIPES, SERVED, accepts, file_of, make_missing, widths_of
from tests.integration.entitlements.helpers import said, subscribed
from tests.integration.identity.helpers import DEVICES, PHONE_AGENT, signed_in
from tests.integration.library.conftest import BOOK, Shelf
from tests.integration.library.test_api import PAGES
from tests.integration.skeleton.test_students import sign_in

WIDTH, HEIGHT = 1241, 1654
IMAGE = f"{PAGES}/10/image"
CHROME = "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"
SAFARI_14 = "image/webp,image/png,image/svg+xml,image/*;q=0.8,video/*;q=0.8,*/*;q=0.5"
SAFARI_13 = "image/png,image/svg+xml,image/*;q=0.8,video/*;q=0.8,*/*;q=0.5"
EXACT = SERVED["webp-exact"][0]

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


def drawn_page() -> bytes:
    """Strokes the size of small print, thin lines of a graph, and a gradient like a photograph. No real page."""
    image = Image.new("RGB", (WIDTH, HEIGHT), "white")
    pen = ImageDraw.Draw(image)
    for line in range(30):
        for letter in range(90):
            x, y = 80 + letter * 12, 80 + line * 26
            pen.arc((x, y, x + 8, y + 10 + letter % 5), 20 * line, 20 * line + 250, fill=(20, 20, 60), width=1 + letter % 2)
    for step in range(20):
        pen.line((100 + 30 * step, 950, 100 + 30 * step, 1250), fill=(170, 200, 230))
    pen.line((100, 1250, 670, 950), fill=(200, 30, 40), width=2)
    red = Image.linear_gradient("L").resize((400, 300))
    blue = Image.radial_gradient("L").resize((400, 300))
    image.paste(Image.merge("RGB", (red, ImageChops.multiply(red, blue), blue)), (760, 950))
    content = BytesIO()
    image.save(content, "PNG")

    return content.getvalue()


ORIGINAL = drawn_page()
SHA256 = hashlib.sha256(ORIGINAL).hexdigest()
FILES = {width: name for width, (_, name) in versions.files_of(SHA256, EXACT, WIDTH).items()}


def looks_like(content: bytes, original: bytes = ORIGINAL) -> bool:
    """The same page to the eye, but for the code at its edges."""
    one, other = (opened(each).convert("L") for each in (content, original))
    width, height = one.size
    inside = (30, 30, width - 30, height - 30)

    return one.size == other.size and ImageStat.Stat(ImageChops.difference(one.crop(inside), other.crop(inside))).mean[0] < 2


def opened(content: bytes) -> Image.Image:
    return Image.open(BytesIO(content))


async def make_all(db: AsyncSession, root: Path, setting: str = "webp-exact") -> int:
    rows = await db.execute(select(BookPage.image_file, BookPage.image_hash, BookPage.image_width))
    return sum(len(make_missing(root, choice, *row)) for row in rows.all() for choice in SERVED[setting])


@pytest.fixture
async def student(client: AsyncClient, shelf: Shelf, db_session: AsyncSession) -> AsyncClient:
    """Signed in, with a drawn page 10 whose versions are not made yet."""
    shelf.put(10, image=ORIGINAL)
    await shelf.load(db_session)
    await subscribed(client, db_session)
    await sign_in(client)

    return client


async def ask(student: AsyncClient, accept: str = CHROME, **query: int) -> Response:
    answer = await student.get(IMAGE, params=query, headers={"Accept": accept, "Accept-Encoding": "gzip"})
    assert answer.status_code == 200, answer.text
    assert answer.headers["cache-control"] == "private, no-cache"
    assert "accept" in answer.headers["vary"].lower()

    return answer


async def test_the_page_says_which_widths_there_are(student: AsyncClient):
    assert (await student.get(f"{PAGES}/10")).json()["image_widths"] == [240, 828, WIDTH]
    # Never wider than the page itself: this one is 6 pixels.
    assert (await student.get(f"{PAGES}/11")).json()["image_widths"] == [6]


async def test_a_missing_version_is_answered_from_the_original(student: AsyncClient):
    for query in ({}, {"width": 828}):
        answer = await ask(student, **query)
        assert answer.headers["content-type"] == "image/webp"
        assert looks_like(answer.content)


async def test_the_browser_gets_the_width_it_asked_for(student: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    assert await make_all(db_session, shelf.storage) == 5

    sizes = {}
    for width in (1, 240, 390, 828, 829, WIDTH, 5000):
        answer = await ask(student, width=width)
        assert answer.headers["content-type"] == "image/webp"
        assert "content-encoding" not in answer.headers or answer.headers["content-encoding"] == "identity"
        sizes[width] = opened(answer.content).size
    whole = await ask(student)

    assert sizes == {1: (240, 320), 240: (240, 320), 390: (828, 1104), 828: (828, 1104)} | dict.fromkeys(
        (829, WIDTH, 5000), (WIDTH, HEIGHT)
    )
    assert looks_like(whole.content)


@pytest.mark.parametrize("accept", [SAFARI_13, "*/*", "image/webp;q=0, image/*"])
async def test_a_browser_that_does_not_name_the_format_gets_one_it_can_show(
    student: AsyncClient, shelf: Shelf, db_session: AsyncSession, accept: str
):
    await make_all(db_session, shelf.storage)

    answer = await ask(student, accept, width=828)

    assert answer.headers["content-type"] == "image/jpeg"
    assert looks_like(answer.content)


async def test_the_browsers_copy_is_checked_for_its_own_version(student: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    before = (await ask(student, width=828)).headers["etag"]
    await make_all(db_session, shelf.storage)
    tags = [before] + [(await ask(student, width=width)).headers["etag"] for width in (828, WIDTH)]
    assert len(set(tags)) == 3

    async def status(tag: str, width: int) -> int:
        answer = await student.get(IMAGE, params={"width": width}, headers={"Accept": CHROME, "If-None-Match": tag})
        assert "accept" in answer.headers["vary"].lower()
        return answer.status_code

    assert [await status(tag, 828) for tag in tags] == [200, 304, 200]
    assert [await status(tag, WIDTH) for tag in tags] == [200, 200, 304]


async def test_a_lost_version_falls_back_and_is_made_again(student: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    await make_all(db_session, shelf.storage)
    small = shelf.storage / FILES[828]
    made = small.read_bytes()
    small.unlink()

    assert opened((await ask(student, width=828)).content).size == (WIDTH, HEIGHT)

    assert await make_all(db_session, shelf.storage) == 1
    assert small.read_bytes() == made
    assert await make_all(db_session, shelf.storage) == 0


async def test_the_original_is_never_touched(student: AsyncClient, shelf: Shelf, db_session: AsyncSession):
    stored = shelf.storage / f"pages/{SHA256[:2]}/{SHA256}.png"
    changed = stored.stat().st_mtime_ns

    await make_all(db_session, shelf.storage)

    assert (stored.read_bytes(), stored.stat().st_mtime_ns) == (ORIGINAL, changed)


async def test_a_damaged_original_makes_no_version(shelf: Shelf, db_session: AsyncSession):
    shelf.put(10, image=ORIGINAL)
    await shelf.load(db_session)
    stored = shelf.storage / f"pages/{SHA256[:2]}/{SHA256}.png"
    stored.write_bytes((shelf.pages / f"{BOOK}-p011.png").read_bytes())

    with pytest.raises(ValueError, match="not the image it is named by"):
        make_missing(shelf.storage, EXACT, f"pages/{SHA256[:2]}/{SHA256}.png", SHA256, WIDTH)

    assert not (shelf.storage / FILES[WIDTH]).exists()


@pytest.mark.parametrize("name", ["webp-exact", "webp-q92", "avif-q80"])
async def test_changing_the_recipe_is_a_setting(
    student: AsyncClient, shelf: Shelf, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, name: str
):
    await make_all(db_session, shelf.storage, "webp-exact")
    monkeypatch.setattr(settings, "LIBRARY_PAGE_IMAGES", name)
    # Not made yet for this setting: what is there of it already, or else the original, but always the page.
    assert looks_like((await ask(student)).content)

    await make_all(db_session, shelf.storage, name)

    answer = await ask(student, width=828)
    assert answer.headers["content-type"] == "image/webp"
    assert opened(answer.content).size == (828, 1104)


async def test_a_phone_without_avif_gets_webp_when_avif_is_served(
    student: AsyncClient, shelf: Shelf, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "LIBRARY_PAGE_IMAGES", "avif-q80")
    await make_all(db_session, shelf.storage, "avif-q80")

    types = [(await ask(student, accept, width=240)).headers["content-type"] for accept in (CHROME, SAFARI_14, SAFARI_13)]

    # Too small to carry the code, so each goes out as it is stored. The last has no version, and gets the page drawn.
    assert types == ["image/avif", "image/webp", "image/jpeg"]


async def test_the_originals_can_be_served_to_everyone(
    student: AsyncClient, shelf: Shelf, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    await make_all(db_session, shelf.storage)
    monkeypatch.setattr(settings, "LIBRARY_PAGE_IMAGES", "original")

    assert (await student.get(f"{PAGES}/10")).json()["image_widths"] == [WIDTH]
    assert looks_like((await ask(student, width=828)).content)
    assert versions.main([]) == 0


async def test_study_on_another_device_closes_the_image_as_it_closes_the_page(
    client: AsyncClient, shelf: Shelf, db_session: AsyncSession
):
    await shelf.load(db_session)
    await subscribed(client, db_session)
    laptop, phone = await signed_in(client), await signed_in(client, agent=PHONE_AGENT)
    assert (await laptop.get(IMAGE)).status_code == 200
    assert (await phone.post(DEVICES, {"name": "هاتفي"})).status_code == 201

    assert said(await phone.get(IMAGE)) == said(await phone.get(f"{PAGES}/10")) == (409, "study_on_another_device")

    await phone.move_here()
    assert (await phone.get(IMAGE)).status_code == 200
    assert said(await laptop.get(IMAGE)) == (409, "study_on_another_device")


@pytest.mark.parametrize("width", ["0", "-5", "wide", "10001"])
async def test_a_width_no_page_has(student: AsyncClient, width: str):
    assert (await student.get(IMAGE, params={"width": width})).status_code == 422


def test_what_a_browser_accepts():
    assert accepts(CHROME, "image/webp") and accepts(CHROME, "image/avif") and accepts(SAFARI_14, "image/webp")
    assert not accepts(SAFARI_14, "image/avif") and not accepts(SAFARI_13, "image/webp") and not accepts("", "image/webp")
    assert not accepts("image/webp;q=0.0", "image/webp") and not accepts("image/webp;q=x", "image/webp")
    assert accepts("Image/WebP ; q=0.5", "image/webp")


async def test_the_command_makes_what_is_missing_and_says_so(
    student: AsyncClient, shelf: Shelf, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    rows = [(f"pages/{SHA256[:2]}/{SHA256}.png", SHA256, WIDTH), ("pages/no/none.png", "0" * 64, WIDTH)]

    async def originals() -> list[tuple[str, str, int]]:
        return rows

    monkeypatch.setattr(versions, "_originals", originals)

    assert await to_thread.run_sync(versions.main, ["--jobs", "2"]) == 1
    said_by_it = capsys.readouterr()
    assert "2 originals, 3 versions made" in said_by_it.out
    assert "pages/no/none.png" in said_by_it.err
    assert (await ask(student, width=828)).headers["content-type"] == "image/webp"

    rows.pop()
    assert await to_thread.run_sync(versions.main, []) == 0
    assert "0 versions made" in capsys.readouterr().out


def test_each_recipe_and_width_has_a_file_of_its_own():
    assert widths_of(WIDTH) == [240, 828, WIDTH] and widths_of(828) == [240, 828]
    names = {file_of(SHA256, recipe, width) for recipe in RECIPES.values() for width in (828, WIDTH)}
    assert len(names) == 2 * len(RECIPES)
