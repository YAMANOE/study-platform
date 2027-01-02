"""Every word here is made up. Nothing is a verse or a hadith."""

import json
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.config.settings import settings
from src.modules.s05_library.typed_scripture import main, typed_in, typed_in_element, typed_in_files
from src.modules.s07_quality.protected_wording import CLEARED_FILE, RUN_FILES, WINDOW_FILES, ProtectedWording
from src.modules.s10_assistant import scripture
from tests.integration.library.conftest import no_digests

INVENTED = "سلم معدني طويل لامع"
QURAN_ALONE = ProtectedWording()


@pytest.fixture(autouse=True)
def a_made_up_list(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(scripture, "_digests", lambda: scripture.digest(INVENTED.split()))


@pytest.mark.parametrize(
    "element",
    [
        {"text": "فوقه سُلَّمٌ معدنيٌّ طويلٌ لامعٌ في البيت"},
        {"text": "نص", "text_layer": INVENTED},
        {"text": "نص", "cells": [["خلية", {"text": INVENTED}]]},
        {"text": "كلمة\u06de"},
        {"text": "\ufd3fقلم أزرق\ufd3e"},
        {"text": "قال ﷺ: «قلم أزرق»"},
        {"text": "قلم أزرق", "unresolved": "[HADITH] من الصورة"},
        {"text": "[نص حديث] قلم أزرق", "unresolved": "[HADITH]"},
        {"text": "قلم أزرق", "unresolved": "2 حديث: مصدر"},
    ],
)
def test_typed_wording_is_named(element: dict[str, Any]):
    assert typed_in_element({"id": "x", **element}, QURAN_ALONE) is not None


@pytest.mark.parametrize(
    "element",
    [
        {"text": "فوقه سلم معدني طويل"},
        {"text": "[نص حديث] (المصدر، 12)", "unresolved": "[HADITH] من الصورة"},
        {"text": "شرح يضم [كلمة قرآنية] هنا", "unresolved": "[CONTAINS] p1.v1"},
        {"text": "نص", "text_layer": "قال ﷺ: «.» ثم شرح «كلمة»"},
        {"text": "نص", "unresolved": INVENTED},
        {"text": "\ufd3f[نص قرآني]\ufd3e"},
        {"text": None},
    ],
)
def test_the_rest_passes(element: dict[str, Any]):
    assert typed_in_element({"id": "x", **element}, QURAN_ALONE) is None


def test_it_looks_inside_solutions_and_hints():
    assert typed_in({"steps": [{"text": f"لأن {INVENTED}"}]}, QURAN_ALONE, "x") == "four words of the Quran in a row"
    assert typed_in({"steps": [{"text": "نجمع", "reason": None}]}, QURAN_ALONE, "x") is None


@pytest.fixture
def digests(tmp_path: Path) -> Path:
    """«قلم أزرق كبير» is a saying, and «باب خشبي قديم جدا» one read from a text layer. Both are made up."""
    directory = tmp_path / "digests"
    directory.mkdir()
    no_digests(directory)
    (directory / RUN_FILES[2]).write_bytes(SAYING)
    (directory / WINDOW_FILES[0]).write_bytes(scripture.digest("باب خشبي قديم جدا".split()))
    return directory


SAYING = scripture.digest(["قلم", "زرق", "كبير"])


@pytest.mark.parametrize(
    "text",
    [
        "عنده قلم أزرق كبير هنا",
        "قَلَمٌ أَزْرَقُ كَبِيرٌ",
        "قلم أزرق \u06a9ب\u06ccر",
        "قلم أز\u200dرق كبير",
        "قلم\u200bأزرق،كبير",
        "\ufed7\ufee0\ufee2 أزرق كبير",
        "له باب خشبي قديم جدًّا",
    ],
)
def test_a_saying_nobody_marked_is_found_however_it_is_written(digests: Path, text: str):
    wording = ProtectedWording(digests=digests)

    assert typed_in_element({"id": "x", "text": text}, wording) is not None
    assert typed_in({"steps": [{"text": text}]}, wording, "x") is not None
    assert typed_in_element({"id": "x", "text": "عنده قلم أزرق وباب خشبي قديم"}, wording) is None


INK = [{"row": row, "column": 0, "text": "حبر"} for row in range(3)]


@pytest.fixture
def a_book_that_prints_scripture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "LIBRARY_SCRIPTURE_BOOKS", ("B",))


@pytest.mark.usefixtures("a_book_that_prints_scripture")
@pytest.mark.parametrize(
    ("element", "certain"),
    [
        ({"text": "قلم صلى الله عليه وسلم أزرق كبير"}, True),
        ({"text": "قلم رضي الله عنه أزرق عزّ وجلّ كبير"}, True),
        ({"title": "عنده قلم", "text": "أزرق كبير"}, True),
        ({"cells": [{"row": 0, "column": n, "text": one} for n, one in enumerate(["قلم", "أزرق", "كبير"])]}, True),
        ({"cells": [{"row": n, "column": 1, "text": one} for n, one in enumerate(["قلم", "أزرق", "كبير"])] + INK}, True),
        ({"segments": [{"content": "عنده قلم أزرق"}, {"content": "كبير"}]}, True),
        ({"text": "بقلم أزرق كبير"}, False),
        ({"text": "قلم جديد أزرق كبير"}, False),
        ({"text": "قلم أزرق جديد كبير"}, False),
    ],
)
def test_a_run_cut_or_changed_a_little_is_found_in_a_book_that_prints_scripture(
    digests: Path, element: dict[str, Any], certain: bool
):
    asked = {"id": "B/p001/p1", **element}
    why = typed_in_element(asked, ProtectedWording(digests=digests))
    assert why is not None and ("but for" in why) is not certain
    # In another book a letter or a word more is ordinary prose.
    assert (typed_in_element({**asked, "id": "C/p001/p1"}, ProtectedWording(digests=digests)) is not None) is certain

    clear(digests)
    assert typed_in_element(asked, ProtectedWording(digests=digests)) is None


@pytest.mark.usefixtures("a_book_that_prints_scripture")
@pytest.mark.parametrize("text", ["قلم أزرق", "قلم جديد غال أزرق كبير", "كبير أزرق قلم", "صلى الله عليه وسلم"])
def test_what_it_does_not_see_or_should_not(digests: Path, text: str):
    assert typed_in_element({"id": "B/p001/p1", "text": text}, ProtectedWording(digests=digests)) is None


def clear(digests: Path, **changes: Any) -> None:
    line = {
        "id": "B/p001/p1",
        "runs": [SAYING.hex()],
        "reason": "كلام المؤلف عن أدواته",
        "by": "قارئ",
        "judged_on": "page picture",
        **changes,
    }
    (digests / CLEARED_FILE).write_text(json.dumps(line, ensure_ascii=False))


def test_a_run_judged_ordinary_passes_in_its_own_place_alone(digests: Path):
    clear(digests)
    wording = ProtectedWording(digests=digests)

    assert wording.typed("قلم أزرق كبير", "B/p001/p1", near=False) is None
    assert SAYING.hex() in (wording.typed("قلم أزرق كبير", "B/p001/p2", near=False) or "")
    assert wording.typed("له باب خشبي قديم جدا", "B/p001/p1", near=False) is not None
    assert wording.typed(INVENTED, "B/p001/p1", near=True) is not None
    assert not wording.look({"stem": "قلم أزرق كبير"}, of="B/p001/p1")
    assert wording.fingerprint != ProtectedWording().fingerprint


@pytest.mark.parametrize(
    "changes",
    [
        {"reason": " "},
        {"by": None},
        {"runs": []},
        {"runs": ["ab"]},
        {"runs": "all"},
        {"id": ""},
        {"id": 1},
        {"judged_on": "record"},
        {"judged_on": None},
    ],
)
def test_nothing_is_cleared_without_its_runs_a_reason_and_a_name(digests: Path, changes: dict[str, Any]):
    clear(digests, **changes)
    with pytest.raises(ValueError, match="line 1"):
        ProtectedWording(digests=digests)


def test_the_command_names_ids_and_keeps_a_result_only_when_there_are_none(
    digests: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    records, out = tmp_path / "records", tmp_path / "check.json"
    records.mkdir()
    page = {"sections": [{"name": "درس"}], "elements": [{"id": "B/p001/p1", "text": "قلم أزرق كبير"}]}
    (records / "B-p001.json").write_text(json.dumps(page))
    asked = ["--records", str(records), "--scripture-digests", str(digests), "--out", str(out)]
    assert (main(asked), out.exists()) == (1, False)
    printed = capsys.readouterr().out
    assert "B/p001/p1" in printed and "أزرق" not in printed

    clear(digests)
    assert main(asked) == 0
    assert json.loads(out.read_text())["files"] == {"B-p001.json": sha256((records / "B-p001.json").read_bytes()).hexdigest()}
    page["sections"] = [{"name": "قلم أزرق كبير"}]
    (records / "B-p001.json").write_text(json.dumps(page))
    assert set(typed_in_files([records / "B-p001.json"], [], ProtectedWording(digests=digests))) == {"B-p001"}
