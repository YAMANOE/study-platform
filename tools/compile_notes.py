"""Stage 2, notes variant. Turn a reader's notes into validated page records.

python tools/compile_notes.py MT12_SE1 103-120
"""

import argparse
import sys

from _paths import add_work, guard_outside_repo, page_name, parse_pages, write_whole
from src.modules.s06_content_prep.annotation import compile_annotation
from src.modules.s06_content_prep.extraction import RawPage


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("book")
    parser.add_argument("pages")
    parser.add_argument("--notes", default="notes", help="folder of notes under the output folder")
    parser.add_argument("--records", default="records")
    parser.add_argument("--reader", default="claude-opus-5-6, reading 1")
    add_work(parser)
    args = parser.parse_args()
    target_dir = guard_outside_repo(args.work / args.records)
    failed = 0
    for number in parse_pages(args.pages):
        name = page_name(args.book, number)
        raw = RawPage.model_validate_json((args.work / "raw" / f"{name}.json").read_text(encoding="utf-8"))
        try:
            notes = (args.work / args.notes / f"{name}.txt").read_text(encoding="utf-8")
            record = compile_annotation(notes, raw, reader=args.reader)
        except (ValueError, KeyError, IndexError, OSError) as error:
            failed += 1
            print(f"{name}: FAILED {type(error).__name__}: {str(error)[:700]}")
            continue
        write_whole(target_dir / f"{name}.json", record.model_dump_json(indent=1))
        covered = {w for e in record.elements for w in e.anchor_words}
        missing = [
            s.index
            for s in raw.segments
            if not covered.issuperset(s.word_indices) and raw.printed_page_number_word not in s.word_indices
        ]
        print(f"{name}: {len(record.elements)} elements, {len(record.relations)} relations; lines not used: {missing}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
