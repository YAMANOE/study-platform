"""The three plans and the 61 features, row by row from ``docs/plan/Student-Plans-AR.md`` (D194, D251).

The titles and references are the file's own words, and ``tests/unit/s04_entitlements/test_catalogue.py`` compares
the two. A key never changes once an endpoint is guarded by it, whatever happens to the title.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum


class Plan(StrEnum):
    BASIC = "basic"
    PLUS = "plus"
    PRO = "pro"

    @property
    def label(self) -> str:
        return self.value.capitalize()

    def includes(self, other: "Plan") -> bool:
        """Each plan holds everything the ones before it do."""
        ranks = list(Plan)

        return ranks.index(self) >= ranks.index(other)


class Unit(StrEnum):
    """What one use of a counted service is (26-Finance.md, D196)."""

    IMAGE = "image"
    REPLY = "reply"
    REVIEW = "review"
    MINUTE = "minute"
    PAGE = "page"


@dataclass(frozen=True)
class FixedLimit:
    """A number the plan file gives, the same in every plan. The module that owns the thing counted enforces it."""

    maximum: int
    per: str


@dataclass(frozen=True)
class Feature:
    key: str
    section: str
    plan: Plan
    """The lowest plan that opens it."""
    title: str
    references: str
    fixed_limits: tuple[FixedLimit, ...] = ()
    unit: Unit | None = None
    """Set when use is counted against a quota that starts again with each period."""


BOOK = "الكتاب والدراسة"
VIDEO = "الفيديو والسبورة"
PRACTICE = "التدريب والتقييم"
PLANNING = "متابعة الطالب والتخطيط"
RIGHTS = "حقوق مشتركة"

_BASIC, _PLUS, _PRO = Plan.BASIC, Plan.PLUS, Plan.PRO

_ROWS: tuple[Feature, ...] = (
    Feature(
        "book.library",
        BOOK,
        _BASIC,
        "جميع مواد الصف والمسار في «موادي» وكتابا الطالب والتمارين بفهرسين مستقلين",
        "D2–D4, D9, D14, D54–D55",
    ),
    Feature(
        "book.full_page",
        BOOK,
        _BASIC,
        "الصفحة أو الصفحتان كاملتان مع الفروع والرسوم المتعددة والمشتركة",
        "D16, D18–D21, D45, D179",
    ),
    Feature("book.search", BOOK, _BASIC, "البحث بالمادة والكتاب والصفحة والسؤال والعودة للمرجع المطابق", "D47–D48, D137"),
    Feature(
        "book.photo_search",
        BOOK,
        _BASIC,
        "تصوير السؤال أو رسمته للعثور على الأصل، مع استيضاح المطابقات المتعددة",
        "D49",
        unit=Unit.IMAGE,
    ),
    Feature(
        "book.saved_place",
        BOOK,
        _BASIC,
        "اختيار نقطة البداية وحفظ موضع كل كتاب ونقل الملاحظات والتظليل عند ثبوت التطابق",
        "D50–D51, D121",
    ),
    Feature("book.open_activity", BOOK, _BASIC, "فتح النشاط من مكانه وطرق الحل المرجعية المتعددة", "D24–D25, D27, D101"),
    Feature(
        "book.lesson_end",
        BOOK,
        _BASIC,
        "صفحة الختام بمدخل الملخص والخريطة والاختبار الذاتي والامتحان وأسئلة السنوات",
        "D120, D124–D127",
    ),
    Feature("book.summary_and_map", BOOK, _BASIC, "الملخص الشامل والخريطة الذهنية التفاعلية والرجوع إلى موضع الفكرة", "D127"),
    Feature("book.past_questions", BOOK, _BASIC, "أرشيف أسئلة السنوات وسجل المحاولات", "D124"),
    Feature("book.red_sheet", BOOK, _BASIC, "الورقة الحمراء للحفظ والتغطية المقترحة وتعديل مواضعها وحفظها", "D34–D36, D64"),
    Feature("book.text_help", BOOK, _BASIC, "تحديد الدليل في النص وترجمة الإنجليزية حسب السياق وتبسيط العربية", "D32, D65"),
    Feature("book.physics_values", BOOK, _BASIC, "تجربة تغيير معطيات الفيزياء وتوقع النتيجة وعرض الأثر", "D29"),
    Feature("book.atom_counter", BOOK, _BASIC, "عدّاد الذرات في الكيمياء أثناء التدريب عند الطلب", "D30"),
    Feature("book.biology_labels", BOOK, _BASIC, "التدريب على أسماء أجزاء الرسم ووظائفها في الأحياء", "D31"),
    Feature("book.history_order", BOOK, _BASIC, "ترتيب أحداث التاريخ وربط الحدث بسببه", "D33"),
    Feature("book.class_preparation", BOOK, _PLUS, "التحضير الشخصي للحصة وبطاقة سؤال المعلّم", "D122"),
    Feature(
        "video.recorded",
        VIDEO,
        _BASIC,
        "فيديوهات الشرح المسجلة وشخصية المادة وصوتها والمقدمة القابلة للتخطي",
        "D7, D20–D21, D180–D182",
    ),
    Feature(
        "video.board_sync",
        VIDEO,
        _BASIC,
        "تزامن السبورة والصوت والكتابة والتوقف والاستئناف والضغط أو التحديد بالقلم",
        "D17, D184–D185",
    ),
    Feature(
        "video.pauses", VIDEO, _BASIC, "الوقفات الاختيارية داخل الفيديو ومراجعة خطوة و«حلّ لحالك» والعودة للدرس", "D180, D184"
    ),
    Feature("video.what_is_this", VIDEO, _BASIC, "شرح «شو هاي؟» المحفوظ عند تطابق العنصر والسياق", "D17, D185–D186"),
    Feature(
        "video.change_values",
        VIDEO,
        _BASIC,
        "تغيير القيم والحركة والمقارنة ضمن قالب مفحوص دون إنشاء فيديو جديد",
        "D29, D184–D185",
    ),
    Feature(
        "video.follow_up_question",
        VIDEO,
        _PLUS,
        "سؤال متابعة كتابي مفتوح وشرح بديل مخصص للسياق",
        "D138, D183, D185",
        unit=Unit.REPLY,
    ),
    Feature(
        "video.voice_dialogue",
        VIDEO,
        _PRO,
        "حوار صوتي مباشر عن المشهد والتبديل بين الكلام والكتابة",
        "D138, D185",
        unit=Unit.MINUTE,
    ),
    Feature("mathlab.sheet", VIDEO, _BASIC, "ورقة MathLab والقلم والرسم وإكمال الحل يدويًا مع حفظ السؤال", "D26, D104–D105"),
    Feature(
        "mathlab.draft",
        VIDEO,
        _BASIC,
        "حفظ المسودة والتراجع واستعادة آخر عمل محفوظ بعد عودة الاتصال أو نقل الجهاز",
        "D107, D109, D122, D160",
    ),
    Feature(
        "mathlab.approved_answer",
        VIDEO,
        _BASIC,
        "عرض الإجابة المعتمدة ومصدرها وخطواتها وتفسير البدائل عند السماح",
        "D97–D99, D137",
    ),
    Feature(
        "mathlab.read_steps",
        VIDEO,
        _PLUS,
        "قراءة خطوات الحل المكتوبة وتأكيد الرموز الملتبسة والتحقق من الطرق البديلة",
        "D102–D108, D112",
    ),
    Feature(
        "mathlab.review_steps",
        VIDEO,
        _PLUS,
        "مراجعة سطر أو الحل كله وتفسير أول خطأ وأثر التعديل وفصل الشطب والحساب الجانبي",
        "D106–D108, D112",
        unit=Unit.REVIEW,
    ),
    Feature(
        "mathlab.paper_solution",
        VIDEO,
        _PRO,
        "تصوير حل ورقي أو رفعه من عدة صفحات وربطه بالفرع عبر رمز مؤقت والتعليق عليه وتصحيحه",
        "D26, D110–D111",
        unit=Unit.PAGE,
    ),
    Feature(
        "practice.question_bank",
        PRACTICE,
        _BASIC,
        "بنك أسئلة المنصة بعمق وتسلسل بنوك المعلّمين مع تنويع التطبيقات ومنع إعادة السؤال نفسه",
        "D6, D66–D76, D85, D116, D119, D172",
    ),
    Feature(
        "practice.hints",
        PRACTICE,
        _BASIC,
        "تلميحات التدريب المتاحة ضمن الحد المعتمد، تلميحان للسؤال كحد أقصى",
        "D93–D96",
        (FixedLimit(2, "question"),),
    ),
    Feature("practice.similar_question", PRACTICE, _BASIC, "سؤال مشابه للجميع في التدريب", "D100"),
    Feature("practice.foundations", PRACTICE, _BASIC, "مكتبة التأسيس وأمثلة المهارات المشتركة وتمارينها", "D5, D60–D62"),
    Feature("practice.placement_test", PRACTICE, _BASIC, "اختبار البداية الاختياري", "D11, D121"),
    Feature(
        "practice.diagnosis",
        PRACTICE,
        _PLUS,
        "تشخيص مستمر وردّ التعثر إلى مهارة سابقة ومسار تأسيسي حسب الحاجة",
        "D10–D13, D56–D64",
    ),
    Feature(
        "practice.adaptive", PRACTICE, _PLUS, "التدريب المتكيّف وتخصيص عدد التطبيقات وتشخيص الأخطاء المفاهيمية", "D76, D83–D87"
    ),
    Feature(
        "practice.self_test",
        PRACTICE,
        _BASIC,
        "اختبار النفس والتصحيح بعد التسليم الكامل وفلاتر النتائج حسب الفكرة والتدرب على الأخطاء",
        "D125–D126",
    ),
    Feature(
        "practice.thinking",
        PRACTICE,
        _BASIC,
        "أنشطة التفكير T07–T18 من فهم المطلوب إلى بناء المسألة وتحدّي الطريقة الأقصر",
        "D128",
    ),
    Feature(
        "practice.weekly_challenge", PRACTICE, _PLUS, "ترشيح نشاط تفكير مخصص والتحدي الأسبوعي الفردي حسب المستوى", "D128–D129"
    ),
    Feature(
        "exam.scopes", PRACTICE, _BASIC, "امتحانات الدرس والوحدة والنطاق المخصص والمحاكاة الوزارية ونموذج مكافئ", "D130–D131"
    ),
    Feature(
        "exam.session",
        PRACTICE,
        _BASIC,
        "امتحان ثابت اختيار من متعدد وتوقيت وحفظ وتنقل وعلامات مراجعة ومسودة بلا مساعدة",
        "D130–D133",
    ),
    Feature(
        "exam.results",
        PRACTICE,
        _BASIC,
        "نتائج فورية بعد التسليم وسجل «امتحاناتي» والفلاتر والمقارنة والشريط الزمني",
        "D134–D135",
    ),
    Feature("exam.personal_advice", PRACTICE, _PLUS, "نصيحة شخصية بعد الامتحان مبنية على المحاولة", "D135"),
    Feature(
        "progress.record", PLANNING, _BASIC, "سجل التقدم والنتائج مع فصل تقدم المدرسة والتعلم الخارجي عن الإتقان", "D87, D140"
    ),
    Feature("assistant.memory", PLANNING, _PLUS, "ذاكرة تعليمية لكل مادة وتعديل التفضيلات والتفصيل واللهجة", "D136"),
    Feature("assistant.explain_back", PLANNING, _PLUS, "«خلّيني أشرحلك» كتابةً مع ملاحظات على الفهم", "D138"),
    Feature("assistant.explain_back_voice", PLANNING, _PRO, "«خلّيني أشرحلك» بالصوت", "D138"),
    Feature("assistant.study_request", PLANNING, _PLUS, "تنفيذ طلب دراسي مركّب بالكتابة ضمن الصلاحيات", "D139"),
    Feature("assistant.voice_requests", PLANNING, _PRO, "تنفيذ الطلبات وإعداد الجدول بالصوت", "D139, D144"),
    Feature(
        "progress.mastery", PLANNING, _PLUS, "تحليل إتقان كل فكرة ودفتر الأخطاء التلقائي ولوحة الجاهزية للامتحان", "D140–D142"
    ),
    Feature("plan.manual_week", PLANNING, _BASIC, "تنظيم يدوي للأسبوع وفتح مهمة اليوم من موضعها", "D54, D121, D144"),
    Feature(
        "plan.smart",
        PLANNING,
        _PLUS,
        "خطة ذكية وتوزيع تلقائي بإذن و«خفّف يومي» ومعاينة التغييرات وخطة طوارئ الامتحان",
        "D143–D145",
    ),
    Feature("assistant.voice_review", PLANNING, _PRO, "مراجعة صوتية تفاعلية أثناء الاتصال مع حفظ موضع العودة للكتاب", "D146"),
    Feature(
        "plan.notifications", PLANNING, _BASIC, "تنبيهات الدراسة المتاحة والملخص اليومي وتفضيلات التوقيت والهدوء", "D147–D149"
    ),
    Feature(
        "rights.support", RIGHTS, _BASIC, "الدعم والتذاكر ومتابعة البلاغ والتحقق الفردي من الحل", "D38–D39, D173–D174, D192"
    ),
    Feature("rights.corrections", RIGHTS, _BASIC, "تصحيح الخلل المثبت في المحتوى والنتائج وحفظ المحاولة", "D43, D113–D114"),
    Feature("rights.account", RIGHTS, _BASIC, "الحساب الشخصي واستعادة الوصول واستبدال الرمز", "D150, D157–D159"),
    Feature(
        "rights.devices",
        RIGHTS,
        _BASIC,
        "إدارة ثلاثة أجهزة مسجلة وجلسة دراسة نشطة واحدة وحماية البيانات والمحتوى",
        "D109, D122–D123, D160–D162",
        (FixedLimit(3, "registered_devices"), FixedLimit(1, "active_study_sessions")),
    ),
    Feature("rights.other_coverage", RIGHTS, _BASIC, "استمرار التغطية الأخرى السارية مع استقلال اشتراك المدرسة", "D153–D156"),
    Feature("rights.phone_first", RIGHTS, _BASIC, "واجهة تبدأ بالهاتف وإجراء رئيسي واضح وعودة تحفظ الموضع", "D187–D188"),
    Feature(
        "rights.study_continues",
        RIGHTS,
        _BASIC,
        "استمرار الكتب والفيديو والتدريب عند بلوغ حد خدمة شخصية حتى انتهاء الاشتراك",
        "D193",
    ),
)

FEATURES: Mapping[str, Feature] = {feature.key: feature for feature in _ROWS}

PERIOD_QUOTAS: Mapping[tuple[Plan, str], int] = {}
"""How much of a counted feature one period holds, by plan and feature key.

Empty, because no document gives a number: a quota comes from the price (D245), and the price is not set. The sizes in
26-Finance.md are marked as trial only. Until a number is here, use is counted and not capped, which is what measuring
it needs (D195). Nothing may be sold before then (D245).
"""


def feature_of(key: str) -> Feature:
    """The feature called ``key``.

    Raises:
        ValueError: No feature has this key. A mistake in the code, so it shows when the route is declared.
    """
    try:
        return FEATURES[key]
    except KeyError:
        raise ValueError(f"Unknown feature: {key}") from None


def features_in(plan: Plan) -> frozenset[str]:
    """The keys of what ``plan`` opens."""
    return frozenset(key for key, feature in FEATURES.items() if plan.includes(feature.plan))
