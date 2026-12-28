"""The scheduled delivery of every module's events."""

from ...infrastructure.taskiq.brokers import default_broker
from ...infrastructure.taskiq.deps import get_taskiq_session_factory
from ...wiring.events import EVENT_HANDLERS, LEDGERS
from .events import dispatch_pending

DISPATCH_CRON = "* * * * *"
"""Once a minute, the shortest step a cron line has."""


@default_broker.task(task_name="outbox:dispatch", schedule=[{"cron": DISPATCH_CRON}])
async def dispatch_outboxes() -> int:
    """Deliver what each module left unsent, and answer how many events were sent."""
    sent = 0
    for ledger in LEDGERS:
        report = await dispatch_pending(get_taskiq_session_factory(), ledger, EVENT_HANDLERS)
        sent += report.sent

    return sent
