"""The scheduled end of attempts nobody came back to (D130)."""

from ...infrastructure.taskiq.brokers import default_broker
from ...infrastructure.taskiq.deps import get_taskiq_session_factory
from .clock import current_time
from .service import submit_due

SUBMIT_CRON = "* * * * *"
"""When it runs changes nothing: the receipt carries the moment the time ran out, and no answer is taken after it."""


@default_broker.task(task_name="exams:submit_due", schedule=[{"cron": SUBMIT_CRON}])
async def submit_due_attempts() -> int:
    """Hand in what ran out of time, and answer how many attempts that was."""
    return await submit_due(get_taskiq_session_factory(), current_time())
