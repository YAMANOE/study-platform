"""Follow the solved examples of the records line by line and check them by computation.

    python tools/check_answers.py [--work DIR] [--records records] [--only MT12_SE1:121-150] [--show] [--cases CASES.json]

Each line gets one of three answers. `holds`: the relation is true of what the statement gives. `does not hold`: it is not, so
look at the page; either the reading or the book is wrong. `cannot check`: with the reason, such as a sentence without a
relation, or a formula that the statement does not give. Quantities are compared with their units, and a unit that could not
be compared never gives `holds`. Long divisions, tables of values, and notes that say where two graphs
meet are checked too. The details go to `checks/answers.json`.

`--cases` is a list of {"id", "expected", "expression"}: `expected` is LaTeX that must stand in the record's `result` or text,
and `expression` is the same quantity worked out in sympy by hand from the statement.
"""

import argparse
import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from _paths import add_work, chosen_files, guard_outside_repo, write_whole
from src.modules.s06_content_prep.maths_value import parse_maths, same_value
from src.modules.s06_content_prep.page_record import PageRecord
from src.modules.s06_content_prep.worked_pages import (
    Worked,
    check_intersections,
    check_solutions,
    check_value_tables,
    functions_of,
    solutions,
)
from src.modules.s06_content_prep.worked_solution import LineResult, Verdict


def groups_of(records: list[PageRecord]) -> list[list[Worked]]:
    """Parts of one example are checked together, because the later ones use what the earlier ones found."""
    groups: dict[str, list[Worked]] = {}
    for book in sorted({r.page.source_name for r in records}):
        for worked in solutions(r for r in records if r.page.source_name == book):
            groups.setdefault(worked.root, []).append(worked)
    return list(groups.values())


def check_cases(path: Path, records: list[PageRecord]) -> None:
    import sympy  # noqa: PLC0415

    elements = {e.id: e for r in records for e in r.elements}
    good = bad = 0
    for case in json.loads(path.read_text(encoding="utf-8")):
        element = elements[case["id"]]
        printed = (getattr(element, "result", None) or "") + " " + element.text
        present = case["expected"] in printed
        names = {n: sympy.Symbol(n, positive=True) for n in "xta"}
        value = sympy.sympify(case["expression"], locals=names)
        agrees = present and same_value(parse_maths(case["expected"]), value, case.get("tolerance", 1e-9))
        good += agrees
        bad += not agrees
        if not agrees:
            print(f"answer does not match: {case['id']} (found in the record: {present})")
    print(f"final answers: {good} match, {bad} do not")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--records", default="records")
    parser.add_argument("--only", default="", help="BOOK or BOOK:PAGES")
    parser.add_argument("--show", action="store_true", help="print every line that cannot be checked, with the reason")
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    add_work(parser)
    args = parser.parse_args()
    files = chosen_files(args.work / args.records, args.only)
    records = [PageRecord.model_validate_json(f.read_text(encoding="utf-8")) for f in files]
    texts = {e.id: e.text for r in records for e in r.elements}

    results: dict[str, LineResult] = {}
    with ProcessPoolExecutor(max(1, args.jobs)) as pool:
        for found in pool.map(check_solutions, groups_of(records), chunksize=4):
            results.update(found)
    count: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    for key, result in results.items():
        count["words only" if not result.has_maths else str(result.verdict)] += 1
        if result.verdict is Verdict.FAILS:
            print(f"does not hold: {key}: {texts[key]}\n    {result.reason}")
        elif result.verdict is Verdict.UNCHECKED and result.has_maths:
            reasons[result.reason] += 1
            if args.show:
                print(f"cannot check: {key}: {result.reason}")
    print(
        f"solution lines: {len(results)}; holds {count['holds']}, does not hold {count['does not hold']}, "
        f"cannot check {count['cannot check']}, words only {count['words only']}"
    )
    for reason, number in reasons.most_common(12):
        print(f"  cannot check {number}: {reason[:110]}")

    cells = [c for r in records for c in check_value_tables(r, functions_of(r))]
    meets = [c for r in records for c in check_intersections(r)]
    for name, found_cells in (("table values", cells), ("meeting points named in notes", meets)):
        wrong = [c for c in found_cells if c.verdict is Verdict.FAILS]
        print(f"{name}: {len(found_cells)} computed, {len(wrong)} do not hold")
        for cell in wrong:
            print(f"does not hold: {cell.element_id}: {cell.detail}")

    if args.cases:
        check_cases(args.cases, records)

    report = {
        "lines": {
            k: {"verdict": r.verdict, "reason": r.reason, "claims": r.claims, "words_only": not r.has_maths, "text": texts[k]}
            for k, r in results.items()
        },
        "tables": [{"id": c.element_id, "verdict": c.verdict, "detail": c.detail} for c in cells],
        "meeting_points": [{"id": c.element_id, "verdict": c.verdict, "detail": c.detail} for c in meets],
    }
    folder = guard_outside_repo(args.work / "checks")
    write_whole(folder / "answers.json", json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
