"""Settings of the record of study acts. The owner has not decided how long it is kept (D210)."""

from pydantic import Field
from pydantic_settings import BaseSettings

from ...infrastructure.config.base import config


class ActivitySettings(BaseSettings):
    ACTIVITY_RETENTION_DAYS: int = Field(default=config("ACTIVITY_RETENTION_DAYS", default=90, cast=int), ge=8)
    """Whole days the raw acts stay before only the lessons and the daily figures made from them are left. At least a week
    and a day: the share of lessons finished within seven days is counted from what is there."""
    ACTIVITY_PURGE_ENABLED: bool = config("ACTIVITY_PURGE_ENABLED", default=False, cast=bool)
    """Off until the owner decides: what is deleted does not come back."""
