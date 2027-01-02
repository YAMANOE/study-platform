"""Made-up solutions, each as a statement and its printed lines."""

import pytest

from src.modules.s06_content_prep.worked_pages import check_division
from src.modules.s06_content_prep.worked_solution import Solution, Verdict

pytest.importorskip("sympy")

HOLDS, FAILS, UNCHECKED = Verdict.HOLDS, Verdict.FAILS, Verdict.UNCHECKED


def _follow(statement: str, *lines: str) -> list[Verdict]:
    solution = Solution([statement, *lines])
    solution.give(statement)
    results = []
    for number, line in enumerate(lines):
        solution.give_choices(line)
        results.append(solution.follow(str(number), line).verdict)
    return results


RIGHT = {
    "a derivative by the chain rule": (
        r"$f(x)=(3x^2+1)^4$",
        [r"$f'(x)=4(3x^2+1)^3\times\frac{d}{dx}(3x^2+1)$", r"$=24x(3x^2+1)^3$", r"$f'(1)=1536$"],
    ),
    "y is not a constant in an implicit derivative": (
        r"$x^2+3y^2=12$",
        [r"$2x+6y\frac{dy}{dx}=0$", r"$\frac{dy}{dx}=-\frac{x}{3y}$", r"$\frac{dy}{dx}|_{(3, 1)}=-1$"],
    ),
    "rates in time": (
        r"$V=x^3$، $\frac{dx}{dt}=2$",
        [r"$\frac{dV}{dt}=3x^2\times\frac{dx}{dt}$", r"$\frac{dV}{dt}|_{x=5}=3(5)^2(2)$", r"$=150$"],
    ),
    "a bracket after sin x is a factor": (r"$\sin x(1+\cos x)$", [r"$\sin x(1+\cos x)=\sin x+\sin x\cos x$"]),
    "the imaginary unit": (r"$(2+3i)(1-i)$", [r"$(2+3i)(1-i)=2-2i+3i-3i^2$", r"$=5+i$"]),
    "roots of negative numbers": (r"$\sqrt{-49}$", [r"$\sqrt{-49}=\sqrt{49}\times\sqrt{-1}$", r"$=7i$"]),
    "modulus and argument": (r"$z=3+4i$", [r"$|z|=\sqrt{3^2+4^2}=5$", r"$\text{Arg}(z)=\tan^{-1}\left(\frac{4}{3}\right)$"]),
    "a circle in the complex plane": (r"$|z-(1+2i)|=3$", [r"$|(x-1)+(y-2)i|=3$", r"$(x-1)^2+(y-2)^2=9$"]),
    "a limit": (r"$\lim_{x\to 2}\frac{x^2-4}{x-2}$", [r"$\lim_{x\to 2}\frac{x^2-4}{x-2}=\lim_{x\to 2}(x+2)$", r"$=4$"]),
    "both signs": (r"$x^2+2x-4=0$", [r"$x=\frac{-2\pm\sqrt{20}}{2}$", r"$=-1\pm\sqrt{5}$"]),
    "units and degrees": (
        r"$150^\circ$",
        [r"$150^\circ=150^\circ\left(\frac{\pi\text{ rad}}{180^\circ}\right)$", r"$=\frac{5\pi}{6}$"],
    ),
    "an inverse function": (r"$\cos^{-1}\frac{1}{2}$", [r"$\cos^{-1}\frac{1}{2}=\frac{\pi}{3}$"]),
    "an equation solved by factors": (
        r"$x^2-x-6=0$",
        [r"$(x-3)(x+2)=0$", r"$x-3=0\quad\text{or}\quad x+2=0$", r"$x=3$ $x=-2$"],
    ),
    "all solutions of a trigonometric equation": (
        r"$\sin x=\frac{1}{2}$",
        [r"$x=\frac{\pi}{6}+2k\pi, x=\frac{5\pi}{6}+2k\pi$"],
    ),
    "an inequality": (r"$|x-3|<2$", [r"$-2<x-3<2$", r"$1<x<5$"]),
    "a rounded value": (r"$\cos x=0.4$", [r"$x=\cos^{-1}(0.4)$", r"$\approx 1.16$"]),
}


@pytest.mark.parametrize("name", RIGHT)
def test_right_lines_hold(name: str) -> None:
    statement, lines = RIGHT[name]
    assert _follow(statement, *lines) == [HOLDS] * len(lines)


WRONG = {
    "a value with the wrong sign": (r"$f(x)=x^3-12x$", r"توجد قيمة صغرى عندما $x=2$ وهي: $f(2)=16$."),
    "a wrong implicit derivative": (r"$x^2+3y^2=12$", r"$\frac{dy}{dx}=\frac{x}{3y}$"),
    "a sign of i": (r"$(2+3i)(1-i)$", r"$(2+3i)(1-i)=5-i$"),
    "a wrong factor": (r"$x^2-x-6=0$", r"$(x-3)(x-2)=0$"),
    "a wrong root": (r"$x^2-x-6=0$", r"$x=3$ $x=2$"),
    "a wrong limit": (r"$\lim_{x\to 2}\frac{x^2-4}{x-2}$", r"$\lim_{x\to 2}\frac{x^2-4}{x-2}=2$"),
    "a wrong inequality": (r"$|x-3|<2$", r"$1<x<6$"),
    "a value not rounded to its last place": (r"$\cos^{-1}(0.4)$", r"$\cos^{-1}(0.4)\approx 1.18$"),
}


@pytest.mark.parametrize(
    ("statement", "right", "wrong"),
    [
        (
            r"$|z|=3, \text{Arg}(z)=\frac{\pi}{4}$",
            [r"$z=r(\cos\theta+i\sin\theta)$"],
            r"$z=5(\cos\frac{\pi}{4}+i\sin\frac{\pi}{4})$",
        ),
        (r"$a=1$ $b=-6$ $c=5$", [r"$\Delta=b^2-4ac$"], r"$=(-6)^2-7(1)(5)$"),
        (r"أجد زاوية المرجع", [r"$\beta=\pi-\theta$"], r"$=\pi-\frac{8\pi}{9}$"),
    ],
)
def test_a_letter_does_not_take_a_number_that_only_this_line_prints(statement: str, right: list[str], wrong: str) -> None:
    assert _follow(statement, *right, wrong)[-1] is not HOLDS


@pytest.mark.parametrize("name", WRONG)
def test_a_wrong_line_does_not_hold(name: str) -> None:
    assert _follow(*WRONG[name]) == [FAILS]


@pytest.mark.parametrize(
    ("statement", "line"),
    [
        (r"أجد $x$", "أرسم المستقيم."),
        (r"أجد مساحة الحقل", r"$A=xy$"),
        (r"$f(x)=x^2$", r"أختار $x=7$ مثلًا"),
        (r"$x^2$", r"$x^2=\wobble{3}$"),
        (r"$3x+1=7$", r"$\langle 1, 2\rangle=3$"),
    ],
)
def test_what_cannot_be_judged_is_never_called_wrong(statement: str, line: str) -> None:
    assert _follow(statement, line) == [UNCHECKED]


def test_the_reason_is_given() -> None:
    solution = Solution(["", r"$S=2\pi rh$"])
    assert solution.follow("1", r"$S=2\pi rh$").reason
    assert not solution.follow("2", "كلام فقط").has_maths


def test_a_long_division_is_followed_row_by_row() -> None:
    head = r"$\begin{array}{r}x+3 \\ x-1\overline{)x^2+2x-5}\end{array}$"
    rows = [("h", head), ("a", "$x^2-x$"), ("b", "$3x-5$"), ("c", "$3x-3$"), ("d", "$-2$")]
    assert {r.verdict for r in check_division(rows).values()} == {HOLDS}
    rows[3] = ("c", "$3x+3$")
    assert [k for k, r in check_division(rows).items() if r.verdict is FAILS] == ["c"]
