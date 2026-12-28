"""Show a raw page as a compact list, the way a reader needs it to anchor elements.

python tools/list_segments.py MT12_SE1 104
"""

import sys

from _paths import OUT, parse_pages

from src.modules.s06_content_prep.extraction import RawPage


def main() -> None:
    for number in parse_pages(sys.argv[2]):
        page = RawPage.model_validate_json((OUT / "raw" / f"{sys.argv[1]}-p{number:03d}.json").read_text(encoding="utf-8"))
        print(f"== {page.source_name} p{number} printed={page.printed_page_number}")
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
            if "--objects" in sys.argv:
                for n, o in enumerate(d.objects):
                    a = [round(v * 1000) for v in o.bbox]
                    print(f"  D{d.index}.{n} {o.kind} {a[0]},{a[1]},{a[2]},{a[3]}")


if __name__ == "__main__":
    main()
