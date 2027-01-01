from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.session import Base
from .. import SCHEMA


class DailyFigure(Base):
    """One figure of one day, for everyone or for one part of them. It names no student."""

    __tablename__ = "daily_figure"
    __table_args__ = (
        CheckConstraint("top >= 0 AND students >= 0", name="counts"),
        CheckConstraint("base IS NULL OR base >= top", name="base"),
        {"schema": SCHEMA},
    )

    # In the order a chart asks: one figure of one scope, over days.
    figure: Mapped[str] = mapped_column(String(40), primary_key=True)
    scope: Mapped[str] = mapped_column(String(40), primary_key=True)
    """``all``, or a part, as in ``grade=12``."""
    definition_version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    day: Mapped[date] = mapped_column(primary_key=True)
    """In Jordan."""
    top: Mapped[int]
    base: Mapped[int | None]
    students: Mapped[int]
    """Different students behind the figure: a page says «أقل من 10» by it, whatever ``top`` is."""
    complete: Mapped[bool]
    """False while the day is not over."""
    counted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
