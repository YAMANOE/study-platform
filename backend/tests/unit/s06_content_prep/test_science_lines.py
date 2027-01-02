"""Made-up physics and chemistry lines: rounding with powers of ten, units, substances, and letters bound to the givens."""

import pytest

from src.modules.s06_content_prep.maths_value import MathsSyntaxError, strip_units
from src.modules.s06_content_prep.solution_letters import rounding
from src.modules.s06_content_prep.worked_pages import check_solutions, solutions
from src.modules.s06_content_prep.worked_solution import Solution, Verdict

from .record_fixture import element, record

pytest.importorskip("sympy")
pytest.importorskip("pint")

HOLDS, FAILS, UNCHECKED = Verdict.HOLDS, Verdict.FAILS, Verdict.UNCHECKED


def _follow(statement: str, *lines: str) -> list[Verdict]:
    solution = Solution([statement, *lines])
    solution.give(statement)
    results = []
    for number, line in enumerate(lines):
        solution.give_choices(line)
        results.append(solution.follow(str(number), line).verdict)
    return results


# --- 1. a printed number is rounded in its last place, power of ten and all -------------------------------------------


@pytest.mark.parametrize(
    ("line", "verdict"),
    [
        (r"$13\times 10^{-6}\times 21\times(52-17)\approx 9.56\times 10^{-3}$", HOLDS),
        (r"$13\times 10^{-6}\times 21\times(52-17)=9.56\times 10^{-3}$", HOLDS),
        (r"$13\times 10^{-6}\times 21\times(52-17)\approx 9.96\times 10^{-3}$", FAILS),
        (r"$13\times 10^{-6}\times 21\times(52-17)=9.57\times 10^{-3}$", FAILS),
        (r"$\frac{1}{700}\approx 2\times 10^{-3}$", FAILS),
        (r"$\frac{1}{700}\approx 1.4\times 10^{-3}$", HOLDS),
        (r"$512\times 1031\approx 5.28\times 10^5$", HOLDS),
        (r"$512\times 1031\approx 5.29\times 10^5$", FAILS),
        (r"$\frac{2}{3}\approx\frac{6.7}{10}$", HOLDS),
        (r"$\frac{2}{3}\approx\frac{6.9}{10}$", FAILS),
    ],
)
def test_rounding_counts_the_power_of_ten(line: str, verdict: Verdict) -> None:
    assert _follow("", line) == [verdict]


def test_half_a_unit_of_the_last_place() -> None:
    assert rounding(r"1.73\times 10^{-2}") == pytest.approx(0.51e-4)
    assert rounding(r"4.2\times 10^{6}\text{ J}") == pytest.approx(0.51e5)
    assert rounding("0.35") == pytest.approx(0.0051)
    assert rounding("17") == pytest.approx(0.51)
    assert rounding(r"\frac{1}{3}") is None


# --- 2. a unit in nested braces is never read as letters ---------------------------------------------------------------


def test_a_unit_with_braces_inside_is_not_a_product_of_letters() -> None:
    for text in (r"3\ \mathrm{g\ N_2O_{4}}", r"\mathrm{m\ N_2O_{4}}", r"\text{a_{b_{c}}}"):
        with pytest.raises(MathsSyntaxError):
            strip_units(text)


def test_a_line_after_one_that_was_not_read_does_not_hold() -> None:
    lines = [
        r"$\mathrm{m\ N_2O_{4}}=\frac{\mathrm{92\ gg\ N_2O_{4}}}{\mathrm{1\ mol\ N_2O_{4}}}\times 0.50$",
        r"$=46\ \mathrm{g\ N_2O_{4}}$",
    ]
    assert _follow(r"$n=0.50\ \mathrm{mol}$", *lines) == [UNCHECKED, UNCHECKED]


NITROGEN = (
    r"$\mathrm{m\ N_2O_{4}}=\frac{\mathrm{92\ g\ N_2O_{4}}}{\mathrm{1\ mol\ N_2O_{4}}}\times\mathrm{0.50\ mol\ N_2O_{4}}$"
)


@pytest.mark.parametrize(
    ("result", "verdict"),
    [
        (r"$=\mathrm{46\ g\ N_2O_{4}}$", HOLDS),
        (r"$=\mathrm{47\ g\ N_2O_{4}}$", FAILS),
        (r"$=\mathrm{46\ kg\ N_2O_{4}}$", FAILS),
        (r"$=\mathrm{46\ L\ N_2O_{4}}$", FAILS),
        (r"$=\mathrm{46\ g\ N_2}$", UNCHECKED),
    ],
)
def test_a_quantity_with_the_name_of_its_substance(result: str, verdict: Verdict) -> None:
    assert _follow("", NITROGEN, result) == [UNCHECKED, verdict]


# --- 3. units ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "verdict"),
    [
        (r"$5\ \mathrm{g}\times2=10\ \mathrm{L}$", FAILS),
        (r"$1\ \mathrm{kg}+1\ \mathrm{g}=2\ \mathrm{g}$", FAILS),
        (r"$1\ \mathrm{kg}+1\ \mathrm{g}=1001\ \mathrm{g}$", HOLDS),
        (r"$500\ \mathrm{g}=0.5\ \mathrm{kg}$", HOLDS),
        (r"$500\ \mathrm{g}=0.5\ \mathrm{g}$", FAILS),
        (r"$2.35\times 10^{-2}\text{ m}=2.35\text{ cm}$", HOLDS),
        (r"$2.35\times 10^{-2}\text{ m}=2.35\text{ mm}$", FAILS),
        (r"$5\text{ m}+3\text{ s}=8\text{ m}$", FAILS),
        (r"$2\text{ kW}\times 30\text{ s}=60\text{ kJ}$", HOLDS),
        (r"$2\text{ kW}\times 30\text{ s}=60\text{ kW}$", FAILS),
        (r"$3\text{ hp}=2237\text{ W}$", HOLDS),
        (r"$6\text{ N/m}\times 2\text{ m}=12\text{ N}$", HOLDS),
        (r"$3\text{ kg}\times 4\text{ m/s}^2=12\text{ N}$", HOLDS),
        (r"$3\text{ kg}\times 4\text{ m/s}=12\text{ N}$", FAILS),
        (r"$2\text{ kg}\times 900\text{ J/kg.K}\times 5\text{ K}=9\text{ kJ}$", HOLDS),
        (r"$\frac{0.3\ \mathrm{mol}}{1.5\ \mathrm{L}}=0.2\ \mathrm{M}$", HOLDS),
        (r"$\frac{0.3\ \mathrm{mol}}{1.5\ \mathrm{L}}=0.2\ \mathrm{mol}$", FAILS),
        (r"$250\ \mathrm{mL}=0.25\ \mathrm{L}$", HOLDS),
        (r"$\frac{30\ \mathrm{g}}{150\ \mathrm{g}}\times100\ \%=20\ \%$", HOLDS),
        (r"$\frac{30\ \mathrm{g}}{150\ \mathrm{g}}\times100\ \%=20\ \mathrm{g}$", FAILS),
        (r"$25^\circ\text{C}=298\text{ K}$", HOLDS),
        (r"$25^\circ\text{C}=25\text{ K}$", UNCHECKED),
        (r"$4\times 5=20\text{ J}$", UNCHECKED),
        (r"$4\times 5=21\text{ J}$", FAILS),
        (r"$5\text{ kg}+0\text{ m}=5\text{ kg}$", FAILS),
        (r"$3\text{ kg}=3$", UNCHECKED),
        (r"$3=3\text{ kg}$", UNCHECKED),
        (r"$\frac{72\text{ km}}{2\text{ h}}=10\text{ m/s}$", HOLDS),
        (r"$4\text{ zork}=4\text{ kg}$", UNCHECKED),
    ],
)
def test_units_are_compared_and_converted(line: str, verdict: Verdict) -> None:
    assert _follow("", line) == [verdict]


# --- 4. named letters, relations between letters, and the givens --------------------------------------------------------


def test_words_in_a_subscript_are_part_of_the_name() -> None:
    assert _follow("", r"$R_{\text{up}}+R_{\text{low}}=0$", r"$R_{\text{up}}=-R_{\text{low}}$") == [UNCHECKED, HOLDS]
    assert _follow("", r"$R_u+R_l=0$", r"$R_u=-R_l$") == [UNCHECKED, HOLDS]
    assert _follow("", r"$R_u+R_l=0$", r"$R_u=R_l$")[1] is not HOLDS


GIVEN = r"$m=3\text{ kg}$، $c_{\text{x}}=500\text{ J/kg.K}$، $T_{\text{i}}=10^\circ\text{C}$، $T_{\text{f}}=50^\circ\text{C}$"


def test_a_formula_is_followed_by_the_given_values() -> None:
    lines = [r"$Q=mc\Delta T$", r"$=3\times 500\times(50-10)$", r"$=6\times 10^4\text{ J}$"]
    assert _follow(GIVEN, *lines) == [UNCHECKED, HOLDS, HOLDS]
    for number, wrong in (
        (1, r"$=3\times 510\times(50-10)$"),
        (1, r"$=3\times 500\times(50+10)$"),
        (2, r"$=6\times 10^3\text{ J}$"),
        (2, r"$=6\times 10^4\text{ W}$"),
        (2, r"$=6\times 10^4\text{ kJ}$"),
    ):
        changed = [*lines[:number], wrong]
        assert _follow(GIVEN, *changed)[number] is not HOLDS, wrong


def test_bare_letters_are_bound_to_the_given_values() -> None:
    statement = r"$m=6\text{ kg}$، $a=7\text{ m/s}^2$، $v=4\text{ m/s}$"
    assert _follow(statement, r"$F=ma=6\times 7=42\text{ N}$") == [HOLDS]
    assert _follow(statement, r"$F=ma=7\times 7=49\text{ N}$") == [FAILS]
    assert _follow(statement, r"$F=ma=6\times 7=42\text{ J}$") == [FAILS]
    assert _follow(statement, r"$K=\frac{1}{2}mv^2$", r"$=\frac{1}{2}\times 6\times(4)^2=48\text{ J}$") == [UNCHECKED, HOLDS]


def test_a_letter_that_is_worked_out_is_known_in_the_lines_after_it() -> None:
    statement = r"$F=60\text{ N}$، $m=5\text{ kg}$"
    assert _follow(statement, r"$F=ma$", r"$60=5a$", r"$a=12\text{ m/s}^2$") == [UNCHECKED, HOLDS, HOLDS]
    assert _follow(statement, r"$F=ma$", r"$a=13\text{ m/s}^2$")[1] is FAILS


def test_a_number_that_nobody_gave_does_not_pass_under_a_rounded_result() -> None:
    statement = r"أذيب $20\ \mathrm{g}$، والكتلة المولية $\mathrm{XY = 30}$"
    right = r"$20\ \mathrm{g}\times\frac{1\ \mathrm{mol}}{30\ \mathrm{g}}=0.7\ \mathrm{mol}$"
    assert _follow(statement, right) == [HOLDS]
    assert _follow(statement, right.replace("{30", "{29")) == [UNCHECKED]


def test_an_exact_result_does_not_vouch_for_a_number_either() -> None:
    statement = r"$60\ \mathrm{g}$ والكتلة المولية $\mathrm{XY = 148}$"
    line = r"$60\ \mathrm{g}\times\frac{1\ \mathrm{mol}}{%d\ \mathrm{g}}=0.4\ \mathrm{mol}$"
    assert [_follow(statement, line % n) for n in (148, 150)] == [[HOLDS], [UNCHECKED]]
    ratio = r"$\frac{0.2\ \mathrm{mol}}{%d\ \mathrm{L}}\times 0.1\ \mathrm{L}=0.02\ \mathrm{mol}$"
    given = r"$0.2\ \mathrm{M}$، $0.1\ \mathrm{L}$"
    assert [_follow(given, ratio % n) for n in (1, 2)] == [[HOLDS], [FAILS]]


def test_a_number_from_a_wrong_line_is_not_known() -> None:
    """The angle is worked out with 45 cm, but 43 cm is what was given."""
    statement = r"$a=43\text{ cm}$، $b=20\text{ cm}$"
    lines = [
        r"$c=\sqrt{a^2+b^2}=\sqrt{(45)^2+(20)^2}=49.2\text{ cm}$",
        r"$\beta=\tan^{-1}\left(\frac{45}{20}\right)=66.04^\circ$",
    ]
    assert _follow(statement, *lines) == [FAILS, UNCHECKED]
    assert _follow(statement, *(t.replace("45", "43").replace("49.2", "47.4").replace("66.04", "65.06") for t in lines)) == [
        HOLDS,
        HOLDS,
    ]


def test_the_givens_of_the_record_are_read() -> None:
    givens = [r"$m=4\text{ kg}$", r"$g=10\text{ m/s}^2$", r"$h=50\text{ cm}$"]
    steps = [r"$U=mgh$", r"$=4\times 10\times 0.5=20\text{ J}$", r"$=20\text{ W}$"]
    page = record(
        1,
        [
            element(1, "ex1", "example", 0, text="جسم مرفوع.", printed_label="مثال 1", givens=givens),
            *(element(1, f"ex1.s{n}", "solution_step", n, text=t, step_number=n) for n, t in enumerate(steps, 1)),
        ],
    )
    assert [r.verdict for r in check_solutions(solutions([page])).values()] == [UNCHECKED, HOLDS, FAILS]


def test_a_letter_used_again_in_a_later_part_is_not_an_error() -> None:
    page = record(
        1,
        [
            element(1, "ex1", "example", 0, text=r"$F=8\text{ N}$، $d=2\text{ m}$", printed_label="مثال 1"),
            element(1, "ex1.a", "question", 1, text="أ"),
            element(1, "ex1.a.s1", "solution_step", 2, text=r"$W=Fd=8\times 2=16\text{ J}$", step_number=1),
            element(1, "ex1.b", "question", 3, text="ب"),
            element(1, "ex1.b.s1", "solution_step", 4, text=r"$W=-Fd=-8\times 2=-16\text{ J}$", step_number=1),
        ],
    )
    assert [r.verdict for r in check_solutions(solutions([page])).values()] == [HOLDS, HOLDS]


def test_a_letter_that_was_guessed_does_not_vouch_for_a_number_that_nobody_gave() -> None:
    """20-60 is taken for the change of temperature first, and 3 x (-40) is also 4 x (-30)."""
    statement = r"$m=3\text{ kg}$، $c_{\text{x}}=700\text{ J/kg.K}$، $50^\circ\text{C}$، "
    statement += r"$T_{\text{i}}=60^\circ\text{C}$، $T_{\text{f}}=20^\circ\text{C}$"
    lines = [r"$Q=mc\Delta T$", r"$=3\times 700\times(20-50)$", r"$=-6.3\times 10^4\text{ J}$"]
    assert _follow(statement, *lines) == [UNCHECKED, HOLDS, HOLDS]
    assert _follow(statement, r"$Q=mc\Delta T$", r"$=4\times 700\times(20-50)$")[1] is not HOLDS


def test_the_substance_of_a_difference_comes_from_the_quantities_it_repeats() -> None:
    lines = [
        r"$\mathrm{m\ N_2}=\frac{28\ \mathrm{g\ N_2}}{1\ \mathrm{mol\ N_2}}\times 2\ \mathrm{mol\ N_2}=56\ \mathrm{g\ N_2}$"
    ]
    rest = r"$90\ \mathrm{g}-56\ \mathrm{g}=34\ \mathrm{g\ %s}$"
    assert _follow("", *lines, rest % "N_2") == [HOLDS, HOLDS]
    assert _follow("", *lines, rest % "O_2") == [HOLDS, UNCHECKED]


def test_a_temperature_does_not_change_its_scale_by_being_repeated() -> None:
    statement = r"$T_{\text{i}}=20^\circ\text{C}$، $\Delta T=70^\circ\text{C}$"
    lines = [
        r"$T_{\text{f}}=\Delta T+T_{\text{i}}=70+20=90\text{ K}$",
        r"$T_{\text{f}}=90\text{ K}$",
        r"$T_{\text{f}}=90^\circ\text{C}$",
    ]
    assert _follow(statement, *lines) == [UNCHECKED, UNCHECKED, HOLDS]
