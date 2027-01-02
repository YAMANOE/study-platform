"""First pass over a whole book file, the same for every book: clean pictures, raw pages and a report of what came in.

    python tools/intake_book.py BOOK.pdf [--work DIR] [--again]

For every sheet it writes the picture (the ministry's draft stamp left out) and the raw page, then `intake.json` with what
a person should know before the book is read: sheets, the stamp, printed page numbers, hidden text, sheets with no text
to read, and the book's entry as its file name gives it (BOOK = subject, grade, kind, semester, e.g. PH12_SE1). A sheet
that is already there is not done again without --again. The book file is never changed. Reading the pages into records
is the next stage (see README, stage 2).
"""

import argparse
import json
import re
from pathlib import Path
from typing import Any

from _paths import OUT, guard_outside_repo, page_name, write_whole
from src.modules.s06_content_prep.extraction import RawPage, file_sha256, iter_pages

SUBJECTS = {
    "AR": "اللغة العربية",
    "BI": "العلوم الحياتية",
    "CH": "الكيمياء",
    "ES": "علوم الأرض والبيئة",
    "IS": "التربية الإسلامية",
    "JH": "تاريخ الأردن",
    "MT": "الرياضيات",
    "PH": "الفيزياء",
}
KINDS = {"SE": "student_book", "WB": "workbook", "AB": "workbook"}


def entry_from_name(book: str, sheets: int, sha: str) -> dict[str, Any]:
    """The book's line for the book list, as far as the file name says it. ``None`` where a person must fill it in."""
    named = re.fullmatch(r"([A-Z]{2})(\d{2})_([A-Z]{2})(\d)", book)
    subject, grade, kind, semester = named.groups() if named else (None, None, None, None)
    return {
        "id": book,
        "title": SUBJECTS.get(subject or ""),
        "kind": KINDS.get(kind or ""),
        "grade": int(grade) if grade else None,
        "semester": int(semester) if semester else None,
        "page_count": sheets,
        "source_file_hash": sha,
    }


def _ranges(numbers: list[int]) -> str:
    spans: list[list[int]] = []
    for n in sorted(numbers):
        if spans and spans[-1][1] == n - 1:
            spans[-1][1] = n
        else:
            spans.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in spans)


def intake(pdf: Path, work: Path, *, again: bool = False) -> dict[str, Any]:
    import pypdfium2  # noqa: PLC0415

    book = pdf.stem
    raw_dir, image_dir = guard_outside_repo(work / "raw"), guard_outside_repo(work / "pages")
    document = pypdfium2.PdfDocument(str(pdf))
    sheets = len(document)
    document.close()

    def done(n: int) -> bool:
        return (raw_dir / f"{page_name(book, n)}.json").is_file() and (image_dir / f"{page_name(book, n)}.png").is_file()

    todo = [n for n in range(1, sheets + 1) if again or not done(n)]
    for page in iter_pages(pdf, todo, image_dir=image_dir):
        write_whole(raw_dir / f"{page_name(book, page.pdf_page_index)}.json", page.model_dump_json(indent=1))
    pages = [
        RawPage.model_validate_json((raw_dir / f"{page_name(book, n)}.json").read_text("utf-8")) for n in range(1, sheets + 1)
    ]
    stamps = sorted({p.watermark for p in pages if p.watermark})
    entry = entry_from_name(book, sheets, file_sha256(pdf))
    report: dict[str, Any] = {
        "book": entry,
        "to_fill_in": [key for key, value in entry.items() if value is None],
        "sheets": sheets,
        "drawn_now": len(todo),
        "stamp": {"sheets": sum(1 for p in pages if p.watermark), "wordings": stamps, "left_out_of_pictures": True},
        "no_printed_number": _ranges([p.pdf_page_index for p in pages if p.printed_page_number is None]),
        "hidden_text": _ranges([p.pdf_page_index for p in pages if p.hidden_glyphs]),
        "no_text": _ranges([p.pdf_page_index for p in pages if not p.words]),
        "next": "read the pages into records (tools/README.md, stage 2), then check, publish and load",
    }
    write_whole(guard_outside_repo(work) / "intake.json", json.dumps(report, ensure_ascii=False, indent=1))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--work", type=Path, metavar="DIR", help="default: BOOKS_OUT/intake/BOOK")
    parser.add_argument("--again", action="store_true", help="do every sheet again")
    args = parser.parse_args()
    work = args.work or OUT / "intake" / args.pdf.stem
    report = intake(args.pdf, work, again=args.again)
    stamp = report["stamp"]
    print(f"{args.pdf.stem}: {report['sheets']} sheets, {report['drawn_now']} done now, in {work}")
    print(f"  stamp on {stamp['sheets']} sheets {stamp['wordings'] or ''}: left out of the pictures")
    for key, label in (("no_printed_number", "no printed number"), ("hidden_text", "hidden text"), ("no_text", "no text")):
        if report[key]:
            print(f"  {label}: sheets {report[key]}")
    if report["to_fill_in"]:
        print(f"  the file name does not give: {', '.join(report['to_fill_in'])}")
    print(f"  next: {report['next']}")


if __name__ == "__main__":
    main()
