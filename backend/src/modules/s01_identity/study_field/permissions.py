"""Permissions for the study plan's fields."""

from enum import StrEnum

from ....infrastructure.permissions import register_permissions


@register_permissions("study_field")
class StudyFieldPermission(StrEnum):
    READ = "study_field.read"
