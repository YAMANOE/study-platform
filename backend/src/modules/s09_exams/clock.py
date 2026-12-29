"""The clock of one attempt (D130). It lives here and never in the browser, and reads no other clock than ``now``.

The time left is worked out from what happened, each time it is asked for: when the paper was handed over, when the
student's connection was lost, and when the platform failed. Nothing is added to or taken from a stored number, so a
fault recorded later, or a request that arrives twice, cannot be counted twice.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends

Span = tuple[datetime, datetime]

_NONE = timedelta(0)


def current_time() -> datetime:
    return datetime.now(UTC)


NowDep = Annotated[datetime, Depends(current_time)]
"""When the request arrived. The tests put a clock of their own here."""


@dataclass(frozen=True)
class Clock:
    remaining: timedelta
    allowance_left: timedelta
    ended_at: datetime | None
    """The moment the time ran out, or ``None`` while there is some left."""


def _covers(spans: Collection[Span], start: datetime, end: datetime) -> bool:
    return any(first <= start and end <= last for first, last in spans)


def read_clock(
    *,
    started_at: datetime,
    duration: timedelta,
    allowance: timedelta,
    outages: Collection[Span],
    faults: Collection[Span],
    now: datetime,
) -> Clock:
    """Follow the attempt from its start to ``now``.

    A fault of the platform stops the clock for all of its length and takes nothing from the allowance, even where the
    student was offline too. A lost connection stops it while there is allowance left, and then it runs again.
    """
    remaining, left = duration, allowance
    moments = {started_at, max(now, started_at)}
    for span in (*outages, *faults):
        moments.update(moment for moment in span if started_at < moment < now)
    ordered = sorted(moments)

    for start, end in zip(ordered, ordered[1:], strict=False):
        length = end - start
        if _covers(faults, start, end):
            continue
        if _covers(outages, start, end):
            stopped = min(length, left)
            left -= stopped
            start, length = start + stopped, length - stopped
        if length >= remaining:
            return Clock(_NONE, left, start + remaining)
        remaining -= length

    return Clock(remaining, left, None)
