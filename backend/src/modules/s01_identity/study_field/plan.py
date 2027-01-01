"""Reading ``study_plan.toml``, once, when the program starts."""

import tomllib
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, model_validator

FILE = Path(__file__).with_name("study_plan.toml")

GRADE_WITH_FIELDS = 12


class Exam(StrEnum):
    """What the ministry's exam does with a subject."""

    REQUIRED = "required"
    CHOICE = "choice"
    """The student sits one of the field's choices."""
    NONE = "none"


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Source(_Entry):
    name: str
    date: date
    url: str


class FieldSubject(_Entry):
    name: str
    exam: Exam
    source: str
    confirmed: bool


class StudyField(_Entry):
    key: str
    name: str
    source: str
    confirmed: bool
    subjects: tuple[FieldSubject, ...]

    @property
    def settled(self) -> bool:
        """Whether every subject was read in an official source. Until then no student is shown the list."""
        return all(subject.confirmed for subject in self.subjects)


class StudyPlan(_Entry):
    curriculum_version: str
    sources: dict[str, Source]
    fields: tuple[StudyField, ...]

    @model_validator(mode="after")
    def _names_are_sound(self) -> "StudyPlan":
        keys = [field.key for field in self.fields]
        if len(set(keys)) != len(keys):
            raise ValueError("two fields have one key")
        for field in self.fields:
            names = [subject.name for subject in field.subjects]
            if len(set(names)) != len(names):
                raise ValueError(f"{field.key} names a subject twice")
            unknown = {field.source, *(subject.source for subject in field.subjects)} - self.sources.keys()
            if unknown:
                raise ValueError(f"{field.key} names a source that is not listed: {', '.join(sorted(unknown))}")

        return self

    def field(self, key: str | None) -> StudyField | None:
        return next((field for field in self.fields if field.key == key), None)

    @property
    def subject_names(self) -> frozenset[str]:
        return frozenset(subject.name for field in self.fields for subject in field.subjects)


def read_plan(text: str) -> StudyPlan:
    """The plan a file says, with what all fields share written into each, in the order required, choice, none."""
    content = tomllib.loads(text)
    shared = content.pop("shared")
    order = list(Exam)
    for field in content["fields"]:
        field["subjects"] = sorted([*field["subjects"], *shared], key=lambda subject: order.index(Exam(subject["exam"])))

    return StudyPlan.model_validate(content)


STUDY_PLAN = read_plan(FILE.read_text(encoding="utf-8"))


def _known(key: str) -> str:
    if STUDY_PLAN.field(key) is None:
        raise ValueError("no such field")

    return key


FieldKey = Annotated[str, AfterValidator(_known)]
"""The key of a field of the plan. Anything else is a 422."""
