"""The project's settings: each selected feature's mixin on top of the core."""

from ..infrastructure.auth.settings import AccountsSettings
from ..infrastructure.cache.settings import CacheSettings
from ..infrastructure.config.base import CoreSettings
from ..infrastructure.ratelimit.settings import RateLimitSettings
from ..infrastructure.taskiq.settings import TaskiqSettings
from ..interfaces.admin.settings import SQLAdminSettings
from ..modules.s01_identity.settings import SignupSettings
from ..modules.s03_finance.settings import FinanceSettings
from ..modules.s05_library.settings import LibrarySettings
from ..modules.s08_practice.settings import ActivitySettings
from ..modules.s10_assistant.settings import AssistantSettings
from ..modules.s12_agent_ops.settings import ModelSettings


class Settings(
    AccountsSettings,
    RateLimitSettings,
    SQLAdminSettings,
    CacheSettings,
    TaskiqSettings,
    LibrarySettings,
    SignupSettings,
    FinanceSettings,
    ActivitySettings,
    AssistantSettings,
    ModelSettings,
    CoreSettings,
):
    """The settings of every selected feature, on top of the core."""


settings = Settings()
