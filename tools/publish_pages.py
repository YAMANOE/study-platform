"""Copy a reader's finished pages into the shared folders.

    python tools/publish_pages.py MT12_SE1 41-75 --work readers/MT12_SE1-041-075 [--shared DIR] [--owner NAME] [--replace]

Every page is checked first: raw file, picture, notes, record and overlay are there, the record is valid and is what the notes
give today, and the overlay is not older than the record. If one page fails, nothing is copied. A page belongs to the reader who
published it first (`owners.json` in the shared folder); a page of someone else, or one that was there before anyone was named,
is replaced only with `--replace`. Then the shared overlay index and the report of the checks are put together again from
what is there. One publisher works at a time; the others wait.
"""

import argparse
import fcntl
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from _paths import OUT, SHARED, guard_outside_repo, page_name, parse_pages, write_whole
from make_overlays import write_index
from src.modules.s06_content_prep.annotation import compile_annotation
from src.modules.s06_content_prep.extraction import RawPage
from src.modules.s06_content_prep.page_record import PageRecord

NEEDED = {"raw": ".json", "pages": ".png", "notes": ".txt", "records": ".json", "overlays": ".png"}
SECOND = {"notes_second": ".txt", "records_second": ".json"}
"""The second reading, copied where a page has one."""


def files_of(folder: Path, name: str) -> dict[Path, Path]:
    """Relative path in the shared folder against the reader's file, for the files that are there."""
    paths = {Path(part) / f"{name}{ending}" for part, ending in {**NEEDED, **SECOND}.items()}
    return {p: folder / p for p in sorted(paths) if (folder / p).is_file()}


def problems_of(folder: Path, name: str) -> list[str]:
    missing = [part for part, ending in NEEDED.items() if not (folder / part / f"{name}{ending}").is_file()]
    if missing:
        return [f"no {', '.join(missing)}"]
    try:
        text = (folder / "records" / f"{name}.json").read_text(encoding="utf-8")
        record = PageRecord.model_validate_json(text)
        raw = RawPage.model_validate_json((folder / "raw" / f"{name}.json").read_text(encoding="utf-8"))
        again = compile_annotation((folder / "notes" / f"{name}.txt").read_text(encoding="utf-8"), raw, reader=record.reader)
    except ValidationError as error:
        return [f"not valid: {error.error_count()} errors"]
    except (ValueError, KeyError, IndexError) as error:
        return [f"the notes do not compile: {str(error)[:120]}"]
    problems = []
    if page_name(record.page.source_name, record.page.pdf_page_index) != name:
        problems.append("the record is of another page")
    if again != record:
        problems.append("the record is not what the notes give: compile again")
    if (folder / "overlays" / f"{name}.png").stat().st_mtime < (folder / "records" / f"{name}.json").stat().st_mtime:
        problems.append("the overlay is older than the record: draw it again and look at it")
    return problems


def merge_checks(work: Path, shared: Path, names: list[str]) -> None:
    """Move the reader's results for these pages into the shared report, and drop pages that are no longer there."""
    for part in ("records", "records_second"):
        source, target = work / "checks" / f"{part}.json", shared / "checks" / f"{part}.json"
        if not source.is_file():
            continue
        mine = json.loads(source.read_text(encoding="utf-8"))
        report = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
        report.update({n: mine[n] for n in names if n in mine})
        report = {n: r for n, r in sorted(report.items()) if (shared / part / f"{n}.json").is_file()}
        guard_outside_repo(target.parent)
        write_whole(target, json.dumps(report, ensure_ascii=False, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("book")
    parser.add_argument("pages")
    parser.add_argument("--work", type=Path, default=OUT, metavar="DIR", help="the reader's folder (default: BOOKS_OUT)")
    parser.add_argument("--shared", type=Path, default=SHARED, metavar="DIR", help=f"default: {SHARED}")
    parser.add_argument("--owner", help="name under which the pages are published (default: name of the reader's folder)")
    parser.add_argument("--replace", action="store_true", help="replace pages of another owner too")
    args = parser.parse_args()
    work, shared = args.work.resolve(), guard_outside_repo(args.shared)
    if work == shared:
        sys.exit("the reader's folder and the shared folder are the same: give --work")
    owner = args.owner or work.name
    names = [page_name(args.book, n) for n in parse_pages(args.pages)]
    refused = [f"{name}: {problem}" for name in names for problem in problems_of(work, name)]

    with (shared / ".publish.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        register = shared / "owners.json"
        owners: dict[str, str] = json.loads(register.read_text(encoding="utf-8")) if register.is_file() else {}
        plan: dict[Path, bytes] = {}
        changed = []
        for name in names:
            mine = {path: file.read_bytes() for path, file in files_of(work, name).items()}
            there = set(files_of(shared, name))
            new = {p: data for p, data in mine.items() if p not in there or (shared / p).read_bytes() != data}
            belongs = owners.get(name)
            if there and new and belongs != owner and not args.replace:
                whose = f"belongs to {belongs}" if belongs else "was there before pages had owners"
                refused.append(f"{name}: {whose}; --replace to overwrite it")
            if new:
                changed.append(name)
                plan.update(new)
                owners[name] = owner
            else:
                owners.setdefault(name, owner)
        if refused:
            print("\n".join(refused))
            sys.exit(f"nothing was copied: {len(refused)} problems")
        for path, data in plan.items():
            guard_outside_repo((shared / path).parent)
            write_whole(shared / path, data)
        write_whole(register, json.dumps(dict(sorted(owners.items())), ensure_ascii=False, indent=1))
        merge_checks(work, shared, names)
        if (shared / "overlays").is_dir():
            write_index(shared / "overlays")
    print(f"{len(names)} pages of {owner}: {len(changed)} new or changed, {len(names) - len(changed)} already the same")


if __name__ == "__main__":
    main()
