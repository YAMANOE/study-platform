"""Constants and the wording of consent."""

from datetime import timedelta, timezone
from enum import StrEnum

CONSENT_LINK_CREATED = "ConsentLinkCreated"
CONSENT_GIVEN = "ConsentGiven"
CONSENT_WITHDRAWN = "ConsentWithdrawn"
"""What starts the erasure path of D210, once that is designed."""

LINK_LIFETIME = timedelta(hours=24)
"""D246 says short-lived and gives no number."""

ADULT_AGE = 18
JORDAN_TIME = timezone(timedelta(hours=3))
"""Jordan has kept UTC+3 all year since 2022."""

TOKEN_MAX_LENGTH = 200


class ConsentKind(StrEnum):
    GUARDIAN = "guardian"
    SELF = "self"


class Withdrawer(StrEnum):
    GUARDIAN = "guardian"
    STUDENT = "student"


TEXT_VERSION = "2026-12-30.draft"
"""Change it with every change to the wording: a person agrees to the text they read, and to no other."""

# A draft. D246 asks for a Jordanian lawyer's review before any real student, and D204 has not chosen the hosting.
_WHAT_WE_HOLD = """\
ماذا نجمع: اسم المستخدم والاسم والصف، ورقم هاتف العائلة والبريد الشخصي، والأجهزة المسجلة، وعمل الطالب على المنصة مثل موضعه في \
الدروس وأوراق الحل، ومحادثاته مع المساعد وصور حلوله إذا استعملهما.
لماذا: حتى يدخل الطالب إلى حسابه، ونحفظ عمله، ونقدّم له الشرح والتدريب.
أين تُخزَّن: على خوادم قد تكون خارج الأردن. قد يعالج مزوّدو خدمات ذكاء اصطناعي خارج الأردن جزءًا منها لتقديم الشرح.
سحب الموافقة: ممكن في أي وقت. بعد السحب يبقى الدرس التجريبي فقط متاحًا."""

CONSENT_TEXTS: dict[ConsentKind, str] = {
    ConsentKind.GUARDIAN: f"""{_WHAT_WE_HOLD}
هذه الصفحة لا تعرض علامات الطالب ولا محادثاته.
أنا ولي أمر الطالب، قرأت ما سبق وأوافق عليه.""",
    ConsentKind.SELF: f"""{_WHAT_WE_HOLD}
أتممت 18 سنة، قرأت ما سبق وأوافق عليه.""",
}
