import pytest

from src.modules.s06_content_prep.annotation import compile_annotation
from src.modules.s06_content_prep.subject_checks import check_dates, check_terms, gregorian_years, part_overlaps

from .raw_fixture import raw_page
from .record_fixture import element, record


@pytest.mark.parametrize(("hijri", "years"), [(1, (622, 623)), (15, (636, 637)), (492, (1098, 1099)), (1447, (2025, 2026))])
def test_the_years_a_hijri_year_touches(hijri: int, years: tuple[int, int]) -> None:
    assert gregorian_years(hijri) == years


@pytest.mark.parametrize(
    ("text", "agree"),
    [
        ("في عام (15هـ / 636م)", [True]),
        ("في عام (١٥هـ / ٦٣٧م)", [True]),
        ("في عام (15هـ / 646م)", [False]),
        ("الدولة (132 – 656 هـ / 750 – 1258 م)", [True, True]),
        ("الدولة (569-648هـ / 1174-1290م)", [True, False]),
        ("خط زمني 6هـ / 627م 8هـ / 629م", [True, True]),
        ("في عام (1099م / 492هـ)", [True]),
        ("في عام 15هـ بعد المعركة، ثم في 1258م", []),
    ],
)
def test_years_printed_together_must_overlap(text: str, agree: list[bool]) -> None:
    assert [d.agrees for d in check_dates(record(1, [element(1, "p1", "paragraph", 0, text=text)]))] == agree


def test_a_term_in_two_languages_is_kept_whole() -> None:
    raw = raw_page()
    raw.words[1].text = "Castle"
    notes = "h1 ¦ heading ¦ 0 ¦ المصطلحات ¦ level=1\np1 ¦ paragraph ¦ 1 ¦ قلعة {}\np2 ¦ paragraph ¦ 2 ¦ معركة Battle"
    whole = compile_annotation(notes.format("Castle"), raw, reader="test")
    half = compile_annotation(notes.format(""), raw, reader="test")
    assert not check_terms(whole, raw)
    assert {p.problem for p in check_terms(half, raw)} == {
        "printed but not recorded: Castle",
        "a term in one language, beside terms in two",
    }


def test_parts_of_one_figure_that_cover_each_other_are_measured() -> None:
    parts = [("a", (0.1, 0.1, 0.3, 0.3)), ("b", (0.2, 0.1, 0.4, 0.3)), ("c", (0.7, 0.7, 0.8, 0.8))]
    elements = [element(1, "f1", "figure", 0, figure_kind="map", bbox=(0, 0, 1, 1))]
    elements += [
        element(1, f"f1.{key}", "figure_part", n, part_kind="region", bbox=box) for n, (key, box) in enumerate(parts, start=1)
    ]
    (found,) = part_overlaps(record(1, elements))
    assert (found.first[-1], found.second[-1]) == ("a", "b")
    assert (found.of_smaller, found.alike) == (0.5, pytest.approx(0.333, abs=0.001))
