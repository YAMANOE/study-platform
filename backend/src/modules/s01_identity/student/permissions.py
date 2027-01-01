"""Permissions over students' accounts."""

from enum import StrEnum

from ....infrastructure.permissions import register_permissions


@register_permissions("student")
class StudentPermission(StrEnum):
    READ = "student.read"
