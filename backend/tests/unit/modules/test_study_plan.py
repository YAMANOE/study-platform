"""The fields of grade 12 and their subjects, as the file names them."""

import pytest
from pydantic import TypeAdapter, ValidationError

from src.modules.s01_identity.study_field.plan import FILE, STUDY_PLAN, Exam, FieldKey, read_plan

TEXT = FILE.read_text(encoding="utf-8")


def test_the_four_fields_of_the_council():
    assert [(field.key, field.name) for field in STUDY_PLAN.fields] == [
        ("health", "الصحي"),
        ("stem", "العلوم والتكنولوجيا والهندسة"),
        ("human", "العلوم الإنسانية والاجتماعية"),
        ("business", "الأعمال"),
    ]
    assert all(field.confirmed for field in STUDY_PLAN.fields)


@pytest.mark.parametrize("field", STUDY_PLAN.fields, ids=lambda field: field.key)
def test_each_field_has_three_required_exams_and_choices(field):
    exams = [subject.exam for subject in field.subjects]

    assert exams.count(Exam.REQUIRED) == 3
    assert exams.count(Exam.CHOICE) >= 3
    assert exams == sorted(exams, key=list(Exam).index)


def test_a_field_is_settled_once_each_subject_is_confirmed():
    assert not any(field.settled for field in STUDY_PLAN.fields)
    assert all(field.settled for field in read_plan(TEXT.replace("confirmed = false", "confirmed = true")).fields)


@pytest.mark.parametrize(
    ("written", "changed", "said"),
    [
        ('key = "stem"', 'key = "health"', "one key"),
        ('name = "العلوم الحياتية", exam = "required"', 'name = "الكيمياء", exam = "required"', "twice"),
        ("[sources.secondary]", "[sources.other]", "not listed"),
        ('exam = "none"', 'exam = "maybe"', "maybe"),
    ],
)
def test_a_mistake_in_the_file_is_refused(written: str, changed: str, said: str):
    assert written in TEXT

    with pytest.raises(ValueError, match=said):
        read_plan(TEXT.replace(written, changed))


def test_a_key_that_is_no_field_is_refused():
    key = TypeAdapter(FieldKey)

    assert key.validate_python("health") == "health"
    with pytest.raises(ValidationError):
        key.validate_python("law")
