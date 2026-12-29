"""Grouping the drawings of a page: the fast way gives exactly what comparing every pair gives."""

import os
import random
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from src.modules.s06_content_prep.extraction import _drawing_regions, extract_pages, iter_pages, union_boxes

from .pdf_fixture import make_pdf

pytest.importorskip("numpy")
REPO = Path(__file__).resolve().parents[4]


def _pair_by_pair(objects: list[Any], reach: float = 3.0) -> list[Any]:
    """The definition: two objects belong together when their boxes, one of them grown by ``reach``, touch."""
    group = list(range(len(objects)))
    for i, (a, _) in enumerate(objects):
        for j, (b, _) in enumerate(objects[:i]):
            beside = max(a[0], b[0]) <= min(a[2], b[2]) + reach
            level = max(a[1], b[1]) - reach <= min(a[3], b[3])
            if beside and level and group[i] != group[j]:
                old, new = group[i], group[j]
                group = [new if g == old else g for g in group]
    members: dict[int, list[int]] = {}
    for i, g in enumerate(group):
        members.setdefault(g, []).append(i)
    regions = []
    for its in members.values():
        kinds: dict[str, int] = {}
        for i in its:
            kinds[objects[i][1]] = kinds.get(objects[i][1], 0) + 1
        regions.append((union_boxes([objects[i][0] for i in its]), kinds, [objects[i] for i in its]))
    return sorted(regions, key=lambda r: (r[0][1], -r[0][2]))


def _strokes(seed: int, count: int, size: float) -> list[Any]:
    rng = random.Random(seed)
    objects = []
    for _ in range(count):
        # Whole and half points, so that many boxes begin at the same place or touch exactly.
        x, y = rng.randrange(0, 1200) / 2, rng.randrange(0, 1600) / 2
        box = (x, y, x + rng.randrange(0, int(2 * size)) / 2, y + rng.randrange(0, int(2 * size)) / 2)
        objects.append((box, rng.choice(["line", "rect", "curve", "image"])))
    return objects


@pytest.mark.parametrize(
    ("seed", "count", "size"), [(1, 0, 5), (2, 1, 5), (3, 300, 4), (4, 300, 25), (5, 700, 12), (6, 60, 400)]
)
def test_groups_and_their_order_are_the_same_as_pair_by_pair(seed: int, count: int, size: float) -> None:
    objects = _strokes(seed, count, size)
    fast = _drawing_regions(objects)
    assert fast == _pair_by_pair(objects)
    assert [list(kinds) for _, kinds, _ in fast] == [list(kinds) for _, kinds, _ in _pair_by_pair(objects)]


def test_pages_are_given_one_by_one_and_are_the_same(tmp_path: Path) -> None:
    path = make_pdf(tmp_path / "a.pdf")
    pages = iter_pages(path, [1, 1])
    assert next(pages) == extract_pages(path, [1])[0] == next(pages)


@pytest.mark.parametrize("given", ["variable", "work", "out"])
def test_the_folder_of_the_tool(tmp_path: Path, given: str) -> None:
    pdf, folder = make_pdf(tmp_path / "book.pdf"), tmp_path / "reader"
    options = [] if given == "variable" else [f"--{given}", str(folder)]
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "BOOKS_OUT": str(folder if given == "variable" else tmp_path)}
    command = [sys.executable, str(REPO / "tools/extract_pages.py"), str(pdf), "--pages", "1", "--no-images", *options]
    done = subprocess.run(command, capture_output=True, text=True, env=environment)
    assert done.returncode == 0, done.stderr
    assert (folder / "raw" / "book-p001.json").exists()
