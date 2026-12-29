"""The command-line tools, run as a reader runs them, on a page made up here."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from .raw_fixture import raw_page

pytest.importorskip("sympy")
Image = pytest.importorskip("PIL.Image")
REPO = Path(__file__).resolve().parents[4]
NOTES = (
    "ex1 ¦ example ¦ 0 ¦ مثال $y=2x$ ¦ label=مثال 1\nex1.s1 ¦ step ¦ 1 + 2 ¦ $y=2x$ ¦ reason=السبب\nex1.s2 ¦ step ¦ 3 ¦ $y=4$"
)


def _run(tool: str, *arguments: object) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(REPO / "tools" / f"{tool}.py"), *map(str, arguments)]
    return subprocess.run(command, capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})


def _work(folder: Path, notes: str = NOTES, page: int = 7) -> Path:
    raw = raw_page()
    raw.pdf_page_index = page
    for part in ("raw", "pages", "notes"):
        (folder / part).mkdir(parents=True, exist_ok=True)
    name = f"BOOK-p{page:03d}"
    (folder / "raw" / f"{name}.json").write_text(raw.model_dump_json(), encoding="utf-8")
    (folder / "notes" / f"{name}.txt").write_text(notes, encoding="utf-8")
    Image.new("RGB", (600, 800), "white").save(folder / "pages" / f"{name}.png")
    for tool, arguments in (
        ("compile_notes", ["BOOK", page]),
        ("check_records", ["--only", f"BOOK:{page}"]),
        ("make_overlays", ["BOOK", page]),
    ):
        done = _run(tool, *arguments, "--work", folder)
        assert done.returncode == 0, done.stderr
    return folder


def test_two_readers_publish_side_by_side_and_do_not_overwrite_each_other(tmp_path: Path) -> None:
    shared = tmp_path / "shared"
    one, two = _work(tmp_path / "one"), _work(tmp_path / "two", page=8)
    for work, page in ((one, 7), (two, 8)):
        done = _run("publish_pages", "BOOK", page, "--work", work, "--shared", shared)
        assert done.returncode == 0, done.stderr
    assert json.loads((shared / "owners.json").read_text()) == {"BOOK-p007": "one", "BOOK-p008": "two"}
    index = (shared / "overlays" / "index.html").read_text()
    assert "BOOK-p007.png" in index and "BOOK-p008.png" in index
    assert set(json.loads((shared / "checks" / "records.json").read_text())) == {"BOOK-p007", "BOOK-p008"}

    other = _work(tmp_path / "two", NOTES.replace("$y=4$", "$y=5$"))
    before = (shared / "records" / "BOOK-p007.json").read_bytes()
    refused = _run("publish_pages", "BOOK", "7,8", "--work", other, "--shared", shared)
    assert refused.returncode != 0 and "belongs to one" in refused.stdout
    assert (shared / "records" / "BOOK-p007.json").read_bytes() == before
    assert _run("publish_pages", "BOOK", 7, "--work", other, "--shared", shared, "--replace").returncode == 0
    assert (shared / "records" / "BOOK-p007.json").read_bytes() != before
    assert json.loads((shared / "owners.json").read_text())["BOOK-p007"] == "two"


def test_a_page_that_is_not_finished_is_not_published(tmp_path: Path) -> None:
    work, shared = _work(tmp_path / "one"), tmp_path / "shared"
    (work / "notes" / "BOOK-p007.txt").write_text(NOTES.replace("$y=4$", "$y=5$"), encoding="utf-8")
    done = _run("publish_pages", "BOOK", 7, "--work", work, "--shared", shared)
    assert done.returncode != 0 and "compile again" in done.stdout
    assert not (shared / "records").exists()


def test_a_check_of_one_page_keeps_the_report_of_the_others(tmp_path: Path) -> None:
    work = _work(tmp_path / "one")
    _work(work, page=8)
    assert set(json.loads((work / "checks" / "records.json").read_text())) == {"BOOK-p007", "BOOK-p008"}


def test_an_unknown_command_does_not_stop_the_check(tmp_path: Path) -> None:
    work = _work(tmp_path / "one", NOTES.replace("$y=4$", r"$\wobble{y}=4$"))
    done = _run("check_records", "--work", work)
    assert done.returncode == 0
    assert r"BOOK/p007/ex1.s2: unknown command \wobble" in done.stdout


def test_answers_and_book_checks_run(tmp_path: Path) -> None:
    work = _work(tmp_path / "one")
    answers = _run("check_answers", "--work", work, "--jobs", 1)
    assert answers.returncode == 0, answers.stderr
    assert "holds 1, does not hold 0" in answers.stdout
    book = _run("check_book", "BOOK", "--work", work, "--pages", 7)
    assert book.returncode == 1 and "no record of 6 sheets: 1-6" in book.stdout


def test_nothing_is_written_into_the_repository() -> None:
    done = _run("compile_notes", "BOOK", 7, "--work", REPO / "data")
    assert done.returncode != 0 and "refusing" in done.stderr
