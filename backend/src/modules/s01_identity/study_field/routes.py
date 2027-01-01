from fastapi import APIRouter

from ....infrastructure.auth.authorization import require_permissions
from .permissions import StudyFieldPermission
from .plan import GRADE_WITH_FIELDS, STUDY_PLAN, StudyPlan
from .schemas import OfferedField, OfferedFields, OfferedSubject

router = APIRouter(tags=["Study fields"])

OFFERED = OfferedFields(
    curriculum_version=STUDY_PLAN.curriculum_version,
    grade=GRADE_WITH_FIELDS,
    fields=[
        OfferedField(
            key=field.key,
            name=field.name,
            subjects=[OfferedSubject(name=one.name, exam=one.exam) for one in field.subjects] if field.settled else None,
        )
        for field in STUDY_PLAN.fields
    ],
)


@router.get("", summary="List the fields a student chooses from")
async def list_fields() -> OfferedFields:
    """Open to everyone: sign-up asks before there is an account."""
    return OFFERED


@router.get(
    "/sources",
    summary="Read the fields with the source of each entry",
    responses={401: {"description": "Not authenticated"}, 403: {"description": "Without the permission"}},
    dependencies=[require_permissions(StudyFieldPermission.READ)],
)
async def read_sources() -> StudyPlan:
    """For staff: every subject, where it was read, and whether that was an official source."""
    return STUDY_PLAN
