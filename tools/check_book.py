"""Check that the page records of a whole book fit together. Records are only read.

    python tools/check_book.py [BOOK ...] [--work DIR] [--records records] [--pages 198]

Every page once; printed numbers in order; units and lessons declared alike on every page of their range; what continues on the
next page is there, and was announced; question numbers without a gap or a repeat; ids unique. The number of sheets comes from
`book-meta.json` in the working folder (or in the shared one) unless `--pages` gives it. Exit code 1 when there are findings.
"""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from _paths import SHARED, add_work, chosen_files, guard_outside_repo, write_whole
from src.modules.s06_content_prep.book_checks import Finding, check_book
from src.modules.s06_content_prep.page_record import PageRecord


def page_counts(work: Path) -> dict[str, int]:
    for folder in (work, SHARED):
        file = folder / "book-meta.json"
        if file.is_file():
            return {b["id"]: b["page_count"] for b in json.loads(file.read_text(encoding="utf-8"))}
    return {}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("books", nargs="*", help="default: every book that has records")
    parser.add_argument("--records", default="records")
    parser.add_argument("--pages", type=int, help="number of sheets of the book")
    add_work(parser)
    args = parser.parse_args()
    folder = args.work / args.records
    books = args.books or sorted({f.stem.rpartition("-p")[0] for f in folder.glob("*.json")})
    counts = page_counts(args.work)
    report: dict[str, list[dict[str, object]]] = {}
    for book in books:
        records, findings = [], []
        for file in chosen_files(folder, book):
            try:
                record = PageRecord.model_validate_json(file.read_text(encoding="utf-8"))
            except ValidationError as error:
                findings.append(Finding(check="not valid", page=None, detail=f"{file.stem}: {error.error_count()} errors"))
                continue
            if f"{record.page.source_name}-p{record.page.pdf_page_index:03d}" != file.stem:
                findings.append(Finding(check="file name", page=record.page.pdf_page_index, detail=f"in {file.name}"))
            records.append(record)
        findings += check_book(records, args.pages or counts.get(book))
        print(f"{book}: {len(records)} pages, {len(findings)} findings")
        for found in findings:
            where = f"page {found.page}: " if found.page is not None else ""
            print(f"  {found.check}: {where}{found.detail}")
        report[book] = [f.model_dump() for f in findings]
    target = guard_outside_repo(args.work / "checks")
    write_whole(target / "book.json", json.dumps(report, ensure_ascii=False, indent=1))
    sys.exit(1 if any(report.values()) else 0)


if __name__ == "__main__":
    main()
