"""Write synthetic-layouts.json: where each page of the made-up book opens, as the real backend works it out.

    cd backend && uv run python ../web/tests/make-layouts.py

Run it again when a page of synthetic-book.mjs changes, or the rules of ``s06_content_prep/page_layout.py``.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TARGET = HERE / "synthetic-layouts.json"
sys.path.insert(0, str(HERE.parents[1] / "backend"))

from src.modules.s06_content_prep.page_layout import lay_out  # noqa: E402

DUMP = """
import { writeFileSync } from "node:fs"
const { lessons, preparedPages, bookPage, pageImage } = await import(process.argv[1])
for (const book of Object.keys(lessons))
  for (const { page } of preparedPages(book)) {
    const { elements } = bookPage(book, page)
    writeFileSync(`${process.argv[2]}/${book}-${page}.json`, JSON.stringify({ elements }))
    writeFileSync(`${process.argv[2]}/${book}-${page}.png`, pageImage(book, page))
  }
"""


def main() -> None:
    if not TARGET.exists():
        TARGET.write_text("{}")
    layouts = {}
    with tempfile.TemporaryDirectory() as folder:
        book = (HERE / "synthetic-book.mjs").as_uri()
        subprocess.run(["node", "--input-type=module", "-e", DUMP, book, folder], check=True)
        for record in sorted(Path(folder).glob("*.json")):
            with Image.open(record.with_suffix(".png")) as image:
                pixels = np.asarray(image.convert("RGB"))
            name, _, page = record.stem.rpartition("-")
            layouts[f"{name}/{page}"] = lay_out(pixels, json.loads(record.read_text()))
    TARGET.write_text(json.dumps(layouts, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(layouts)} pages")


if __name__ == "__main__":
    main()
