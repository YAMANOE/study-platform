"""Account recovery permissions."""

from enum import StrEnum

from ....infrastructure.permissions import register_permissions


@register_permissions("recovery")
class RecoveryPermission(StrEnum):
    """Permissions for requests to recover an account."""

    READ = "recovery.read"
    DECIDE = "recovery.decide"
