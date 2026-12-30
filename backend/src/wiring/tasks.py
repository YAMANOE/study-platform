"""The modules whose background tasks the worker registers."""

TASK_MODULES: tuple[str, ...] = (
    "src.infrastructure.taskiq.email",
    "src.modules.common.tasks",
    "src.modules.s01_identity.signup.tasks",
    "src.modules.s09_exams.tasks",
)
