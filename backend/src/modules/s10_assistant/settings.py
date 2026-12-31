"""Settings of the assistant."""

from pydantic_settings import BaseSettings

from ...infrastructure.config.base import config


class AssistantSettings(BaseSettings):
    ASSISTANT_HELP_CONTACT: str = config("ASSISTANT_HELP_CONTACT", default="خط مساندة الأسرة والطفل 110، وللطوارئ 911")
    """Whom a student in danger is sent to (D246). The documents name nobody: the owner confirms this before launch."""
