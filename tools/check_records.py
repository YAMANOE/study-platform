"""Stage 3. Measured checks of page records. Prints numbers; writes the details as JSON outside the repository.

    python tools/check_records.py [--work DIR] [--records records] [--only MT12_SE1:103-120] [--show]

With ``--only`` the report file keeps what it holds about other pages.
"""

import argparse
import json
from collections import Counter

from PIL import Image
from pydantic import ValidationError

from _paths import add_work, chosen_files, guard_outside_repo, write_whole
from src.modules.s06_content_prep import checks, subject_checks
from src.modules.s06_content_prep.extraction import RawPage
from src.modules.s06_content_prep.page_record import PageRecord


def percent(part: float, whole: float) -> str:
    return f"{part}/{whole} ({100 * part / whole:.1f}%)" if whole else "none"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", default="records")
    parser.add_argument("--only", default="", help="BOOK or BOOK:PAGES")
    parser.add_argument("--alike", type=float, default=0.3, help="report parts whose boxes agree at least this much (IoU)")
    parser.add_argument("--show", action="store_true", help="print each mismatch")
    add_work(parser)
    args = parser.parse_args()
    files = chosen_files(args.work / args.records, args.only)
    invalid: list[str] = []
    types: Counter[str] = Counter()
    positions: Counter[str] = Counter()
    unresolved: list[str] = []
    report: dict[str, object] = {}
    maths = symbol_bad = raised_bad = arabic = arabic_bad = letters = symbols = wrong_symbols = 0
    low: list[str] = []
    overlaps: list[float] = []
    foreign_count = 0
    word_total = ink_total = 0.0
    unknown: list[str] = []
    broken: list[str] = []
    dates: list[subject_checks.DatePair] = []
    terms: list[str] = []
    crowded: list[str] = []
    overlapping = 0
    hidden: list[str] = []
    dangling: list[str] = []
    records: dict[str, PageRecord] = {}
    for file in files:
        try:
            records[file.stem] = PageRecord.model_validate_json(file.read_text(encoding="utf-8"))
        except ValidationError as error:
            invalid.append(f"{file.stem}: {error.error_count()} errors")
    ids = {e.id for r in records.values() for e in r.elements}
    for name, record in records.items():
        raw = RawPage.model_validate_json((args.work / "raw" / f"{name}.json").read_text(encoding="utf-8"))
        types.update(e.type for e in record.elements)
        positions.update(e.position_source for e in record.elements)
        unresolved += [e.id for e in record.elements if e.unresolved]
        cover = checks.coverage(record, raw)
        word_total += cover.words
        ink, missed_ink = checks.ink_coverage(record, Image.open(args.work / "pages" / f"{name}.png"))
        ink_total += ink
        if cover.words < 0.95 or ink < 0.95:
            low.append(f"{name} words {cover.words:.0%} ink {ink:.0%}")
        math = checks.check_maths(record, raw)
        maths += len(math)
        symbols += sum(m.latex_symbols for m in math)
        wrong_symbols += sum(sum(m.missing.values()) + sum(m.extra.values()) for m in math)
        bad = [m for m in math if not m.symbols_agree]
        high = [m for m in math if m.symbols_agree and m.raised_differs]
        symbol_bad += len(bad)
        raised_bad += len(high)
        words = checks.check_arabic(record, raw)
        arabic += len(words)
        letters += sum(w.letters for w in words)
        odd = [w for w in words if w.missing_words or w.extra_words]
        arabic_bad += len(odd)
        overlap = checks.anchor_overlap(record, raw)
        overlaps += overlap.values()
        foreign = checks.foreign_words(record, raw)
        foreign_count += len(foreign)
        latex = checks.check_latex(record)
        unknown += [f"{p.element_id}: unknown command {' '.join(p.unknown_commands)}" for p in latex if p.unknown_commands]
        broken += [f"{p.element_id}: {'; '.join(p.broken)}" for p in latex if p.broken]
        pairs = subject_checks.check_dates(record)
        dates += pairs
        kept = subject_checks.check_terms(record, raw)
        terms += [f"{t.element_id or name}: {t.problem}" for t in kept]
        shared = subject_checks.part_overlaps(record)
        overlapping += len(shared)
        close = [o for o in shared if o.alike >= args.alike]
        crowded += [
            f"{o.first} and {o.second.rpartition('/')[2]}: {o.alike:.0%} alike, {o.of_smaller:.0%} of the smaller"
            for o in close
        ]
        if raw.hidden_glyphs:
            hidden.append(f"{name} {raw.hidden_glyphs}")
        for relation in record.relations:
            other = relation.target.split("/")[0] + "-" + relation.target.split("/")[1]
            if other in records and relation.target not in ids:
                dangling.append(f"{relation.source} -> {relation.target}")
        report[name] = {
            "coverage": {**cover.model_dump(), "ink": ink, "uncovered_ink_cells": missed_ink},
            "maths_mismatches": [m.model_dump() for m in bad],
            "height_mismatches": [m.model_dump() for m in high],
            "arabic_mismatches": [w.model_dump() for w in odd],
            "foreign_words": foreign,
            "latex": [p.model_dump() for p in latex],
            "date_pairs": [{**p.model_dump(), "agrees": p.agrees} for p in pairs],
            "terms": [t.model_dump() for t in kept],
            "part_overlaps": [o.model_dump() for o in shared],
            "hidden_glyphs": raw.hidden_glyphs,
        }
        if args.show:
            for m in bad + high:
                print(f"  maths {m.element_id} missing={m.missing} extra={m.extra} raised={m.raised_differs}")
            for w in odd:
                print(f"  arabic {w.element_id} layer-only={w.missing_words} written-only={w.extra_words}")
            for key, value in foreign.items():
                print(f"  foreign {key}: {len(value)} {' '.join(value[:6])}")
            if cover.uncovered_words:
                print(f"  uncovered {name}: {' '.join(cover.uncovered_words[:12])}")
    total = sum(types.values())
    print(f"records: {percent(len(records), len(files))} valid {invalid}")
    print(f"elements: {total} {dict(types.most_common())}")
    print(f"position source: {dict(positions.most_common())}")
    pages = max(1, len(records))
    print(
        f"mean share of text-layer words covered: {100 * word_total / pages:.2f}%, of dark ink {100 * ink_total / pages:.2f}%"
    )
    print(f"pages under 95%: {low}")
    print(f"anchored elements: {len(overlaps)}; overlap with own words under 99%: {sum(o < 0.99 for o in overlaps)}")
    print(f"elements whose box also holds words of an unrelated element: {foreign_count}")
    print(f"elements with maths: {maths}; symbols differ: {percent(symbol_bad, maths)}; only heights differ: {raised_bad}")
    print(f"maths symbols: {symbols}; differing symbols: {wrong_symbols}")
    print(f"elements with Arabic: {arabic}, {letters} letters; words differ from the text layer: {percent(arabic_bad, arabic)}")
    print(f"relations to a missing element on a page that was read: {dangling}")
    print(f"unresolved: {unresolved}")
    print(f"elements with an unknown LaTeX command: {len(unknown)}; with maths that does not close: {len(broken)}")
    print(f"Hijri and Gregorian years printed together: {len(dates)}; that do not overlap: {sum(not d.agrees for d in dates)}")
    print(f"terms and Latin words to look at: {len(terms)}")
    print(f"pairs of figure parts that overlap: {overlapping}; so alike that a finger cannot choose: {len(crowded)}")
    print(f"pages with hidden text, left out by the extractor: {len(hidden)}")
    for line in [*unknown, *broken]:
        print(f"  latex {line}")
    for pair in dates:
        if not pair.agrees:
            print(f"  date {pair.element_id}: {pair.printed}: {pair.hijri} AH is {pair.possible[0]}-{pair.possible[1]}")
    if args.show:
        for kind, lines in (("term", terms), ("overlap", crowded), ("hidden", hidden)):
            for line in lines:
                print(f"  {kind} {line}")
    file = guard_outside_repo(args.work / "checks") / f"{args.records}.json"
    if args.only and file.exists():
        report = {**json.loads(file.read_text(encoding="utf-8")), **report}
    write_whole(file, json.dumps(dict(sorted(report.items())), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
