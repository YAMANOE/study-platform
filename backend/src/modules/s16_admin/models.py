from datetime import datetime

from sqlalchemy import DDL, BigInteger, CheckConstraint, DateTime, Identity, Index, String, event, func, text
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from . import SCHEMA
from .constants import ACTION_MAX_LENGTH, ACTOR_MAX_LENGTH, DETAIL_MAX_LENGTH, DEVICE_MAX_LENGTH, REASON_MAX_LENGTH


class AdminAction(Base):
    """Something done, or tried, through the administration: who, what, on what, why and when (D150, D165, D208).

    It refers to people by id and never holds their names. The database refuses to change or delete a row.
    """

    __tablename__ = "admin_action"
    __table_args__ = (
        CheckConstraint("actor_kind IN ('staff', 'agent')", name="actor_kind"),
        CheckConstraint("outcome IN ('done', 'refused')", name="outcome"),
        CheckConstraint("(target_kind IS NULL) = (target_id IS NULL)", name="target"),
        Index("ix_admin_action_target", "target_kind", "target_id", "position"),
        Index("ix_admin_action_actor", "actor_kind", "actor_id", "position"),
        Index("ix_admin_action_action", "action", "position"),
        Index("ix_admin_action_refused", "position", postgresql_where=text("outcome = 'refused'")),
        {"schema": SCHEMA},
    )

    position: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, init=False)
    actor_kind: Mapped[str] = mapped_column(String(10))
    actor_id: Mapped[str] = mapped_column(String(ACTOR_MAX_LENGTH))
    action: Mapped[str] = mapped_column(String(ACTION_MAX_LENGTH))
    """The name of the permission it takes."""
    outcome: Mapped[str] = mapped_column(String(10))
    target_kind: Mapped[str | None] = mapped_column(String(20), default=None)
    target_id: Mapped[str | None] = mapped_column(String(64), default=None)
    detail: Mapped[str | None] = mapped_column(String(DETAIL_MAX_LENGTH), default=None)
    """Which one of the things the action can do: a plan, a decision."""
    reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH), default=None)
    device: Mapped[str | None] = mapped_column(String(DEVICE_MAX_LENGTH), default=None)
    """The kind of device and the browser. Null for what was done on the server itself."""
    browser_key: Mapped[str | None] = mapped_column(String(64), default=None)
    """The same for everything done from one browser by one account."""
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), init=False)
    trace_id: Mapped[str] = mapped_column(String(64), kw_only=True)


KEPT_AS_WRITTEN = (
    f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'rows of % are kept as they were written', TG_TABLE_NAME; END $$
    """,
    f"""
    CREATE TRIGGER admin_action_kept BEFORE UPDATE OR DELETE ON {SCHEMA}.admin_action
    FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.refuse_change()
    """,
)
"""The migration runs these two as well."""

for statement in KEPT_AS_WRITTEN:
    event.listen(AdminAction.__table__, "after_create", DDL(statement.replace("%", "%%")))
