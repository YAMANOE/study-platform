"""Permissions over students' accounts."""

from enum import StrEnum

from ....infrastructure.permissions import register_permissions


@register_permissions("student")
class StudentPermission(StrEnum):
    READ = "student.read"
    """Students by number: grade, plan, devices."""
    IDENTITY = "student.identity"
    """Who a student is: name, username, phone, email. The two owners', until they put it in a role (D277)."""
