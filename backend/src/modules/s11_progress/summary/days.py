"""Days on the student's wall in Jordan, never UTC."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from ...common.exceptions import ValidationError
from ..planner.constants import JORDAN, MAX_DAYS_READ


class SummaryDaysError(ValidationError):
    public_detail = f"Ask for at most {MAX_DAYS_READ} days, the first one first, or for none."
    code = "summary_days"


def midnight(day: date) -> datetime:
    return datetime.combine(day, time(), JORDAN)


@dataclass(frozen=True)
class Days:
    """From the first to the last, both among them."""

    first: date
    last: date

    @classmethod
    def ending(cls, last: date, count: int) -> "Days":
        return cls(last - timedelta(days=count - 1), last)

    @classmethod
    def asked(cls, first: date | None, last: date | None, today: date) -> "Days":
        """The seven days that end today when neither is named.

        Raises:
            SummaryDaysError: Only one is, or they are too many, or the wrong way round.
        """
        if first is None and last is None:
            return cls.ending(today, 7)
        # The years: the first and the last days a date can name have no midnight before or after them in UTC.
        if first is None or last is None or first.year < 2000 or last.year > 2200:
            raise SummaryDaysError("days")
        if not 0 <= (last - first).days < MAX_DAYS_READ:
            raise SummaryDaysError("days")
        return cls(first, last)

    def __len__(self) -> int:
        return (self.last - self.first).days + 1

    def __iter__(self) -> Iterator[date]:
        return (self.first + timedelta(days=index) for index in range(len(self)))

    def before(self) -> "Days":
        """As many days, just before."""
        return Days.ending(self.first - timedelta(days=1), len(self))

    def stretches(self, length: int) -> list["Days"]:
        return [
            Days(self.first + timedelta(days=start), self.first + timedelta(days=start + length - 1))
            for start in range(0, len(self), length)
        ]

    @property
    def span(self) -> tuple[datetime, datetime]:
        """The moments: from the first, and up to, not including, the second."""
        return midnight(self.first), midnight(self.last + timedelta(days=1))
