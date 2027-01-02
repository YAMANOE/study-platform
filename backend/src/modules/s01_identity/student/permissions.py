"""Permissions over students' accounts."""

from enum import StrEnum

from ....infrastructure.permissions import register_permissions


@register_permissions("student")
class StudentPermission(StrEnum):
    READ = "student.read"
    """Students by number. Who they are is no permission: only the owners see it (``student/identity.py``, D277)."""
