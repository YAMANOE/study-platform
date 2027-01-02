"""What each figure counts. A figure opens to its definition (D178), and a changed one gets the next version.

Every figure leaves out accounts that are not real students. ``base`` is what ``top`` is divided by; a plain count has none.
"""

from dataclasses import dataclass
from enum import StrEnum


class Figure(StrEnum):
    ACCOUNTS_NEW = "accounts_new"
    STUDENTS_ACTIVE = "students_active"
    STUDENTS_ANSWERING = "students_answering"
    LESSONS_STARTED = "lessons_started"
    LESSONS_COMPLETED = "lessons_completed"
    LESSONS_COMPLETED_IN_7_DAYS = "lessons_completed_in_7_days"


@dataclass(frozen=True)
class Definition:
    version: int
    unit: str
    top: str
    base: str | None = None
    while_open: bool = False
    """Whether it is counted for a day that is not over. The others need the lessons, which are worked out once a day."""


DEFINITIONS: dict[Figure, Definition] = {
    Figure.ACCOUNTS_NEW: Definition(1, "طالب", "حسابات أُنشئت في اليوم", while_open=True),
    Figure.STUDENTS_ACTIVE: Definition(
        1,
        "طالب",
        "طلاب فتحوا صفحة أو تحرّكوا في شرح أو حفظوا ورقة حل أو أجابوا عن سؤال في اليوم. الدخول وحده لا يُحسب، ولا الامتحان "
        "ولا سؤال المساعد بعد، ولا من لا موافقة له",
        while_open=True,
    ),
    Figure.STUDENTS_ANSWERING: Definition(
        1, "طالب", "من الطلاب النشطين، من أجاب عن سؤال أو حفظ حلًّا على ورقة", "الطلاب النشطون في اليوم", while_open=True
    ),
    Figure.LESSONS_STARTED: Definition(1, "طالب × درس", "دروس بدأها طلاب في اليوم"),
    Figure.LESSONS_COMPLETED: Definition(1, "طالب × درس", "دروس أكملها طلاب في اليوم"),
    Figure.LESSONS_COMPLETED_IN_7_DAYS: Definition(
        1, "طالب × درس", "ما أُكمل منها خلال سبعة أيام من بدئه", "الدروس التي بدأت في هذا اليوم"
    ),
}
