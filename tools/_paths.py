"""Make the backend's S06 module importable from the command-line tools and name the output folders."""

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend"))

OUT = Path(os.environ.get("BOOKS_OUT", "/home/claude/work/books/out"))


def guard_outside_repo(path: Path) -> Path:
    """Nothing derived from a book may be written into the repository."""
    resolved = path.resolve()
    if resolved == REPO or REPO in resolved.parents:
        raise SystemExit(f"refusing to write book-derived output inside the repository: {resolved}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def parse_pages(spec: str) -> list[int]:
    pages: list[int] = []
    for part in spec.split(","):
        start, _, end = part.partition("-")
        pages.extend(range(int(start), int(end or start) + 1))
    return pages
