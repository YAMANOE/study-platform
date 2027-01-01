"""Lighter versions of the page images, made from the stored originals and served in their place.

    uv run python -m src.modules.s05_library.versions [--jobs N]

The original stays as it is: it is the record (D45). A version is named by the SHA-256 of its original, its recipe and
its width, so it is found without a table, never belongs to another image, and can be deleted and made again at any
time. The command makes what is missing and leaves the rest. A page whose version is missing is served from its
original.

``LIBRARY_PAGE_IMAGES`` names what is served. After changing it, run the command again; until then students get originals.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from io import BytesIO
from pathlib import Path
from typing import Any

from sqlalchemy import select

from ...infrastructure.config.settings import settings
from ...infrastructure.database.session import dispose_engine, local_session
from .models import BookPage
from .storage import read_png, write_whole

SMALLER_WIDTHS = (240, 828)
"""In pixels, beside the page's own width: a page among the others of its lesson, and phones up to 414 points wide at two
pixels each. At three they need it all."""


@dataclass(frozen=True)
class Recipe:
    """How a version is written. ``name`` is part of the file's name: change it whenever ``options`` change."""

    name: str
    format: str
    media_type: str
    options: dict[str, Any] = field(default_factory=dict)


RECIPES = {
    recipe.name: recipe
    for recipe in (
        Recipe("webp-lossless", "WEBP", "image/webp", {"lossless": True, "quality": 80, "method": 4}),
        Recipe("webp-q92", "WEBP", "image/webp", {"quality": 92, "method": 6}),
        Recipe("avif-q80", "AVIF", "image/avif", {"quality": 80, "subsampling": "4:4:4", "speed": 6, "max_threads": 1}),
    )
}


@dataclass(frozen=True)
class Choice:
    """What one kind of browser gets: a recipe for the page's own width, and one for the smaller."""

    full: Recipe
    smaller: Recipe

    @property
    def media_type(self) -> str:
        return self.full.media_type


def _choice(full: str, smaller: str) -> Choice:
    return Choice(RECIPES[full], RECIPES[smaller])


# A smaller image is no exact copy whatever its recipe, and without loss it came out nearly as heavy as the full page.
EXACT = _choice("webp-lossless", smaller="webp-q92")
SERVED: dict[str, tuple[Choice, ...]] = {
    "webp-exact": (EXACT,),
    "webp-q92": (_choice("webp-q92", smaller="webp-q92"),),
    # Phones from before 2022 show WebP and not AVIF.
    "avif-q80": (_choice("avif-q80", smaller="avif-q80"), EXACT),
    "original": (),
}
"""What each value of ``LIBRARY_PAGE_IMAGES`` serves, the first the browser can show. The original comes after all."""


@dataclass(frozen=True)
class ServedImage:
    file: Path
    media_type: str
    etag: str
    width: int


def in_use() -> tuple[Choice, ...]:
    return SERVED[settings.LIBRARY_PAGE_IMAGES]


def widths_of(original_width: int) -> list[int]:
    """The widths a page can be asked for in, the smallest first. The last is its own."""
    smaller = SMALLER_WIDTHS if in_use() else ()

    return [*(width for width in smaller if width < original_width), original_width]


def file_of(sha256: str, recipe: Recipe, width: int) -> str:
    """Its place under the storage directory."""
    return f"versions/{sha256[:2]}/{sha256}.{recipe.name}-{width}.{recipe.format.lower()}"


def files_of(sha256: str, choice: Choice, original_width: int) -> dict[int, tuple[Recipe, str]]:
    """The recipe and the file of each width, the smallest first."""
    recipes = {width: choice.full if width == original_width else choice.smaller for width in widths_of(original_width)}

    return {width: (recipe, file_of(sha256, recipe, width)) for width, recipe in recipes.items()}


def accepts(accept: str, media_type: str) -> bool:
    """Whether the browser names this type itself. ``image/*`` does not count: old ones send it for what they cannot show."""
    for one in accept.lower().split(","):
        name, *parameters = (part.strip() for part in one.split(";"))
        if name == media_type:
            weight = next((value[2:] for value in parameters if value.startswith("q=")), "1")
            try:
                return float(weight) > 0
            except ValueError:
                return False

    return False


def choose(original: str, sha256: str, original_width: int, *, accept: str, width: int | None) -> ServedImage:
    """The smallest version at least as wide as asked that the browser can show and that is there, or the original."""
    root = settings.LIBRARY_STORAGE_DIR
    for choice in in_use():
        if not accepts(accept, choice.media_type):
            continue
        for one, (recipe, name) in files_of(sha256, choice, original_width).items():
            if one < (width or original_width) and one != original_width:
                continue
            file = root / name
            if file.is_file():
                return ServedImage(file, recipe.media_type, f'"{sha256}.{recipe.name}-{one}"', one)

    return ServedImage(root / original, "image/png", f'"{sha256}"', original_width)


def make(content: bytes, recipe: Recipe, width: int) -> bytes:
    """One version of an original."""
    # Only this command needs it: the API does not load an image library.
    from PIL import Image  # noqa: PLC0415

    with Image.open(BytesIO(content)) as opened:
        image = opened.convert("RGB")
    if width < image.width:
        image = image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS)
    made = BytesIO()
    image.save(made, recipe.format, **recipe.options)

    return made.getvalue()


@dataclass(frozen=True)
class Made:
    recipe: str
    width: int
    original_bytes: int
    version_bytes: int


def make_missing(root: Path, choice: Choice, image_file: str, sha256: str, original_width: int) -> list[Made]:
    """The versions one original does not have yet.

    Raises:
        ValueError, OSError: The original is not there, or its bytes are not the ones it is named by.
    """
    files = files_of(sha256, choice, original_width)
    missing = {width: (recipe, root / name) for width, (recipe, name) in files.items() if not (root / name).is_file()}
    if not missing:
        return []

    original = read_png(root / image_file)
    if original.sha256 != sha256:
        raise ValueError(f"{image_file} is not the image it is named by")
    done = []
    for width, (recipe, place) in missing.items():
        content = make(original.content, recipe, width)
        write_whole(place, content)
        done.append(Made(recipe.name, width, len(original.content), len(content)))

    return done


async def _originals() -> list[tuple[str, str, int]]:
    columns = (BookPage.image_file, BookPage.image_hash, BookPage.image_width)
    try:
        async with local_session() as db:
            found = await db.execute(select(*columns).distinct().order_by(BookPage.image_file))
            return [(row.image_file, row.image_hash, row.image_width) for row in found]
    finally:
        await dispose_engine()


def _report(originals: int, made: list[Made]) -> None:
    print(f"{settings.LIBRARY_PAGE_IMAGES}: {originals} originals, {len(made)} versions made.")
    for recipe, width in sorted({(one.recipe, one.width) for one in made}):
        alike = [one for one in made if (one.recipe, one.width) == (recipe, width)]
        before, after = (sum(getattr(one, name) for one in alike) for name in ("original_bytes", "version_bytes"))
        print(f"  {recipe} at {width} px: {len(alike)} images, {before:,} bytes as originals, {after:,} as versions.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make the lighter versions of the page images that are missing.")
    parser.add_argument("--jobs", type=int, default=1, help="images worked on at once")
    jobs = parser.parse_args(argv).jobs
    choices = in_use()
    if not choices:
        print("LIBRARY_PAGE_IMAGES is original: there is nothing to make.")
        return 0

    originals = asyncio.run(_originals())
    failed = 0
    made: list[Made] = []
    for choice in choices:
        with ThreadPoolExecutor(jobs) as pool:
            work = partial(make_missing, settings.LIBRARY_STORAGE_DIR, choice)
            waiting = [(original[0], pool.submit(work, *original)) for original in originals]
            for file, job in waiting:
                try:
                    made += job.result()
                except (OSError, ValueError) as error:
                    failed += 1
                    print(f"{file}: {error}", file=sys.stderr)
    _report(len(originals), made)

    if failed:
        print(f"{failed} versions were not made. Their pages are served as originals.", file=sys.stderr)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
