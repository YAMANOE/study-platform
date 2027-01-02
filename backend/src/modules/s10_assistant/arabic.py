"""Arabic text for matching, never for showing: letters unified, light stems, and formulas in one spelling.

Unifying the letters and cutting the common affixes is where lexical search in Arabic gains most; the measurements this
rests on, and ours on two real books, are in ``docs/api-assistant.md``.
"""

import re
import unicodedata
from collections.abc import Sequence
from functools import lru_cache

STRANGE = re.compile(
    "[\u00ad\u0300-\u036f\u061c\u066e\u066f\u0672-\u06d5\u06ee\u06ef\u06fa-\u06ff\u0750-\u077f\u0870-\u08ff\u115f\u1160\u180b-\u180e"
    "\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufb50-\ufd3d\ufd40-\ufdf9\ufdfb-\ufdff\ufe00-\ufe0f\ufe20-\ufe2f\ufe70-\ufeff"
    "\U0001ee00-\U0001eeff\U000e0000-\U000e0fff]"
)
"""What reads as an Arabic letter, as a mark or as nothing, and is none of the letters our books print: presentation forms, the
letters of other languages, marks of other scripts, invisible characters. «ﷺ» is printed in them."""
_ALIKE = {"ٲٳٵ": "ا", "ڤ": "ف", "کڪګگڬڭ": "ك", "یېےێۍۑ": "ي", "ہھەۀۂۃۿ": "ه", "ۆۇۈۉۊۋ": "و"}
_PLAIN: dict[int, str] = {ord(one): letter for some, letter in _ALIKE.items() for one in some}

MARKS = re.compile(
    "[\u00ad\u0610-\u061a\u061c\u064b-\u065f\u0670\u06d6-\u06ed\u0640\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]"
)
LETTERS = {**_PLAIN, **str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})}
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")

WORD = re.compile(r"[ء-ي]+|[a-z]+|\d+(?:\.\d+)?")
FORMULA = re.compile(r"\$([^$]+)\$")
TYPED_FORMULA = re.compile(r"[A-Za-z0-9()\[\]{}|\\^_+\-*/=<>≤≥√.' ]{3,}")
RELATION = re.compile(r"([=≈<>≤≥])")
FRACTION = re.compile(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}")

PREFIXES = ("وبال", "وال", "فال", "بال", "كال", "ولل", "لل", "ال", "و")
SUFFIXES = ("تهم", "ها", "هم", "ان", "ات", "ون", "ين", "يه", "ته", "ه", "ي", "ا")

STOP = frozenset(
    """في من على عن الى ان انه انها هو هي هم ما ماذا هل او ثم مع هذا هذه ذلك تلك التي الذي كل كان كانت قد لا لم لن اي كيف
    لماذا متي اين بين عند بعد قبل حتي اذا كما ايضا حيث وهو وهي منها منه فيها فيه عليها عليه له لها به بها
    شو ايش ليش كيف وين هون هاي هاد هاظ هاي هيك يعني بدي بدنا ممكن لو سمحت اشرح اشرحلي احكيلي قلي قولي فهمني مش مو
    يلي اللي عشان كمان شوي هلا هسا انا انت احنا وصار صار كانو فش في اعطيني عطيني بصير بتصير لما مين قديش كم شي اشي
    اجد احدد ابين اوضح افسر مما ياتي الاتي الاتيه التالي السوال سوال صفحه الصفحه كتاب الكتاب درس الدرس""".split()
)
"""Words that say nothing about the subject, in the book's language and in the student's."""


@lru_cache(maxsize=4_096)
def _plain(one: str, instead: str) -> str:
    """A character as the plain letters it stands for, ``instead`` of an invisible one."""
    if one == "ﷺ":
        return one
    if unicodedata.category(one) == "Cf" or one in "\u115f\u1160\u3164":
        return instead

    return "".join(
        part for part in unicodedata.normalize("NFKC", one).translate(_PLAIN) if unicodedata.category(part) not in ("Mn", "Me")
    )


def readings(text: str) -> list[tuple[str, Sequence[int]]]:
    """The text as a search has to read it, with the place in the text each character came from.

    Strange characters stand for plain ones. An invisible one may join two words or cut one, so the text is read twice: once
    without it, and once with a space for it.
    """
    if not STRANGE.search(text):
        return [(text, range(len(text)))]
    found: list[tuple[str, Sequence[int]]] = []
    for instead in ("", " "):
        plain = [(part, at) for at, one in enumerate(text) for part in _plain(one, instead)]
        found.append(("".join(part for part, _ in plain), [at for _, at in plain]))

    return found if found[0] != found[1] else found[:1]


def letters(text: str) -> str:
    """The text without marks, with one shape for each letter and Western digits."""
    plain = MARKS.sub("", unicodedata.normalize("NFKC", text).replace("ﷺ", " "))

    return plain.translate(LETTERS).translate(DIGITS).lower()


@lru_cache(maxsize=65_536)
def stem(word: str) -> str:
    """A light stem: one common prefix and up to two common suffixes, while three letters stay."""
    if not "ء" <= word[0] <= "ي":
        return word
    for prefix in PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 3:
            word = word[len(prefix) :]
            break
    else:
        # «لراديان», and the «ب» that opens a verb or a place in speech. Cut in the book's words too, so they still meet.
        if word[0] in "لب" and len(word) >= 5:
            word = word[1:]
    for _ in range(2):
        for suffix in SUFFIXES:
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[: -len(suffix)]
                break

    return word


def formula_key(formula: str) -> str:
    r"""One spelling for a formula, so that ``\frac{a}{b}`` and ``a/b`` are the same."""
    text = formula.translate(DIGITS)
    while (simpler := FRACTION.sub(r"((\1)/(\2))", text)) != text:
        text = simpler
    text = re.sub(r"\\(?:text|mathrm)\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\(?:left|right|displaystyle|quad|,|;|!|:)", "", text)
    text = text.replace(r"\times", "*").replace(r"\cdot", "*").replace(r"\leq", "≤").replace(r"\geq", "≥").replace("−", "-")
    text = text.replace(r"\sqrt", "√").replace(r"\pi", "π").replace(r"\degree", "°").replace(r"\circ", "°").replace("\\", "")
    # A power's braces and a single term's brackets are only one way of writing it.
    text = re.sub(r"[{}\s$&~^]", "", text)

    text = re.sub(r"\((-?[A-Za-z0-9.√π]+)\)", r"\1", text).lower()
    text = re.sub(r"\((\([^()]*\))\)", r"\1", text)

    return "".join(part if RELATION.fullmatch(part) else _unwrapped(part) for part in RELATION.split(text))


def _unwrapped(side: str) -> str:
    """One side of a relation without a pair of brackets around all of it, unless it is a point or an interval."""
    if not (side.startswith("(") and side.endswith(")")):
        return side
    depth = 0
    for at, letter in enumerate(side):
        depth += (letter == "(") - (letter == ")")
        if depth == 0 and at < len(side) - 1 or depth == 1 and letter == ",":
            return side

    return side[1:-1]


def _formula_terms(formula: str) -> list[str]:
    key = formula_key(formula)
    if len(key) < 3:
        return []

    # Four letters at a time, so a part of a formula finds the whole.
    return [f"={key}", *(f"~{key[i : i + 4]}" for i in range(max(len(key) - 3, 1)))]


def terms(text: str, *, typed: bool = False) -> list[str]:
    """What a text is found by. ``typed`` is for a student's own words, where a formula has no dollar signs."""
    found: list[str] = []

    def take(match: re.Match[str]) -> str:
        found.extend(_formula_terms(match.group(1)))
        return f" {match.group(1)} "

    rest = FORMULA.sub(take, text)
    if typed and not FORMULA.search(text):
        for run in TYPED_FORMULA.findall(text.translate(DIGITS)):
            if re.search(r"[=^+*/√|\\]|\d[a-z]|[a-z]\(", run, re.IGNORECASE):
                found.extend(_formula_terms(run))
    words = WORD.findall(letters(rest))

    return found + [stem(word) for word in words if word not in STOP and (len(word) > 1 or word.isdigit())]
