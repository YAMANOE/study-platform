"""Permissions for the bank of generated questions."""

from enum import StrEnum

from ...infrastructure.permissions import register_permissions


@register_permissions("question_bank")
class QuestionBankPermission(StrEnum):
    READ = "question_bank.read"
    WITHDRAW = "question_bank.withdraw"
