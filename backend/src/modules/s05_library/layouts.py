"""Where each page may open for its buttons, worked out from its picture once and kept beside it.

    uv run python -m src.modules.s05_library.layouts [--jobs N]

A layout is named by the SHA-256 of its picture, that of its record and the version of the rules that made it
(``s06_content_prep.page_layout``), so like a version of a picture it is found without a table, never belongs to another
page, and can be deleted and made again at any time. The command makes what is missing. A page read before that has its
layout made then, which takes about half a second, once.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from io import BytesIO
from pathlib import Path
from typing import Any

from sqlalchemy import select

from ...infrastructure.config.settings import settings
from ...infrastructure.database.session import dispose_engine, local_session
from ...infrastructure.logging import get_logger
from .models import BookPage
from .storage import read_png, write_whole

logger = get_logger(__name__)


def file_of(image_hash: str, record_hash: str) -> str:
    """Its place under the storage directory."""
    from ..s06_content_prep.page_layout import VERSION  # noqa: PLC0415

    return f"layouts/{image_hash[:2]}/{image_hash}.{record_hash[:16]}.v{VERSION}.json"


def measure(content: bytes, record: dict[str, Any]) -> dict[str, Any]:
    """The layout of a page from the bytes of its picture."""
    # Only where a layout is missing: the API does not load an image library otherwise.
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    from ..s06_content_prep.page_layout import lay_out  # noqa: PLC0415

    with Image.open(BytesIO(content)) as opened:
        return lay_out(np.asarray(opened.convert("RGB")), record)


def read_or_make(
    root: Path, image_file: str, image_hash: str, record: dict[str, Any], record_hash: str
) -> dict[str, Any] | None:
    """The layout of a page, made now when it is not there yet. None when its picture cannot be read."""
    place = root / file_of(image_hash, record_hash)
    try:
        kept: dict[str, Any] = json.loads(place.read_bytes())
        return kept
    except (OSError, ValueError):
        pass
    try:
        made = measure(read_png(root / image_file).content, record)
    except (OSError, ValueError) as error:
        logger.error("no layout for %s: %s", image_file, error)
        return None
    try:
        write_whole(place, json.dumps(made, ensure_ascii=False, separators=(",", ":")).encode())
    except OSError as error:
        # It is right all the same, and made again for the next reader.
        logger.warning("the layout of %s was not kept: %s", image_file, error)

    return made


async def _pages() -> list[tuple[str, str, str, str, int]]:
    columns = (BookPage.image_file, BookPage.image_hash, BookPage.record_hash, BookPage.book_id, BookPage.pdf_page)
    async with local_session() as db:
        found = await db.execute(select(*columns).order_by(BookPage.book_id, BookPage.pdf_page))
        return [tuple(row) for row in found]


async def _records(missing: Sequence[tuple[str, str, str, str, int]]) -> list[dict[str, Any]]:
    async with local_session() as db:
        return [(await db.get_one(BookPage, (book_id, pdf_page))).record for *_, book_id, pdf_page in missing]


async def _missing(root: Path) -> tuple[int, list[tuple[str, str, dict[str, Any], str]]]:
    try:
        pages = await _pages()
        missing = [one for one in pages if not (root / file_of(one[1], one[2])).is_file()]
        records = await _records(missing)
    finally:
        await dispose_engine()

    return len(pages), [(one[0], one[1], record, one[2]) for one, record in zip(missing, records, strict=True)]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Work out where each page may open, for the pages that have no layout.")
    parser.add_argument("--jobs", type=int, default=1, help="pages worked on at once")
    jobs = parser.parse_args(argv).jobs
    root = settings.LIBRARY_STORAGE_DIR
    pages, missing = asyncio.run(_missing(root))
    failed = []
    with ProcessPoolExecutor(jobs) as pool:
        waiting = [(one[0], pool.submit(partial(read_or_make, root), *one)) for one in missing]
        for file, job in waiting:
            if job.result() is None:
                failed.append(file)
    print(f"{pages} pages, {len(missing) - len(failed)} layouts made.")
    for file in failed:
        print(f"{file}: no layout, its picture cannot be read", file=sys.stderr)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
