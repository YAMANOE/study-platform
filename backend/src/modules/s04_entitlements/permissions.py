"""Entitlement permissions."""

from enum import StrEnum

from ...infrastructure.permissions import register_permissions


@register_permissions("entitlement")
class EntitlementPermission(StrEnum):
    """Permissions for what students hold."""

    READ = "entitlement.read"
    GRANT = "entitlement.grant"
    REVOKE = "entitlement.revoke"
