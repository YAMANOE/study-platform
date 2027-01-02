"""A made-up book of three prepared pages and blank images. Nothing here comes from a real book."""

import json
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.config.settings import settings
from src.modules.s05_library.load import LoadReport, load
from src.modules.s07_quality.protected_wording import GLOSSARY_FILE, PAGE_FILE, RUN_FILES, VERSE_ONLY_FILE, WINDOW_FILES

BOOK = "TEST_SE1"
SOURCE_HASH = "a" * 64
META = {
    "id": BOOK,
    "title": "كتاب تجريبي",
    "kind": "student_book",
    "grade": 12,
    "semester": 1,
    "page_count": 40,
    "source_file_hash": SOURCE_HASH,
}


def png(width: int = 6, height: int = 8, shade: int = 255) -> bytes:
    """A blank grey page."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    rows = (b"\0" + bytes([shade]) * width) * height
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def record(page: int, *, text: str = "نص الفقرة", last: int = 12) -> dict[str, Any]:
    """A page with a paragraph, an example with one step and a question, and a figure with two parts."""
    prefix = f"{BOOK}/p{page:03d}"
    working = {"position_source": "text_layer", "anchor_words": [1, 2], "text_layer": "SECRET LAYER"}

    def element(order: int, key: str, kind: str, **more: Any) -> dict[str, Any]:
        return {
            "id": f"{prefix}/{key}",
            "type": kind,
            "reading_order": order,
            "bbox": [0.1, 0.1 * order + 0.01, 0.9, 0.1 * order + 0.09],
            **working,
            **more,
        }

    return {
        "reader": "SECRET READER",
        "page": {
            "source_name": BOOK,
            "file_version": SOURCE_HASH,
            "pdf_page_index": page,
            "printed_page_number": str(page - 2),
            "orientation": "portrait",
        },
        "sections": [
            {"kind": "unit", "number": "1", "name": "وحدة"},
            {"kind": "lesson", "number": "2", "name": "درس", "parent": "1", "starts_on_page": 10, "ends_on_page": last},
        ],
        # Out of reading order on purpose.
        "elements": [
            element(1, "ex1", "example", printed_label="مثال 1", text="جد الناتج", result="$4$"),
            element(0, "p1", "paragraph", text=text, unresolved="SECRET NOTE"),
            element(2, "ex1.s1", "solution_step", parent_id=f"{prefix}/ex1", step_number=1, text="$2+2=4$", reason="بالجمع"),
            element(3, "q1", "question", number="7", text="كم؟"),
            element(4, "f1", "figure", figure_kind="graph"),
            element(5, "f1.a", "figure_part", parent_id=f"{prefix}/f1", part_kind="label", text="$A$"),
            element(6, "f1.x", "figure_part", parent_id=f"{prefix}/f1", part_kind="axis", text="1 2 3"),
            element(7, "e1", "equation", latex="y=x", text="$y=x$", source_lines=[991]),
        ],
        "relations": [
            {"type": "solution_step_of", "source": f"{prefix}/ex1.s1", "target": f"{prefix}/ex1"},
            {"type": "part_of_figure", "source": f"{prefix}/f1.a", "target": f"{prefix}/f1"},
            {"type": "part_of_figure", "source": f"{prefix}/f1.x", "target": f"{prefix}/f1"},
        ],
    }


def no_digests(directory: Path) -> Path:
    """The files of digests, all of them empty."""
    for name in (*RUN_FILES, *WINDOW_FILES, PAGE_FILE, GLOSSARY_FILE, VERSE_ONLY_FILE):
        (directory / name).write_bytes(b"")
    return directory


class Shelf:
    """The three things the loader is given, on disk, and the storage it fills."""

    def __init__(self, root: Path) -> None:
        self.records, self.pages, self.storage = root / "records", root / "pages", root / "storage"
        self.book_meta = root / "books.json"
        self.digests = root / "digests"
        self.digests.mkdir()
        no_digests(self.digests)
        self.records.mkdir()
        self.pages.mkdir()
        self.describe()
        for page in (10, 11, 12):
            self.put(page)

    def describe(self, **changes: Any) -> None:
        self.book_meta.write_text(json.dumps([{**META, **changes}]))

    def put(self, page: int, content: dict[str, Any] | None = None, image: bytes | None = None) -> None:
        name = f"{BOOK}-p{page:03d}"
        (self.records / f"{name}.json").write_text(json.dumps(content or record(page)))
        (self.pages / f"{name}.png").write_bytes(image or png(shade=page))

    async def load(self, db: AsyncSession, **more: Path | None) -> LoadReport:
        return await load(
            db,
            records=self.records,
            pages=self.pages,
            book_meta=self.book_meta,
            storage=self.storage,
            **{"scripture_digests": self.digests, **more},
        )


@pytest.fixture
def shelf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Shelf:
    shelf = Shelf(tmp_path)
    monkeypatch.setattr(settings, "LIBRARY_STORAGE_DIR", shelf.storage)

    return shelf
