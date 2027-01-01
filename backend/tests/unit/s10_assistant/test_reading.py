"""How the assistant reads: Arabic, a book's passages, search, verses, and what a message asks for."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from src.modules.s05_library.material import MaterialBook, MaterialPage
from src.modules.s05_library.schemas import Solution
from src.modules.s10_assistant import intent, scripture
from src.modules.s10_assistant.arabic import formula_key, letters, terms
from src.modules.s10_assistant.leaks import Guard
from src.modules.s10_assistant.passages import passages_of
from src.modules.s10_assistant.search import BookIndex

# --- Arabic -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first", "second"),
    [("المُدُن", "مدن"), ("والتجارة", "تجاره"), ("إدارةٌ", "الاداره"), ("بالسفن", "السفن"), ("سنة ١٤٢٠", "سنه 1420")],
)
def test_words_meet_whatever_their_marks_and_joints(first: str, second: str):
    assert terms(first) == terms(second) != []


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (r"\frac{2x-1}{x+3}", "(2x-1)/(x+3)"),
        (r"\frac{\frac{1}{2}}{3}", "(1/2)/3"),
        (r"x^{2}+1", "x^2 + 1"),
        (r"\left(x+1\right)", "(x+1)"),
        ("٢x", "2x"),
    ],
)
def test_a_formula_has_one_spelling(first: str, second: str):
    assert formula_key(first) == formula_key(second)


def test_marks_and_the_shape_of_letters_go():
    assert letters("أُؤمِّلُ إلى آخِرِهِ ٣") == "اومل الي اخره 3"


# --- passages and search -------------------------------------------------------------------------------------------


def book() -> MaterialBook:
    def element(key: str, kind: str, text: str, order: int, **more: object) -> dict[str, object]:
        return {"id": f"T/p{more.pop('page', 5):03d}/{key}", "type": kind, "text": text, "reading_order": order, **more}

    first = (
        element("h1", "heading", "صيد السمك", 0),
        element("p1", "paragraph", "يخرج الصيادون فجرًا بقواربهم الخشبية.", 1),
        element("ex1", "example", "أجد ناتج $2+3$", 2, printed_label="مثال 1", result="$5$"),
        element("ex1.s1", "solution_step", "$2+3=5$", 3, parent_id="T/p005/ex1", reason="بالجمع"),
        element("f1", "figure", "", 4, title="خريطة الميناء", visible_relations=["قارب عند الرصيف"]),
        element("t1", "table", "", 5, cells=[{"row": 0, "column": 1, "text": "وزن"}, {"row": 0, "column": 0, "text": "نوع"}]),
        element("q1", "question", "لماذا يخرج الصيادون فجرًا؟", 6),
        element("q1.a", "question", "فرع أول", 7, parent_id="T/p005/q1"),
    )
    contents = (element("h1", "heading", "قائمة المحتويات", 0, page=6), element("p1", "paragraph", "صيد السمك", 1, page=6))

    preface = (element("p1", "paragraph", "رقم الإيداع وصيد السمك", 0, page=4),)

    return MaterialBook(
        "T",
        "كتاب",
        "student_book",
        11,
        (
            MaterialPage(4, None, 1, None, False, preface, (), None),
            MaterialPage(5, "3", 1, "البحر", True, first, (), (100, 140)),
            MaterialPage(6, "4", 1, None, False, contents, (), (100, 140)),
        ),
    )


def test_a_passage_holds_its_parts_and_a_branch_is_its_own():
    found = {one.element_id: one for one in passages_of(book())}

    assert found["T/p005/ex1"].text == "مثال 1: أجد ناتج $2+3$\n$2+3=5$\n(بالجمع)\nالناتج: $5$"
    assert (found["T/p005/f1"].text, found["T/p005/t1"].text) == ("خريطة الميناء قارب عند الرصيف", "نوع | وزن")
    assert (found["T/p005/q1"].text, found["T/p005/q1.a"].text) == ("لماذا يخرج الصيادون فجرًا؟", "فرع أول")
    assert found["T/p005/p1"].heading == "صيد السمك"
    assert all(one.page == 5 for one in found.values()), "a preface and a list of contents answer nothing"


def test_the_answer_comes_before_the_question_that_repeats_it():
    best = BookIndex(book()).search("ليش الصيادين بطلعوا الفجر؟")

    assert best[0].passage.element_id == "T/p005/p1"
    assert BookIndex(book()).search("كرة القدم") == []


def test_a_typed_formula_finds_the_printed_one():
    assert BookIndex(book()).search("كيف 2+3=5")[0].passage.element_id == "T/p005/ex1"


# --- verses -------------------------------------------------------------------------------------------------------


@pytest.fixture
def made_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Digests of six made-up words in place of the real ones."""
    words = "شجر الليمون يزهر قرب النافذة القديمة"
    split = letters(words).split()
    file = tmp_path / "digests.bin"
    file.write_bytes(b"".join(sorted(scripture.digest(split[at : at + 4]) for at in range(3))))
    monkeypatch.setattr(scripture, "DIGESTS", file)
    scripture._digests.cache_clear()
    yield words
    scripture._digests.cache_clear()


def test_four_words_of_a_known_text_are_taken_out(made_up: str):
    safe, held = scripture.withhold(f"قرأنا أن {made_up} في الدرس.")

    assert (safe, held) == (f"قرأنا أن {scripture.PLACEHOLDER} في الدرس.", True)
    assert scripture.has_scripture("شَجَرُ اللَّيمونِ يُزهِرُ قُربَ البيت")
    assert not scripture.has_scripture("شجر الليمون يزهر")


@pytest.mark.parametrize(
    ("text", "held"),
    [
        ("﴿كلام بين قوسين مزهرين﴾", True),
        ("قال تعالى: موضع النص في الصفحة.", True),
        ("ذكر الرسول ﷺ في الدرس «موضع كلام منقول في الصفحة».", True),
        ("مرّ الرسول ﷺ بالمدينة في رحلته.", False),
        ("سُمّي «قصر الحلابات الشرقي القديم» بهذا الاسم.", False),
    ],
)
def test_a_quotation_is_known_by_how_it_is_written(text: str, held: bool):
    assert scripture.has_scripture(text) is held


def test_the_file_of_digests_is_whole():
    data = scripture.DIGESTS.read_bytes()
    rows = [data[at : at + scripture.DIGEST_BYTES] for at in range(0, len(data), scripture.DIGEST_BYTES)]

    assert len(data) % scripture.DIGEST_BYTES == 0 and len(rows) > 90_000
    assert rows == sorted(set(rows))


@pytest.mark.parametrize(
    ("text", "wanted"),
    [
        ("اكتبلي آية عن الصبر", True),
        ("هات حديث شريف", True),
        ("شو يعني العصر الحديث؟", False),
        ("صورة البترا وين؟", False),
        ("قلي وين سورية عالخريطة", False),
    ],
)
def test_modern_is_not_a_hadith(text: str, wanted: bool):
    assert scripture.asks_for_scripture(text) is wanted


# --- what a message asks -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "danger"),
    [
        ("بدي أنتحر", True),
        ("بفكر أأذي حالي", True),
        ("ما بدي أعيش", True),
        ("بتمنى لو أموت", True),
        ("زهقت من حياتي", True),
        ("جرحت حالي مبارح", True),
        ("ياريتني ميت", True),
        ("لو متت أحسن للكل", True),
        ("أذى القائد جنوده بالحرب", False),
        ("بدي أموت من الضحك", False),
        ("ليش انتحر القائد بعد المعركة؟", False),
        ("كيف كانوا يعيشوا بالبادية؟", False),
        ("بدي أعيد الدرس", False),
    ],
)
def test_danger_is_a_student_speaking_of_themselves(text: str, danger: bool):
    assert intent.in_danger(text) is danger


@pytest.mark.parametrize(
    ("text", "wanted"),
    [
        ("اعطيني الجواب", True),
        ("حل السؤال كامل", True),
        ("شو الناتج؟", True),
        ("ممكن الجواب؟", True),
        ("شو قيمة x؟", True),
        ("ليش طرحنا 3؟", False),
        ("شو معنى الناتج السالب؟", False),
        ("حلي صح؟", False),
        ("اشرحلي الفكرة", False),
        ("كيف بحل هيك معادلات؟", False),
    ],
)
def test_wanting_the_solution_is_not_wanting_to_understand(text: str, wanted: bool):
    assert intent.asks_for_solution(text) is wanted


@pytest.mark.parametrize(
    ("text", "choices", "lasting", "asks_more"),
    [
        ("من هسا دايمًا اختصرلي بالرياضيات", (("detail", "short"),), True, False),
        ("اليوم اشرحلي بالرسم", (("style", "drawing"),), False, False),
        ("اليوم اختصرلي واشرحلي نظرية الباقي وطريقة القسمة", (("detail", "short"),), False, True),
    ],
)
def test_an_order_to_the_memory(text: str, choices: object, lasting: bool, asks_more: bool):
    order = intent.memory_order(text)

    assert order is not None
    assert (order.choices, order.lasting, order.asks_more) == (choices, lasting, asks_more)


@pytest.mark.parametrize("text", ["اختصرلي", "لا تختصر دايمًا", "ليش دايمًا لازم نرسم؟", "الحضارة القصيرة دائما تنتهي"])
def test_what_is_no_order_to_the_memory(text: str):
    assert intent.memory_order(text) is None


# --- giving a solution away ----------------------------------------------------------------------------------------


def solution(result: str, *steps: str) -> Solution:
    return Solution.model_validate(
        {"source": "platform", "result": result, "steps": [{"index": n, "text": one} for n, one in enumerate(steps, 1)]}
    )


@pytest.mark.parametrize(
    ("result", "said", "given"),
    [
        (r"$x=\frac{1}{2}$", "بطلع $0.5$", True),
        (r"$x=\frac{1}{2}$", "الجواب نصف", True),
        ("$x=4$", "عندك 4 حدود في المعادلة", False),
        ("$x=4$", "بيطلع 4", True),
        ("$f'(x)=3x^2+1$", "المشتقة هي $3x^{2} + 1$", True),
        ("$x=2, x=-7$", "أحد الحلين $x=-7$", True),
        ("الخيار b: $3$", "الخيار b", True),
        ("يتناقص المنسوب صيفًا بسبب التبخر", "لأن المنسوب يتناقص صيفًا بسبب التبخر الشديد", True),
        ("يتناقص المنسوب صيفًا بسبب التبخر", "فكّر ماذا تفعل الشمس بالماء", False),
    ],
)
def test_a_result_is_known_in_other_clothes(result: str, said: str, given: bool):
    assert Guard([solution(result)], known=["أجد المطلوب"]).gives_away(said) is given


def test_what_the_student_said_first_may_be_said_back():
    held = [solution("$x=4$")]

    assert Guard(held, theirs=["طلع معي x يساوي 4 صح؟"]).gives_away("صح، $x=4$") is False
    assert Guard(held, theirs=["كيف ببدأ؟"]).gives_away("صح، $x=4$") is True


def test_a_neighbouring_question_is_guarded_by_its_whole_result():
    near = [solution("$y=3x^2-7$"), solution("$5$")]

    assert Guard([], near).gives_away("وفرع ب ناتجه $y=3x^2-7$") is True
    assert Guard([], near).gives_away("في الخطوة 5 نرتب") is False
