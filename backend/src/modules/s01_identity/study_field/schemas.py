from pydantic import BaseModel

from .plan import Exam


class OfferedSubject(BaseModel):
    name: str
    exam: Exam


class OfferedField(BaseModel):
    key: str
    name: str
    subjects: list[OfferedSubject] | None
    """Null while the list is not confirmed from an official source: say nothing of the subjects then."""


class OfferedFields(BaseModel):
    curriculum_version: str
    grade: int
    """Whose students choose one. The other grade has none."""
    fields: list[OfferedField]
