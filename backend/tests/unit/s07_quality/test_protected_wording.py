"""Every word here is made up. Nothing is a verse or a hadith."""

import json
import unicodedata
from pathlib import Path

import pytest

from src.modules.s07_quality.protected_wording import (
    GLOSSARY_FILE,
    PAGE_FILE,
    RUN_FILES,
    VERSE_ONLY_FILE,
    WINDOW_FILES,
    Overlap,
    ProtectedWording,
    page_digests,
    word_digests,
)
from src.modules.s10_assistant import scripture

PRESENTED = {
    ord(unicodedata.normalize("NFKC", chr(one))): chr(one)
    for one in range(0xFE80, 0xFEF5)
    if len(unicodedata.normalize("NFKC", chr(one))) == 1
}
"""Each letter as its presentation form."""
INVENTED = "قَلَمٌ أَزْرَقُ وَدَفْتَرٌ كَبِيرٌ"


def write_digests(
    directory: Path, runs: str = "", windows: str = "", on_page: str = "", glossary: str = "", verse_only: str = ""
) -> Path:
    """The files as the tools outside the repository write them. The words are already without marks."""
    for name in (*RUN_FILES, *WINDOW_FILES):
        (directory / name).write_bytes(b"")
    (directory / "hadith_runs3.bin").write_bytes(scripture.digest(runs.split()))
    (directory / WINDOW_FILES[0]).write_bytes(scripture.digest(windows.split()))
    page = [one for count in (1, 2) for one in page_digests("TEST_SE1/p010", on_page, count)]
    (directory / PAGE_FILE).write_bytes(b"".join(page))
    one_word = len(glossary.split()) < 2
    entry = word_digests("TEST_SE1/p010", glossary) if one_word else page_digests("TEST_SE1/p010", glossary, 2)
    (directory / GLOSSARY_FILE).write_bytes(b"".join(entry))
    (directory / VERSE_ONLY_FILE).write_bytes(b"".join(word_digests("TEST_SE1/p010", verse_only)))
    return directory


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("قال: قلم ازرق ودفتر", True),
        ("وقلم أزرق دفتر كبير", True),
        ("قلم أزرق وحقيبة", False),
        ("دفتر كبير", False),
        ("", False),
        ("\ufd3fكلمة\ufd3e", True),
    ],
)
def test_three_words_in_a_row_are_found_however_they_are_written(text: str, found: bool):
    assert ProtectedWording([INVENTED]).in_any(["نص آخر", text]) is found


def test_the_digests_find_what_no_file_says(tmp_path: Path):
    # «قلم زرق دفتر»: the matching drops every alif and a joined «و».
    wording = ProtectedWording(digests=write_digests(tmp_path, runs="قلم زرق دفتر", windows="باب خشبي قديم جدا"))

    assert wording.digests == 2
    assert wording.in_any(["اشترى قَلَمًا ثم قلمٌ أزرقُ ودفترٌ"])
    assert wording.in_any(["له باب خشبيّ قديم جدًّا"])
    assert not wording.in_any(["له باب خشبي قديم", "قلم أزرق"])


def test_the_whole_quran_is_compared_with_even_without_files(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(scripture, "_digests", lambda: scripture.digest("سلم معدني طويل لامع".split()))

    assert ProtectedWording().in_any(["فوقه سُلَّمٌ معدنيٌّ طويلٌ لامعٌ"])
    assert not ProtectedWording().in_any(["فوقه سلم معدني طويل"])


LONG = "قلم أزرق ودفتر كبير فوق رف خشبي قديم قرب نافذة عالية"


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (["اشترى دفترًا أحمر"], Overlap.NONE),
        ([""], Overlap.NONE),
        (["رأى الدفترَ الكبيرَ عنده"], Overlap.WORDS),
        (["ما معنى «دفترٌ» هنا؟"], Overlap.WORDS),
        (["سؤال", "دفتر", "دفترٌ"], Overlap.WORDS),
        (["عنده قلم أزرق", "نافذة عالية"], Overlap.WORDS),
        # Three words in a row, known from the page alone.
        (["له دفتر كبير فوق"], Overlap.PASSAGE),
        # Two pieces that meet again, in either order, and with one word each.
        (["اختر: قلم أزرق", "دفتر كبير"], Overlap.PASSAGE),
        (["دفتر كبير", "أكمل: قلم أزرق"], Overlap.PASSAGE),
        (["«خشبي»", "«قديم»"], Overlap.PASSAGE),
        # Three pieces that do not touch.
        (["قلم أزرق", "فوق رف", "نافذة عالية"], Overlap.PASSAGE),
        (["كلام فيه قلم أزرق ثم حبر ثم فوق رف ثم باب ثم نافذة عالية"], Overlap.PASSAGE),
    ],
)
def test_the_fields_of_a_question_are_taken_together(tmp_path: Path, texts: list[str], expected: Overlap):
    wording = ProtectedWording(digests=write_digests(tmp_path, on_page=LONG))

    assert wording.overlap(texts, ["TEST_SE1/p009", "TEST_SE1/p010"]) is expected
    assert wording.overlap(texts, ["TEST_SE1/p011"]) is Overlap.NONE


@pytest.mark.parametrize(
    ("glossary", "text", "expected"),
    [
        ("الخشبيّ", "عنده رفّ خشبي واسع", Overlap.PASSAGE),
        ("ساعي البريد", "رأى ساعي البريد أمس", Overlap.PASSAGE),
        ("ساعي البريد", "فتح صندوق البريد", Overlap.NONE),
        ("الخشبيّ", "عنده رفّ معدني", Overlap.NONE),
    ],
)
def test_one_word_the_glossary_explains_is_the_verse(tmp_path: Path, glossary: str, text: str, expected: Overlap):
    wording = ProtectedWording(digests=write_digests(tmp_path, glossary=glossary))

    assert wording.overlap(["سؤال", text], ["TEST_SE1/p010"]) is expected
    assert wording.overlap(["سؤال", text], ["TEST_SE1/p011"]) is Overlap.NONE


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("يبيع البائع قواربَ كثيرة", Overlap.WORDS),
        ("صنع قواربكم نجار", Overlap.WORDS),
        ("أين قواربنا اليوم؟", Overlap.WORDS),
        ("يبيع البائع سفنًا كثيرة", Overlap.NONE),
    ],
)
def test_one_word_that_only_the_verse_has_is_looked_at_with_any_ending(tmp_path: Path, text: str, expected: Overlap):
    wording = ProtectedWording(digests=write_digests(tmp_path, verse_only="قوارب"))

    assert wording.overlap(["سؤال", text], ["TEST_SE1/p010"]) is expected
    assert wording.overlap(["سؤال", text], ["TEST_SE1/p011"]) is Overlap.NONE


def test_a_run_cut_between_two_fields_is_found(tmp_path: Path):
    wording = ProtectedWording(digests=write_digests(tmp_path, runs="قلم زرق دفتر", windows="باب خشبي قديم جدا"))

    chance = wording.look({"stem": "دفتر جميل", "hint 1": "عنده قلم أزرق", "hint 2": "غيره"})
    assert (chance.certain, len(chance.unsure), chance.fields) == (False, 1, {"stem", "hint 1"})
    # Four words in a row are no chance, and neither are two runs.
    assert wording.look({"stem": "له باب خشبي", "hint 1": "سؤال", "hint 2": "قديم جدا"}).certain
    assert wording.look({"stem": "وصفه بأنه «باب خشبي» من بيت", "hint 1": "قديم جدا"}).certain
    assert not wording.look({"stem": "له باب خشبي", "hint 1": "جدا قديم"})
    (tmp_path / "athar_runs3.bin").write_bytes(scripture.digest(["كرسي", "عند", "نفذه"]))
    two = ProtectedWording(digests=tmp_path)
    assert two.look({"a": "دفتر جميل كرسي", "b": "عند نافذة قلم أزرق"}).certain
    assert not wording.in_any(["دفتر جميل", "عنده قلم أزرق"])


@pytest.mark.parametrize(
    "text",
    [
        "قلم ازرق کبیر",  # Persian kaf and yeh
        unicodedata.normalize("NFKC", "قلم ازرق كبير").translate(PRESENTED),
        "ق\u200cلم از\u200dرق كب\u2060ير",
        "قلم،أزرق،كبير",
        "قلم-أزرق/كبير",
        "قلم...أزرق...كبير",
        "قلم\u200bأزرق\u200bكبير",
        "قَـلَـمٌ أَزْرَقُ كَبِيرٌ",
    ],
)
def test_letters_that_only_look_otherwise_are_read_as_what_they_are(monkeypatch: pytest.MonkeyPatch, text: str):
    assert ProtectedWording(["قلم أزرق كبير"]).in_any([text])

    monkeypatch.setattr(scripture, "_digests", lambda: scripture.digest("له قلم ازرق كبير".split()))
    begin, end = scripture.verse_spans(f"قال: له {text}. نقطة")[0]
    assert f"قال: له {text}. نقطة"[begin:end] == f"له {text}"


@pytest.mark.parametrize("text", ["فقواربهم كثيرة", "وبقوارب طويلة", "كقواربنا", "قواربهما", "قواربهن"])
@pytest.mark.parametrize(("file", "expected"), [("glossary", Overlap.PASSAGE), ("verse_only", Overlap.WORDS)])
def test_one_word_is_found_whatever_is_joined_to_it(tmp_path: Path, text: str, file: str, expected: Overlap):
    wording = ProtectedWording(digests=write_digests(tmp_path, **{file: "قوارب"}))

    assert wording.overlap([text], ["TEST_SE1/p010"]) is expected


@pytest.mark.parametrize(
    ("note", "text", "passages"),
    [
        ("[QURAN] من صورة الصفحة", INVENTED, 1),
        ("[HADITH]", INVENTED, 1),
        ("[ATHAR]", INVENTED, 1),
        ("3 حديث: المصدر المطبوع", f"شرح طويل للدرس «{INVENTED}» وتعليق", 1),
        ("قرآن: المرجع", f"شرح \ufd3f{INVENTED}\ufd3e", 1),
        ("[CONTAINS] p1.v1", f"يضم «{INVENTED}»", 0),
        ("[QURAN]", "[نص قرآني]", 0),
        ("[HADITH]", "[كلمة من الحديث] [كلمة من الحديث]", 0),
        (None, INVENTED, 0),
    ],
)
def test_the_marks_of_a_page_record(tmp_path: Path, note: str | None, text: str, passages: int):
    page = {"elements": [{"text": text, "unresolved": note}]}
    (tmp_path / "TEST_SE1-p010.json").write_text(json.dumps(page, ensure_ascii=False))
    wording = ProtectedWording.from_files(None, tmp_path)

    assert wording.passages == passages
    assert wording.in_any(["قلم أزرق ودفتر"]) is bool(passages)
    assert not wording.in_any(["شرح طويل للدرس"])


@pytest.mark.parametrize("damage", [lambda file: file.unlink(), lambda file: file.write_bytes(b"1234")])
def test_a_missing_or_damaged_file_is_not_passed_over(tmp_path: Path, damage):
    write_digests(tmp_path)
    damage(tmp_path / "hadith_runs3.bin")

    with pytest.raises((OSError, ValueError)):
        ProtectedWording(digests=tmp_path)


def test_a_question_waits_for_a_run_but_for_a_letter_or_a_word_where_scripture_is_printed(tmp_path: Path):
    wording = ProtectedWording(digests=write_digests(tmp_path, runs="قلم زرق كبير"))
    fields = {"stem": "كتب بقلم أزرق كبير"}

    assert not wording.look(fields)
    found = wording.look(fields, near=True)
    assert (found.certain, len(found.unsure)) == (False, 1)
