"""The command-line tools, run as a reader runs them, on a page made up here."""

import json
import os
import shutil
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


def _checkout(folder: Path) -> Path:
    """As much of a checkout as the tool and its guard need."""
    shutil.copytree(REPO / "tools", folder / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "backend").symlink_to(REPO / "backend")
    (folder / "data").mkdir()
    return folder


@pytest.mark.parametrize("target", ["shared/data", "shared/data/books", "elsewhere"])
def test_a_link_leads_no_tool_into_a_checkout(tmp_path: Path, target: str) -> None:
    """A clone's ``data`` may be a link to another checkout's, and writing through it is writing into that one."""
    _checkout(tmp_path / "shared")
    clone, place = _checkout(tmp_path / "clone"), tmp_path / target
    place.mkdir(exist_ok=True)
    (clone / "data").rmdir()
    (clone / "data").symlink_to(place)
    command = [sys.executable, str(clone / "tools" / "compile_notes.py"), "BOOK", "7", "--work"]
    for work in (clone / "data", clone / "data" / "new", place if target != "elsewhere" else clone / "tools" / ".." / "data"):
        done = subprocess.run([*command, str(work)], capture_output=True, text=True, check=False)
        assert done.returncode != 0 and "refusing" in done.stderr, done.stderr
    assert list(place.iterdir()) == []


def test_intake_takes_a_whole_book_once_and_reports_it(tmp_path: Path) -> None:
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    from .pdf_fixture import make_pdf  # noqa: PLC0415

    pdf = make_pdf(tmp_path / "PH12_SE1.pdf", watermark=True)
    before = pdf.read_bytes()
    work = tmp_path / "in"
    first = _run("intake_book", pdf, "--work", work)
    assert first.returncode == 0, first.stderr
    report = json.loads((work / "intake.json").read_text(encoding="utf-8"))
    assert report["book"] == {**report["book"], "id": "PH12_SE1", "title": "الفيزياء", "kind": "student_book", "grade": 12}
    assert (report["sheets"], report["drawn_now"], report["stamp"]["sheets"], report["to_fill_in"]) == (1, 1, 1, [])
    assert (work / "pages" / "PH12_SE1-p001.png").is_file() and (work / "raw" / "PH12_SE1-p001.json").is_file()
    assert pdf.read_bytes() == before
    again = _run("intake_book", pdf, "--work", work)
    assert json.loads((work / "intake.json").read_text(encoding="utf-8"))["drawn_now"] == 0, again.stderr


def test_intake_says_what_a_file_name_does_not_give(tmp_path: Path) -> None:
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    from .pdf_fixture import make_pdf  # noqa: PLC0415

    done = _run("intake_book", make_pdf(tmp_path / "newbook.pdf"), "--work", tmp_path / "in")
    assert done.returncode == 0, done.stderr
    report = json.loads((tmp_path / "in" / "intake.json").read_text(encoding="utf-8"))
    assert set(report["to_fill_in"]) == {"title", "kind", "grade", "semester"}
    assert "does not give" in done.stdout
