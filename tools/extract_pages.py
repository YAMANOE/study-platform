"""Stage 1. Render sheets and write one raw JSON per sheet.

python tools/extract_pages.py BOOK.pdf --pages 103-120
"""

import argparse
from pathlib import Path

from _paths import add_work, guard_outside_repo, parse_pages, write_whole
from src.modules.s06_content_prep.extraction import RENDER_DPI, iter_pages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", required=True, help="PDF sheet order, starting at 1, e.g. 103-120 or 3,7,9")
    parser.add_argument("--out", type=Path, dest="work", default=argparse.SUPPRESS, help="old name of --work")
    add_work(parser)
    parser.add_argument("--dpi", type=int, default=RENDER_DPI)
    parser.add_argument("--no-images", action="store_true", help="write the raw JSON only")
    args = parser.parse_args()
    raw_dir = guard_outside_repo(args.work / "raw")
    image_dir = None if args.no_images else guard_outside_repo(args.work / "pages")
    for page in iter_pages(args.pdf, parse_pages(args.pages), image_dir=image_dir, dpi=args.dpi):
        target = raw_dir / f"{page.source_name}-p{page.pdf_page_index:03d}.json"
        write_whole(target, page.model_dump_json(indent=1))
        print(
            f"{target.name}: printed={page.printed_page_number} words={len(page.words)} segments={len(page.segments)}"
            f" drawings={len(page.drawings)} images={len(page.images)}"
            + (f" HIDDEN TEXT left out: {page.hidden_glyphs}" if page.hidden_glyphs else "")
        )


if __name__ == "__main__":
    main()
