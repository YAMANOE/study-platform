"""Compare two readings of the same pages, element by element.

    python tools/compare_readings.py --first records --second records_second

Elements are matched by type and by overlap of their boxes, not by id. Text is compared exactly after unifying spaces;
the letters alone (no diacritics or punctuation) are compared separately.
"""

import argparse
import re
from collections import Counter, defaultdict

from _paths import add_work
from src.modules.s06_content_prep.checks import skeleton
from src.modules.s06_content_prep.page_record import PageRecord


def iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    both = width * height
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


def content(element: object) -> str:
    parts = [getattr(element, "text", ""), getattr(element, "reason", None) or ""]
    parts += [c.text for c in getattr(element, "cells", [])]
    return re.sub(r"\s+", "", " ".join(parts))


def letters(text: str) -> tuple[str, str]:
    maths = "".join(re.findall(r"\$[^$]*\$", text))
    return "".join(skeleton(w) for w in re.split(r"\$[^$]*\$", text)), maths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", default="records")
    parser.add_argument("--second", required=True)
    add_work(parser)
    args = parser.parse_args()
    rows: dict[str, Counter[str]] = defaultdict(Counter)
    overlaps: dict[str, list[float]] = defaultdict(list)
    relation_total = relation_same = 0
    for file in sorted((args.work / args.second).glob("*.json")):
        one = PageRecord.model_validate_json((args.work / args.first / file.name).read_text(encoding="utf-8"))
        two = PageRecord.model_validate_json(file.read_text(encoding="utf-8"))
        left = list(two.elements)
        match: dict[str, str] = {}
        pairs = sorted(
            ((iou(a.bbox, b.bbox) + (content(a) == content(b)), a, b) for a in one.elements for b in left if a.type == b.type),
            key=lambda p: -p[0],
        )
        used: set[str] = set()
        for score, a, b in pairs:
            if score < 0.2 or a.id in match or b.id in used:
                continue
            match[a.id] = b.id
            used.add(b.id)
        second = {b.id: b for b in left}
        for a in one.elements:
            row = rows[a.type]
            row["first"] += 1
            if a.id not in match:
                row["missing in second"] += 1
                print(f"only in first: {a.id}")
                continue
            b = second[match[a.id]]
            overlap = iou(a.bbox, b.bbox)
            overlaps[a.type].append(overlap)
            row["box under 0.5"] += overlap < 0.5
            if overlap < 0.7:
                print(f"box overlap {overlap:.2f}: {a.id}")
            if content(a) != content(b):
                row["text differs"] += 1
                if letters(content(a)) != letters(content(b)):
                    row["letters or maths differ"] += 1
                print(f"text differs: {a.id}")
        for b in left:
            if b.id not in used:
                rows[b.type]["only in second"] += 1
                print(f"only in second: {b.id} {b.type}")
        first_relations = {(r.type, match.get(r.source), match.get(r.target)) for r in one.relations if r.target in match}
        second_relations = {(r.type, r.source, r.target) for r in two.relations if r.target in second}
        relation_total += len(first_relations | second_relations)
        relation_same += len(first_relations & second_relations)
    total: Counter[str] = Counter()
    for kind, row in sorted(rows.items()):
        values = overlaps[kind]
        total += row
        mean = sum(values) / len(values) if values else 0
        print(f"{kind}: {dict(row)}; mean box overlap (IoU) {mean:.2f}, lowest {min(values, default=0):.2f}")
    every = [v for values in overlaps.values() for v in values]
    print(f"all: {dict(total)}; mean IoU {sum(every) / len(every):.2f}")
    print(f"IoU under 0.7: {sum(v < 0.7 for v in every)}/{len(every)}")
    print(f"relations that agree: {relation_same}/{relation_total}")


if __name__ == "__main__":
    main()
