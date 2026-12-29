"""The composition root: what the app mounts, starts and installs."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, FastAPI

from ..infrastructure.auth.dependencies import get_current_superuser
from ..infrastructure.auth.install import install as accounts_install
from ..infrastructure.auth.routes import root_routers as accounts_root_routers
from ..infrastructure.auth.routes import router as auth_router
from ..infrastructure.auth.setup import lifecycle as accounts_lifecycle
from ..infrastructure.cache.initialize import lifecycle as cache_lifecycle
from ..infrastructure.composition import Lifecycle, RouterMount
from ..infrastructure.ratelimit.dependency import api_rate_limit_dependency
from ..infrastructure.taskiq.lifecycle import lifecycle as taskiq_lifecycle
from ..interfaces.admin.initialize import install as admin_install
from ..modules.s01_identity.consent.routes import router as consents_router
from ..modules.s01_identity.consent.routes import student_router as my_consent_router
from ..modules.s01_identity.role.routes import permissions_router, user_roles_router
from ..modules.s01_identity.role.routes import router as roles_router
from ..modules.s01_identity.student.routes import router as students_router
from ..modules.s01_identity.user.routes import router as users_router
from ..modules.s04_entitlements.routes import router as entitlements_router
from ..modules.s05_library.routes import router as library_router
from ..modules.s08_practice.routes import router as practice_router

ROUTER_MOUNTS: tuple[RouterMount, ...] = (
    RouterMount(students_router, "/students", throttled=True),
    RouterMount(my_consent_router, "/students/me/consent", throttled=True),
    RouterMount(consents_router, "/consents", throttled=True),
    RouterMount(users_router, "/users", throttled=True),
    RouterMount(user_roles_router, "/users", throttled=True),
    RouterMount(auth_router, "/auth", throttled=False),
    RouterMount(permissions_router, "/permissions", throttled=True),
    RouterMount(roles_router, "/roles", throttled=True),
    RouterMount(entitlements_router, "/entitlements", throttled=True),
    RouterMount(library_router, "/library", throttled=True),
    RouterMount(practice_router, "/practice", throttled=True),
)
ROOT_ROUTERS: tuple[APIRouter, ...] = accounts_root_routers
API_THROTTLE: tuple[Any, ...] = (Depends(api_rate_limit_dependency),)
LIFECYCLES: tuple[Lifecycle, ...] = (
    accounts_lifecycle,
    cache_lifecycle,
    taskiq_lifecycle,
)
INSTALLERS: tuple[Callable[[FastAPI], None], ...] = (
    accounts_install,
    admin_install,
)
DOCS_GUARD: Callable[..., Any] | None = get_current_superuser
