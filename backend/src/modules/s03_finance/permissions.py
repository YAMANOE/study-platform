"""Permissions for activation codes. Issuing them is the owners' (D247): no role is given it unless they say so."""

from enum import StrEnum

from ...infrastructure.permissions import register_permissions


@register_permissions("activation_code")
class ActivationCodePermission(StrEnum):
    READ = "activation_code.read"
    ISSUE = "activation_code.issue"
    REVOKE = "activation_code.revoke"
    BATCH = "activation_code.batch"
    """Make a batch, put it to use and stop it."""
