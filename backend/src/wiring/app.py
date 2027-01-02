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
from ..modules.s01_identity.contact.routes import student_router as my_contact_router
from ..modules.s01_identity.recovery.routes import router as recovery_router
from ..modules.s01_identity.recovery.routes import student_router as my_recovery_router
from ..modules.s01_identity.role.routes import permissions_router, user_roles_router
from ..modules.s01_identity.role.routes import router as roles_router
from ..modules.s01_identity.signup.routes import router as signups_router
from ..modules.s01_identity.student.routes import router as students_router
from ..modules.s01_identity.study.confirmation import confirm_moves_when
from ..modules.s01_identity.study.routes import router as study_router
from ..modules.s01_identity.study_field.routes import router as study_fields_router
from ..modules.s01_identity.user.routes import router as users_router
from ..modules.s03_finance.routes import router as activation_codes_router
from ..modules.s04_entitlements.routes import router as entitlements_router
from ..modules.s05_library.routes import router as library_router
from ..modules.s07_quality.routes import router as question_bank_router
from ..modules.s08_practice.bank_routes import router as bank_practice_router
from ..modules.s08_practice.routes import router as practice_router
from ..modules.s09_exams.access import has_running_exam
from ..modules.s09_exams.routes import router as exams_router
from ..modules.s10_assistant.routes import router as assistant_router
from ..modules.s11_progress.planner.routes import router as plan_router
from ..modules.s11_progress.routes import router as progress_router
from ..modules.s11_progress.summary.routes import router as summary_router
from ..modules.s16_admin.routes import router as admin_router

# Study does not leave an exam under way without the password (D160).
confirm_moves_when(has_running_exam)

ROUTER_MOUNTS: tuple[RouterMount, ...] = (
    RouterMount(signups_router, "/signups", throttled=True),
    RouterMount(study_fields_router, "/study-fields", throttled=True),
    RouterMount(students_router, "/students", throttled=True),
    RouterMount(my_contact_router, "/students/me/contact", throttled=True),
    RouterMount(my_consent_router, "/students/me/consent", throttled=True),
    RouterMount(consents_router, "/consents", throttled=True),
    RouterMount(study_router, "/students/me/study-device", throttled=True),
    RouterMount(my_recovery_router, "/students/me/recovery-code", throttled=True),
    RouterMount(recovery_router, "/recovery", throttled=True),
    RouterMount(users_router, "/users", throttled=True),
    RouterMount(user_roles_router, "/users", throttled=True),
    RouterMount(auth_router, "/auth", throttled=False),
    RouterMount(permissions_router, "/permissions", throttled=True),
    RouterMount(roles_router, "/roles", throttled=True),
    RouterMount(entitlements_router, "/entitlements", throttled=True),
    RouterMount(activation_codes_router, "/activation-codes", throttled=True),
    RouterMount(admin_router, "/admin", throttled=True),
    RouterMount(library_router, "/library", throttled=True),
    RouterMount(practice_router, "/practice", throttled=True),
    RouterMount(exams_router, "/exams", throttled=True),
    RouterMount(progress_router, "/progress", throttled=True),
    RouterMount(plan_router, "/plan", throttled=True),
    RouterMount(question_bank_router, "/question-bank", throttled=True),
    RouterMount(bank_practice_router, "/practice/bank", throttled=True),
    RouterMount(assistant_router, "/assistant", throttled=True),
    RouterMount(summary_router, "/progress", throttled=True),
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
