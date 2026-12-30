"""The hourly sweep of sign-ups nobody finished: they hold a phone, an email and a password digest."""

from datetime import UTC, datetime

from ....infrastructure.taskiq.brokers import default_broker
from ....infrastructure.taskiq.deps import get_taskiq_session_factory
from .service import forget_the_old

SWEEP_CRON = "23 * * * *"


@default_broker.task(task_name="signups:forget", schedule=[{"cron": SWEEP_CRON}])
async def forget_old_signups() -> int:
    return await forget_the_old(get_taskiq_session_factory(), datetime.now(UTC))
