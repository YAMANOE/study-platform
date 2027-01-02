"""Show a raw page as a compact list, the way a reader needs it to anchor elements.

python tools/list_segments.py MT12_SE1 104
"""

import argparse

from _paths import add_work, page_name, parse_pages
from src.modules.s06_content_prep.extraction import RawPage


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("book")
    parser.add_argument("pages")
    parser.add_argument("--objects", action="store_true", help="list the single objects of each drawing")
    add_work(parser)
    args = parser.parse_args()
    for number in parse_pages(args.pages):
        file = args.work / "raw" / f"{page_name(args.book, number)}.json"
        page = RawPage.model_validate_json(file.read_text(encoding="utf-8"))
        hidden = f" hidden glyphs left out: {page.hidden_glyphs}" if page.hidden_glyphs else ""
        print(f"== {page.source_name} p{number} printed={page.printed_page_number}{hidden}")
        for s in page.segments:
            x0, y0, x1, y1 = (round(v * 1000) for v in s.bbox)
            print(f"{s.index}|{x0},{y0},{x1},{y1}|{s.text}")
        for d in page.drawings:
            if d.furniture:
                continue
            x0, y0, x1, y1 = (round(v * 1000) for v in d.bbox)
            if (x1 - x0) * (y1 - y0) < 60 and sum(d.kinds.values()) < 3:
                continue
            print(f"D{d.index}|{x0},{y0},{x1},{y1}|" + " ".join(f"{k}{v}" for k, v in d.kinds.items()))
            if args.objects:
                for n, o in enumerate(d.objects):
                    a = [round(v * 1000) for v in o.bbox]
                    print(f"  D{d.index}.{n} {o.kind} {a[0]},{a[1]},{a[2]},{a[3]}")


if __name__ == "__main__":
    main()
