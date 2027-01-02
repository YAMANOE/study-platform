"""Draw element boxes on the page images, and write one HTML index of them.

python tools/make_overlays.py MT12_SE1 103-120
"""

import argparse
import html
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from _paths import add_work, guard_outside_repo, page_name, parse_pages, write_whole
from src.modules.s06_content_prep.page_record import PageRecord

COLORS = {
    "heading": (120, 60, 170),
    "paragraph": (110, 110, 110),
    "definition_law": (200, 140, 0),
    "equation": (0, 130, 130),
    "table": (140, 90, 40),
    "figure": (0, 150, 60),
    "figure_part": (0, 200, 90),
    "example": (20, 60, 200),
    "solution_step": (0, 150, 230),
    "practice": (200, 0, 90),
    "question": (230, 70, 0),
    "option": (230, 150, 90),
}
ESTIMATED = (255, 0, 200)
"""Boxes judged by eye have a colour of their own: they are the ones to look at first."""


def draw(record: PageRecord, image: Image.Image) -> Image.Image:
    canvas = image.convert("RGB")
    pen = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=13)
    width, height = canvas.size
    for element in sorted(record.elements, key=lambda e: -(e.bbox[2] - e.bbox[0]) * (e.bbox[3] - e.bbox[1])):
        container = any(e.parent_id == element.id for e in record.elements)
        pad = 4 if container else 1
        x0, y0, x1, y1 = element.bbox
        box = (x0 * width - pad, y0 * height - pad, x1 * width + pad, y1 * height + pad)
        by_eye = element.position_source == "estimated"
        color = ESTIMATED if by_eye else COLORS[element.type]
        pen.rectangle(box, outline=color, width=3 if container else 2)
        reason = getattr(element, "reason_bbox", None)
        if reason:
            pen.rectangle(
                (reason[0] * width, reason[1] * height, reason[2] * width, reason[3] * height), outline=color, width=1
            )
        label = element.id.rsplit("/", 1)[1] + ("~" if by_eye else "") + (" x" if element.shown_as_wrong else "")
        left = pen.textlength(label, font=font)
        spot = (max(0, box[0] - left - 3), box[1])
        pen.rectangle((spot[0] - 1, spot[1], spot[0] + left + 1, spot[1] + 15), fill=(255, 255, 255))
        pen.text(spot, label, fill=color, font=font)
    return canvas


def write_index(folder: Path) -> None:
    """One page that shows every overlay of the folder."""
    legend = " ".join(f'<span style="color:rgb{c}">&#9632; {t}</span>' for t, c in COLORS.items())
    pictures = sorted(folder.glob("*.png"))
    items = "\n".join(
        f'<figure id="{p.stem}"><figcaption>{html.escape(p.stem)}</figcaption><img loading="lazy" src="{p.name}"></figure>'
        for p in pictures
    )
    links = " ".join(f'<a href="#{p.stem}">{p.stem}</a>' for p in pictures)
    write_whole(
        folder / "index.html",
        "<!doctype html><meta charset=utf-8><title>Overlays</title>"
        "<style>body{font:14px sans-serif;margin:16px}img{max-width:100%;border:1px solid #ccc}nav{line-height:1.8}</style>"
        f'<p>{legend}. <span style="color:rgb{ESTIMATED}">&#9632; judged by eye, any type (~ after the id)</span>. '
        f"An x after the id: the book prints it as wrong.</p><nav>{links}</nav>{items}",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("book")
    parser.add_argument("pages")
    parser.add_argument("--records", default="records")
    parser.add_argument("--overlays", default="overlays")
    add_work(parser)
    args = parser.parse_args()
    folder = guard_outside_repo(args.work / args.overlays)
    for number in parse_pages(args.pages):
        name = page_name(args.book, number)
        record = PageRecord.model_validate_json((args.work / args.records / f"{name}.json").read_text(encoding="utf-8"))
        draw(record, Image.open(args.work / "pages" / f"{name}.png")).save(folder / f"{name}.png")
    write_index(folder)


if __name__ == "__main__":
    main()
