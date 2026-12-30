"""Draw the page pictures of a book again, without the ministry's draft stamp.

    python tools/redraw_pictures.py BOOK.pdf [--pages 103-120] [--work DIR] [--keep-stamp]

Without --pages, the sheets whose picture is already in the working folder are drawn again. Only the pictures are
written; raw files, notes and records stay as they are (the stamp was never in their words). The book file is not
changed.
"""

import argparse
import re
from pathlib import Path

from _paths import add_work, guard_outside_repo, page_name, parse_pages
from src.modules.s06_content_prep.extraction import RENDER_DPI, render_pages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", help="PDF sheet order from 1, e.g. 103-120 or 3,7,9 (default: pictures already there)")
    add_work(parser)
    parser.add_argument("--dpi", type=int, default=RENDER_DPI)
    parser.add_argument("--keep-stamp", action="store_true", help="draw the page as the file holds it")
    args = parser.parse_args()
    book = args.pdf.stem
    image_dir = guard_outside_repo(args.work / "pages")
    if args.pages:
        numbers = parse_pages(args.pages)
    else:
        found = (re.fullmatch(rf"{re.escape(book)}-p(\d+)\.png", p.name) for p in image_dir.iterdir())
        numbers = sorted(int(m.group(1)) for m in found if m)
    if not numbers:
        raise SystemExit(f"no pictures of {book} in {image_dir}: name the sheets with --pages")
    done = list(
        render_pages(
            args.pdf, numbers, lambda n: image_dir / f"{page_name(book, n)}.png", dpi=args.dpi, keep_stamp=args.keep_stamp
        )
    )
    without = [n for n, dropped in done if not dropped]
    print(f"{book}: {len(done)} pictures drawn, stamp left out on {len(done) - len(without)}")
    if without and len(without) < len(done):
        print(f"  no stamp found on sheets: {', '.join(map(str, without))}")


if __name__ == "__main__":
    main()
