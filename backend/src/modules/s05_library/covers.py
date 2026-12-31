"""The official cover of each book: one WebP picture named by the book's id, under the storage directory.

    uv run python -m src.modules.s05_library.covers DIR

``DIR`` holds ``<book id>.webp`` files. All are checked before any is stored, a changed one takes the place of the one
before, and a cover ``DIR`` does not name stays. A book need not be loaded to have one. No table knows of them: what is
in the folder is what there is. The pictures are licensed, and never in the repository.
"""

import argparse
import hashlib
import re
import sys
from collections.abc import Sequence
from io import BytesIO
from pathlib import Path

from anyio import to_thread
from fastapi import Request

from ...infrastructure.config.settings import settings
from .constants import BOOK_ID_MAX_LENGTH, BOOK_ID_PATTERN
from .exceptions import LoadError, NoCoverError
from .storage import write_whole

FOLDER = "covers"
MAX_BYTES = 2_000_000
"""A cover is shown small. The official ones are under 40 kB."""


def _is_book_id(name: str) -> bool:
    return len(name) <= BOOK_ID_MAX_LENGTH and re.fullmatch(BOOK_ID_PATTERN, name) is not None


def find_cover(root: Path, book_id: str) -> tuple[Path, str]:
    """The file of a book's cover, and its ETag.

    Raises:
        NoCoverError: There is none.
    """
    file = root / FOLDER / f"{book_id}.webp"
    # Checked first: only an id can name a file here.
    if not _is_book_id(book_id) or not file.is_file():
        raise NoCoverError(f"no cover of {book_id}")

    return file, f'"{hashlib.sha256(file.read_bytes()).hexdigest()}"'


def books_with_cover(root: Path) -> list[str]:
    return sorted(file.stem for file in (root / FOLDER).glob("*.webp") if _is_book_id(file.stem))


async def cover_urls(request: Request) -> dict[str, str]:
    """The address of every cover there is, by book."""
    found = await to_thread.run_sync(books_with_cover, settings.LIBRARY_STORAGE_DIR)

    return {book_id: str(request.app.url_path_for("read_cover", book_id=book_id)) for book_id in found}


def _read(file: Path) -> bytes:
    # Only this command needs it: the API does not load an image library.
    from PIL import Image  # noqa: PLC0415

    if not _is_book_id(file.stem):
        raise LoadError(f"{file.name}: not the id of a book")
    try:
        content = file.read_bytes()
        if len(content) > MAX_BYTES:
            raise LoadError(f"{file.name}: larger than {MAX_BYTES:,} bytes")
        with Image.open(BytesIO(content), formats=["WEBP"]) as image:
            image.load()
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise LoadError(f"{file.name}: not a whole WebP picture ({type(error).__name__})") from error

    return content


def load_covers(directory: Path, root: Path) -> dict[str, str]:
    """Store every cover of the directory. Answers ``added``, ``replaced`` or ``unchanged`` for each book.

    Raises:
        LoadError: One of them is not a cover, or there is none. Nothing was stored.
    """
    read = {file.stem: _read(file) for file in sorted(directory.glob("*.webp"))}
    if not read:
        raise LoadError(f"{directory}: no .webp file")

    done = {}
    for book_id, content in read.items():
        target = root / FOLDER / f"{book_id}.webp"
        before = target.read_bytes() if target.is_file() else None
        done[book_id] = "added" if before is None else "unchanged" if before == content else "replaced"
        if before != content:
            write_whole(target, content)

    return done


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Store the covers of books, from a folder of BOOK_ID.webp files.")
    parser.add_argument("directory", type=Path)
    try:
        done = load_covers(parser.parse_args(argv).directory, settings.LIBRARY_STORAGE_DIR)
    except LoadError as error:
        print(error, file=sys.stderr)
        return 1
    for book_id, what in done.items():
        print(f"{book_id}: {what}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
