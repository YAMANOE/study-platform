"""Permissions of the administration itself."""

from enum import StrEnum

from ...infrastructure.permissions import register_permissions


@register_permissions("admin_action")
class AdminActionPermission(StrEnum):
    READ = "admin_action.read"
