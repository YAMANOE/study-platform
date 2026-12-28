"""Check the solved examples in the records with sympy.

    python tools/check_answers.py [--records records] [--cases /path/outside/the/repository/cases.json]

Two checks:
1. Chains: inside each solved example every `=` between two expressions must hold numerically, and f'(x) must be the
   derivative of the f(x) the example starts from.
2. Final answers: `cases.json` is a list of {"id", "expected", "expression"}. `expected` is LaTeX that must stand in the
   record's `result` (or text), and `expression` is the same quantity worked out in sympy from the statement.
"""

import argparse
import json
import re
from pathlib import Path

from _paths import OUT

from src.modules.s06_content_prep.maths_value import check_chain, parse_maths, same_value
from src.modules.s06_content_prep.page_record import PageRecord


def main() -> None:
    import sympy  # noqa: PLC0415

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", default="records")
    parser.add_argument("--cases", type=Path)
    args = parser.parse_args()
    files = sorted((OUT / args.records).glob("*.json"))
    records = [PageRecord.model_validate_json(f.read_text(encoding="utf-8")) for f in files]
    elements = {e.id: e for r in records for e in r.elements}

    chains: dict[str, list[tuple[str, str]]] = {}
    for r in records:
        for e in r.elements:
            if e.type != "solution_step":
                continue
            chain = chains.setdefault(e.id.rpartition(".")[0], [])
            words, maths = re.sub(r"\$[^$]*\$", "", e.text), re.findall(r"\$([^$]*)\$", e.text)
            if len(maths) == 1 and not re.search(r"\w", words):
                chain.append((e.id, maths[0]))
    counts = {"checked": 0, "failed": 0, "skipped": 0}
    for parent, lines in chains.items():
        owner = elements.get(parent)
        stated = re.findall(r"\$([^$]*)\$", getattr(owner, "text", "") or "")
        given = [(parent, m) for m in stated if re.match(r"[a-zA-Z]\(", m)]
        result = check_chain(given + lines)
        for name in counts:
            counts[name] += len([k for k in getattr(result, name) if k != parent])
        for key in result.failed:
            print(f"chain does not hold: {key}")
        for key in result.skipped:
            if key != parent:
                print(f"not checked: {key}")
    print(f"chains: {len(chains)} solutions; expressions checked {counts['checked']}, do not hold {counts['failed']}, "
          f"not checked {counts['skipped']}")  # fmt: skip

    if args.cases:
        good = bad = 0
        for case in json.loads(args.cases.read_text(encoding="utf-8")):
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


if __name__ == "__main__":
    main()
