"""The contributions features make to each other's extension points."""

from ..infrastructure.auth.health import limiter_readiness, sessions_readiness
from ..infrastructure.cache.health import readiness as cache_readiness
from ..infrastructure.composition import (
    PermissionSource,
    RateLimitResolver,
    ReadinessCheck,
    RefusalRecorder,
    TierDeleteGuard,
    TierDeleteRelease,
)
from ..infrastructure.database.health import readiness as database_readiness
from ..infrastructure.database.health import schema_readiness
from ..infrastructure.taskiq.health import readiness as broker_readiness
from ..modules.s01_identity.role.sources import role_permissions
from ..modules.s05_library.limits import reading_rate_limit
from ..modules.s16_admin.audit import record_refusal

PERMISSION_SOURCES: tuple[PermissionSource, ...] = (role_permissions,)
REFUSAL_RECORDERS: tuple[RefusalRecorder, ...] = (record_refusal,)
RATE_LIMIT_RESOLVERS: tuple[RateLimitResolver, ...] = (reading_rate_limit,)
TIER_DELETE_GUARDS: tuple[TierDeleteGuard, ...] = ()
TIER_DELETE_RELEASES: tuple[TierDeleteRelease, ...] = ()
CRITICAL_READINESS_CHECKS: tuple[ReadinessCheck, ...] = (
    database_readiness,
    schema_readiness,
    limiter_readiness,
    sessions_readiness,
)
INFORMATIONAL_READINESS_CHECKS: tuple[ReadinessCheck, ...] = (
    cache_readiness,
    broker_readiness,
)
