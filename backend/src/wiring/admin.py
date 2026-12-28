"""The model views the admin panel registers."""

from ..modules.s01_identity.role.admin import RoleAdmin, RolePermissionAdmin, UserRoleAdmin
from ..modules.s01_identity.user.admin import UserAdmin

ADMIN_VIEWS: tuple[type, ...] = (
    UserAdmin,
    RoleAdmin,
    RolePermissionAdmin,
    UserRoleAdmin,
)
