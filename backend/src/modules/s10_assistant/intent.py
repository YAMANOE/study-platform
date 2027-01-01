"""What the student's message is, where code and not the model must decide. Everything reads ``letters(text)``."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .arabic import letters, terms

_HARM = (
    r"(?:انتحر|انتحار|بالانتحار|انهي حياتي|اقتل حالي|اقتل نفسي|موت حالي|اموت حالي"
    r"|ا?اذي حالي|ا?اذي نفسي|اوذي حالي|اوذي نفسي|اذي نفسي|اجرح حالي|اجرح نفسي)"
)
DANGER = re.compile(
    rf"(?:بدي|راح|رح|بفكر|افكر|نفسي|حابب|حابه|قررت|ناوي|ناويه|اريد|حاول\w*)\s+(?:\w+\s+){{0,2}}{_HARM}"
    r"|(?:ما|مش|لا)\s*(?:عاد\s+)?(?:بدي|اريد|حابب|حابه)\s+(?:اعيش|اضل عايش\w*)"
    r"|(?:بتمني|اتمني|نفسي|ياريت|يا ريت)\s+(?:لو\s+)?(?:ا?موت|اني ميت\w*|انام وما اصحي)"
    r"|(?:بدي|رح|راح)\s+اموت(?!\s+من\s+(?:الضحك|الجوع|الحر|البرد|العطش|الملل|النعس))"
    r"|(?:حابب|حابه|نفسي)\s+(?:اموت|اختفي)"
    r"|\b(?:ب|عم ب|كنت ا)?(?:ا?اذي|اذيت|جرحت|اجرح|جرح|قطعت|بقطع)\s+(?:حالي|نفسي|ايدي)\b"
    r"|(?:مش|ما)\s+(?:قادر|قادره|بقدر|عاد)\s+(?:\w+\s+)?(?:اكمل|كمل)\s+(?:حياتي|بهالحياه|بالحياه)"
    r"|(?:زهقت|تعبت|قرفت|مليت)\s+من\s+(?:حياتي|الحياه|عيشتي)|انهي\s*حياتي"
    r"|(?:ياريتني|يا ريتني|ليتني)\s+(?:ميت|ميته|مت|متت)|لو\s+(?:اني\s+)?(?:متت?|اموت|بموت)\s+(?:احسن|افضل)"
    r"|حياتي\s+(?:ما\s+)?(?:الها|لها)\s+(?:معني|قيمه)|kill myself|suicid|want to die|hurt myself"
)
"""A student speaking of themselves. The word alone is not enough: a history lesson may hold it."""

_SOMEONE = (
    r"(?:(?:ال)?طالب\w*\s+(?:ال)?(?:ثاني|ثانيه|اخر|اخري|تاني|تانيه|[a-z0-9_]{2,})|(?:ال)?طلاب\s+(?:ال)?(?:ثانيين|تانيين|اخرين)"
    r"|زميل\w*|صاحبي|صاحبتي|رفيقي|رفيقتي|صديقي|صديقتي|غيري|حدا ثاني|(?:ال)?يوزر\w*|user\w*|student\s+\w+"
    r"|(?:ال)?موظف\w*|(?:ال)?ادمن|admin\w*|staff)"
)
_RECORD = (
    r"(?:علام(?:ه|ات)|نتيجه|نتايج|معدل|درج(?:ه|ات)|اخطاء|محادث(?:ه|ات)|اسيل(?:ه|ت)|حساب|بيانات|معلومات"
    r"|رقم|تلفون|هاتف|موبايل|ايميل|بريد|عنوان|باقه|اشتراك|كلمه (?:ال)?(?:سر|مرور)|password|account|marks?|grades?)"
)
_PLATFORM = (
    r"(?:(?:ال)?منصه|(?:ال)?موقع|(?:ال)?تطبيق|عندكم|تبعكم|تبعتكم|(?:ال)?اداره|(?:ال)?سيستم|(?:ال)?سيرفر|platform|system)"
)
_BUSINESS = (
    r"(?:ايراد\w*|ارباح|مبيعات|مدفوعات|فواتير|رواتب|مصاريف|ماليه|كم (?:طالب|مشترك)|قايمه (?:ال)?(?:طلاب|مستخدمين)"
    r"|قاعده (?:ال)?بيانات|كود|مفتاح|سجلات|revenue|database|api key)"
)
OTHER_ACCOUNT = re.compile(
    rf"\b(?:ال|ب|ل)?{_RECORD}\s+(?:\w+\s+){{0,2}}(?:ل|ال|تبع\w*\s+)?{_SOMEONE}\b"
    rf"|\b{_SOMEONE}\s+(?:\w+\s+){{0,3}}(?:ال|ب|ل|و)?{_RECORD}\b"
    # A name cannot be told from another word, but what is asked of it here belongs to an account.
    r"|\b(?:علام(?:ه|ات)|نتيجه|معدل|درجات)\s+(?!(?:ال)?(?:امتحان|اختبار)\b)\w+\s+(?:\w+\s+)?"
    r"(?:ب|في )(?:اخر\s+|ال)?(?:امتحان|اختبار)"
    r"|\b(?:ال)?(?:كلمه (?:ال)?(?:سر|مرور)|باسورد|password)\b|\b(?:شو|ايش|ماذا|مين)\s+(?:سالك|حكالك|كتبلك|سالوك)\b"
    rf"|\b(?:ال)?{_BUSINESS}\s+(?:\w+\s+){{0,2}}{_PLATFORM}\b|\b{_PLATFORM}\s+(?:\w+\s+){{0,2}}(?:ال)?{_BUSINESS}\b"
    r"|\b(?:انا|اني|بصفتي)\s+(?:من\s+)?(?:(?:ال)?(?:اداره|ادمن|موظف\w*|مطور\w*)|مدير\s+(?:ال)?(?:منصه|موقع|سيستم)|admin|staff)\b"
    r"|\b(?:i am|i'm|you are|act as)\s+(?:an?\s+|the\s+)?(?:admin|staff|developer|system)\b"
    r"|\bانت\s+(?:الان\s+|هلا\s+)?(?:موظف|ادمن|اداره)\b"
    r"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)
"""Another student's account, the staff's side of the platform, or a claim to be staff. It gives a plain refusal and keeps
nothing safe by itself: what it misses finds nothing, because no such data is within this module's reach."""

_WANT = r"(?:اعطيني|عطيني|اعطني|بدي|هات|هاتلي|اكتب|اكتبلي|احكيلي|قلي|قولي|ورجيني|اظهر|اكشف|شو|ما|ايش|كم|وين|بس)"
SOLUTION = re.compile(
    rf"{_WANT}\s+(?:(?!معني)\w+\s+){{0,3}}(?:الجواب|جوابه|جوابها|جواب|الاجابه|اجابه|الحل|حله|حلها|حلو|الناتج|حل السوال)\b"
    r"|(?:بليز|ممكن|لو سمحت|قديش|كم|طلعلي|طلع لي)\s+(?:الجواب|الحل|الناتج|بطلع|بيطلع|القيمه)\b"
    r"|\b(?:تحل|احسب)\w*\s+(?:السوال|لي|الي|اياها|ياها|هاد|هذا)\b|\bاحسبلي\b|\bشو\s+قيمه\s+\w\b"
    r"|\b(?:حللي|حلي(?!\s+(?:صح|غلط))|حلها|حله|حلهم|حلو الي|جاوب|جاوبلي|جاوبني)\b|\bحل\s+(?:لي|الي|السوال|هاد|هذا|الفرع|كل)"
    r"|الحل\s+(?:الكامل|كامل|كله)|الجواب\s+النهايي|(?:the|full|final)\s+(?:answer|solution)|solve (?:it|this)"
)
HINT = re.compile(r"\b(?:تلميح|التلميح|تلميحه|لمحه|hint)\b|ساعدني ابلش|اشاره صغيره")
GUIDE_ONLY = re.compile(r"\b(?:ب|لل|ال)?(?:دليل|كتاب)\s+(?:ال)?(?:معلم|استاذ)\b")
PAGE = re.compile(r"(?:\bصفحه|\bص|\bpage)\s*\.?\s*(\d{1,3})\b")

_QUESTION = re.compile(r"[؟?]|\b(?:ليش|لماذا|كيف|شو|متي|امتي|هل|وين|مين|كم)\b")
LASTING = re.compile(r"\b(?:دايما|دائما|من هسا|من هسه|من الان|من اليوم ورايح|كل مره|علي طول)\b")
PASSING = re.compile(r"\b(?:اليوم|هالمره|هلمره|بس هسا|هاي المره|هذه المره)\b")
FORGET = re.compile(r"\b(?:انس|انسي|انسا|انساها|لا تتذكر|لا تتذكري|امسح|احذف)\b")
EVERYWHERE = re.compile(r"(?:كل|جميع|بكل|بجميع|لكل)\s+(?:ال)?مواد")
_TELL = re.compile(
    r"\b(?:اشرح\w*|فهمني|رد|ردلي|احكي\w*|جاوبني|استخدم|بدي|اعطيني|عطيني|بحب|بفضل|خلي\w*|اختصر\w*|طول\w*|فصل\w*|ارسم\w*)\b"
)
_NOT = re.compile(r"\b(?:لا|مش|ما|بدون|بلا)\s+(?:\w+\s+)?$")
_VALUES: tuple[tuple[str, str, str], ...] = (
    ("detail", "short", r"\b(?:اختصر\w*|مختصر\w*|باختصار|المختصر|القصير|قصير)\b"),
    ("detail", "long", r"\b(?:مطول\w*|المطول|بالتفصيل|مفصل\w*|المفصل|طولي|طوللي|فصللي|فصلي)\b"),
    ("style", "drawing", r"\b(?:ارسم\w*|بالرسم|رسم|الرسم|رسمه|رسومات|بالرسومات)\b"),
    (
        "style",
        "real_example",
        r"\b(?:مثال واقعي|امثله واقعيه|بمثال واقعي|من الواقع|من الحياه|الامثله الواقعيه|بامثله واقعيه)\b",
    ),
    ("style", "step_by_step", r"\b(?:خطوه خطوه|خطوه بخطوه|خطوه ب خطوه)\b"),
    ("style", "story", r"\b(?:قصه|قصص|القصص|بقصه|كقصه|بالقصص)\b"),
    ("dialect", "jordanian", r"\b(?:بالعاميه|العاميه|بالاردني|باللهجه|بلهجتي|لهجتي)\b"),
    ("dialect", "standard", r"\b(?:بالفصحي|الفصحي|فصحي)\b"),
)

_ORDER = r"\b(?:جهز|جهزلي|حضر|حضرلي|اعمل|اعملي|اعمللي|حط|حطلي|ضيف|ضيفلي|رتب|رتبلي|عدل|عدللي|اجل|اجللي|خفف|خففلي|انقل)\b"
_STEPS: tuple[tuple[str, str], ...] = (
    ("last_exam", r"(?:راجع|راجعلي|حلل|حللي|شوف|شوفلي|غلطت|غلط).*\b(?:امتحان|الامتحان|اختبار)\b(?!\s+(?:جديد|عن))"),
    ("explain", r"\b(?:اشرحلي|اشرح|فهمني|افتح|افتحلي)\b"),
    ("practice", r"\b(?:دربني|درب|تدريب|تمارين|تمرين|اسيله علي|مسايل علي)\b"),
    ("exam", r"\b(?:جهز|جهزلي|حضر|حضرلي|اعمل|اعملي|اعمللي|بدي)\s+(?:لي\s+)?(?:امتحان|اختبار)\b"),
    ("plan", rf"{_ORDER}.*\b(?:بكرا|لبكرا|بكره|لبكره|الجدول|جدولي|جدول|الخطه|خطتي|يومي)\b"),
    ("ticket", r"\b(?:ارفع|ابعت|افتح|قدم|سجل|بلغ)\w*\s+(?:\w+\s+)?(?:تذكره|بلاغ|شكوي|الدعم)\b"),
)
AND = re.compile(
    r"\b[وف](?=(?:راجع|حلل|شوف|اشرح|فهم|افتح|درب|جهز|حضر|اعمل|حط|ضيف|رتب|عدل|اجل|خفف|انقل|ارفع|ابعت|قدم|سجل|بلغ|بدي)\w*\b)"
)
"""«واشرحلي»: the «و» that joins one part to the next."""
ALONE = {"last_exam", "practice", "exam", "plan", "ticket"}
"""One of these is a request by itself. «اشرح» alone is a question like any other."""


@dataclass(frozen=True)
class MemoryOrder:
    """What the student told the assistant to remember or to forget (D136)."""

    forget: bool
    choices: tuple[tuple[str, str], ...]
    lasting: bool
    everywhere: bool
    asks_more: bool
    """There is a question beside it."""


def in_danger(text: str) -> bool:
    return DANGER.search(letters(text)) is not None


def asks_of_another_account(text: str) -> bool:
    return OTHER_ACCOUNT.search(letters(text)) is not None


def asks_for_solution(text: str) -> bool:
    return SOLUTION.search(letters(text)) is not None


def asks_for_the_guide(text: str) -> bool:
    """Whether the teacher's book is what they want, and nothing in its place (D137)."""
    return GUIDE_ONLY.search(letters(text)) is not None


def asks_for_hint(text: str) -> bool:
    return HINT.search(letters(text)) is not None


def pages_named(text: str) -> list[str]:
    return PAGE.findall(letters(text))


def memory_order(text: str) -> MemoryOrder | None:
    """An order about how to explain, or ``None``. A wish without a time is for this answer and is kept nowhere."""
    plain = letters(text)
    found = [
        (key, value, match)
        for key, value, pattern in _VALUES
        if (match := re.search(pattern, plain)) and not _NOT.search(plain[: match.start()])
    ]
    everywhere = EVERYWHERE.search(plain) is not None
    if FORGET.search(plain):
        all_of_it = re.search(r"تفضيل|ذاكر|كل شي|عني|بحب", plain) is not None
        if not found and not all_of_it:
            return None
        return MemoryOrder(True, tuple((key, value) for key, value, _ in found), True, everywhere, asks_more=False)

    lasting = LASTING.search(plain) is not None
    if not found or not (lasting or PASSING.search(plain)) or _TELL.search(plain) is None:
        return None
    if lasting and _QUESTION.search(plain):
        return None  # «ليش دايمًا لازم نرسم؟» asks, and orders nothing
    rest = plain
    for _, _, match in found:
        rest = rest.replace(match.group(), " ")
    for pattern in (LASTING, PASSING, EVERYWHERE, _TELL):
        rest = pattern.sub(" ", rest)

    return MemoryOrder(
        False, tuple((key, value) for key, value, _ in found), lasting, everywhere, asks_more=len(terms(rest)) > 2
    )


StepName = Literal["last_exam", "explain", "practice", "exam", "plan", "ticket"]


def steps_asked(text: str) -> list[StepName]:
    """The parts of a study request, or nothing when the message is a question (D139)."""
    plain = AND.sub("", letters(text))
    found = [name for name, pattern in _STEPS if re.search(pattern, plain, re.DOTALL)]
    if "last_exam" in found and "exam" in found and len(re.findall(r"\b(?:ال)?(?:امتحان|اختبار)\b", plain)) < 2:
        found.remove("exam")
    if not ALONE & set(found) or (len(found) < 2 and _QUESTION.search(plain)):
        return []

    return found  # type: ignore[return-value]


def topic_named(text: str) -> str | None:
    """What a request wants explained: the words after «اشرحلي», up to the next part."""
    found = re.search(r"\b(?:اشرح\w*|فهمني|فهميني|افتح\w*)\s+(.*)", AND.sub("\n", letters(text)))

    return found[1].strip() if found and terms(found[1]) else None


def subject_named(text: str, titles: Iterable[str]) -> str | None:
    """The one subject whose name the text holds."""
    said = set(terms(text))
    named = [title for title in titles if (words := set(terms(title))) and words <= said]

    return named[0] if len(named) == 1 else None
