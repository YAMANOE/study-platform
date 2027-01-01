"""The scheduled count of the daily figures."""

from datetime import UTC, datetime

from ....infrastructure.taskiq.brokers import default_broker
from ....infrastructure.taskiq.deps import get_taskiq_session_factory
from .service import count_due

COUNT_CRON = "*/15 * * * *"


@default_broker.task(task_name="figures:count", schedule=[{"cron": COUNT_CRON}])
async def count_figures() -> int:
    return await count_due(get_taskiq_session_factory(), datetime.now(UTC))
