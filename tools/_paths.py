"""Make the backend's S06 module importable from the command-line tools and name the output folders."""

import argparse
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend"))

SHARED = Path("/home/claude/work/books/out")
"""Where the finished pages of every reader come together."""
OUT = Path(os.environ.get("BOOKS_OUT", SHARED))


def add_work(parser: argparse.ArgumentParser) -> None:
    """The folder a tool reads from and writes to, so that readers can work side by side."""
    parser.add_argument(
        "--work",
        type=Path,
        default=OUT,
        metavar="DIR",
        help=f"working folder (default: BOOKS_OUT, or {SHARED}); one per reader",
    )


def guard_outside_repo(path: Path) -> Path:
    """Nothing derived from a book may be written into the repository: not into this checkout, where a folder may be a link to
    another place, and not into any other checkout of it on this machine, which such a link may lead to."""
    resolved, named = path.resolve(), Path(os.path.abspath(path))  # noqa: PTH100  (``absolute`` would keep «..»)
    inside = {*resolved.parents, resolved, *named.parents, named}
    if REPO in inside or any((folder / "tools" / Path(__file__).name).is_file() for folder in inside):
        raise SystemExit(f"refusing to write book-derived output inside the repository: {named}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def write_whole(path: Path, content: str | bytes) -> None:
    """Replace a file in one step, so that another process never reads half of it."""
    data = content.encode("utf-8") if isinstance(content, str) else content
    beside = path.with_name(f".{path.name}.{os.getpid()}")
    beside.write_bytes(data)
    beside.replace(path)


def parse_pages(spec: str) -> list[int]:
    pages: list[int] = []
    for part in spec.split(","):
        start, _, end = part.partition("-")
        pages.extend(range(int(start), int(end or start) + 1))
    return pages


def page_name(book: str, number: int) -> str:
    return f"{book}-p{number:03d}"


def chosen_files(folder: Path, only: str) -> list[Path]:
    """Record files of a folder; ``only`` is BOOK or BOOK:PAGES, and empty means all."""
    files = sorted(folder.glob("*.json"))
    if not only:
        return files
    book, separator, pages = only.partition(":")
    if not separator:
        return [f for f in files if f.stem.rpartition("-p")[0] == book]
    names = {page_name(book, n) for n in parse_pages(pages)}
    return [f for f in files if f.stem in names]
