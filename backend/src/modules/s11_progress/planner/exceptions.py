"""Plan errors. The ones a student can meet carry an Arabic ``message`` to show as it is."""

import uuid
from typing import Any

from ...common.exceptions import ResourceExistsError, ResourceNotFoundError, ValidationError


class TaskNotFoundError(ResourceNotFoundError):
    """Also for another student's task."""

    public_detail = "No such task."
    code = "plan_task_not_found"


def clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


class TimeTakenError(ResourceExistsError):
    """Two things never stand at one hour, and a protected time is taken too (D143)."""

    public_detail = "Something else is planned at this time."
    code = "plan_time_taken"

    def __init__(self, name: str, until: int, task_id: uuid.UUID | None = None) -> None:
        super().__init__("time taken")
        self.extra = {
            "message": f"هذا الوقت فيه {name} حتى {clock(until)}.",
            "task_id": str(task_id) if task_id else None,
        }


class TimePastError(ValidationError):
    public_detail = "This time has passed."
    code = "plan_time_past"

    def __init__(self) -> None:
        super().__init__("time past")
        self.extra = {"message": "هذا الوقت مضى. اختر وقتًا قادمًا."}


class TaskChangedError(ResourceExistsError):
    """The task is at a later version (D212). The answer carries it."""

    public_detail = "The task changed since it was read."
    code = "plan_task_changed"

    def __init__(self, task: dict[str, Any]) -> None:
        super().__init__("task changed")
        self.extra = {"message": "تغيّرت هذه المهمة من مكان آخر. هذه آخر حالة لها.", "task": task}


class TaskDoneError(ResourceExistsError):
    public_detail = "A finished task stays in its place."
    code = "plan_task_done"

    def __init__(self) -> None:
        super().__init__("task done")
        self.extra = {"message": "هذه المهمة منجزة، وتبقى في مكانها."}


class NothingToUndoError(ResourceExistsError):
    public_detail = "There is no change to take back."
    code = "plan_nothing_to_undo"

    def __init__(self) -> None:
        super().__init__("nothing to undo")
        self.extra = {"message": "لا يوجد تغيير يمكن التراجع عنه."}


class TooManyTasksError(ResourceExistsError):
    public_detail = "The plan holds no more open tasks."
    code = "plan_full"

    def __init__(self) -> None:
        super().__init__("too many tasks")
        self.extra = {"message": "في خطتك مهام كثيرة لم تنتهِ. أنجز بعضها أو احذفه أولًا."}


class SettingsChangedError(ResourceExistsError):
    public_detail = "The settings changed since they were read."
    code = "plan_settings_changed"

    def __init__(self) -> None:
        super().__init__("settings changed")
        self.extra = {"message": "تغيّرت أوقاتك من مكان آخر. افتح الصفحة من جديد لتراها."}


class PreviewStaleError(ResourceExistsError):
    """What is applied is what was seen (D144). The student looks again."""

    public_detail = "The plan would no longer be the one that was shown."
    code = "plan_preview_stale"

    def __init__(self) -> None:
        super().__init__("preview stale")
        self.extra = {"message": "تغيّر شيء منذ أن رأيت المعاينة. هذه معاينة جديدة، راجعها ثم اعتمدها."}


class EmptyPlanError(ValidationError):
    public_detail = "Nothing fits in these hours."
    code = "plan_empty"

    def __init__(self) -> None:
        super().__init__("empty plan")
        self.extra = {"message": "لا يتّسع هذا الوقت لأي جلسة. زد وقت تفرّغك أو حدّك اليومي."}
