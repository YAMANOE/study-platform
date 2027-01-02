"""What the panel reads. It owns no student, plan or code: it asks their modules and puts the answers side by side."""

import uuid
from collections.abc import Collection

from sqlalchemy import ColumnElement, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..s01_identity.consent.service import kinds_in_force
from ..s01_identity.student.directory import devices_of, find_students, names_of_accounts, usernames_of_students
from ..s01_identity.student.permissions import StudentPermission
from ..s01_identity.student.service import read_registered
from ..s04_entitlements.catalogue import Plan
from ..s04_entitlements.service import covers_of, is_covered, read_history
from .audit import record_action, staff
from .constants import ActorKind, Outcome, TargetKind
from .models import AdminAction
from .schemas import (
    ActionPage,
    ActionRead,
    PlanFilter,
    StudentDetail,
    StudentDeviceRead,
    StudentLine,
    StudentPage,
)


async def list_students(
    db: AsyncSession,
    *,
    limit: int,
    before: uuid.UUID | None,
    username: str | None,
    grade: int | None,
    plan: PlanFilter | None,
    named: bool,
) -> StudentPage:
    """A page of students, the newest first. Four queries, however long the page is. Without ``named``, by number only."""

    def holds(student: ColumnElement[uuid.UUID]) -> ColumnElement[bool]:
        return is_covered(student, Plan(plan)) if plan and plan is not PlanFilter.NONE else not_(is_covered(student))

    found = await find_students(
        db,
        limit=limit + 1,
        before=before,
        username=username.strip().lower() if username else None,
        grade=grade,
        where=holds if plan else None,
    )
    lines = found[:limit]
    ids = [line.id for line in lines]
    covers, consents = await covers_of(db, ids), await kinds_in_force(db, ids)

    return StudentPage(
        students=[
            StudentLine(
                **(vars(line) if named else {**vars(line), "username": None, "name": None}),
                plan=covers[line.id].plan if line.id in covers else None,
                plan_ends_at=covers[line.id].ends_at if line.id in covers else None,
                consent=consents.get(line.id),
            )
            for line in lines
        ],
        next_before=ids[-1] if len(found) > limit else None,
    )


def _hidden_email(email: str | None) -> str | None:
    if email is None:
        return None

    return f"{email[0]}•••@•••{email[email.rfind('.') :]}"


async def open_student(db: AsyncSession, account_id: int, student_id: uuid.UUID, *, named: bool) -> StudentDetail:
    """One student, as staff see them: without ``named``, by number only. That ``account_id`` looked is kept (D150).

    Raises:
        StudentNotFoundError: No such student.
    """
    student = await read_registered(db, student_id)
    periods = (await read_history(db, student_id)).entitlements
    people = {one for period in periods for one in (period.granted_by, period.revoked_by) if one is not None}
    opened = StudentDetail(
        id=student.id,
        username=student.username if named else None,
        name=student.name if named else None,
        grade=student.grade,
        track=student.track,
        created_at=student.created_at,
        family_phone=f"•••• {student.family_phone[-4:]}" if named and student.family_phone else None,
        family_phone_verified=student.family_phone_verified,
        email=_hidden_email(student.email) if named else None,
        email_verified=student.email_verified,
        consent=(await kinds_in_force(db, [student_id])).get(student_id),
        devices=[
            StudentDeviceRead(**(vars(device) if named else {**vars(device), "name": None}))
            for device in await devices_of(db, student_id)
        ],
        periods=periods,
        staff_names=await names_of_accounts(db, people),
    )
    await record_action(db, staff(account_id), StudentPermission.READ, on=(TargetKind.STUDENT, student_id))
    await db.commit()

    return opened


async def list_actions(
    db: AsyncSession,
    *,
    limit: int,
    named: bool,
    before: int | None = None,
    actor_id: int | None = None,
    student_id: uuid.UUID | None = None,
    actions: Collection[str] = (),
    outcome: Outcome | None = None,
) -> ActionPage:
    """A page of the record, the latest first."""
    wanted = []
    if before is not None:
        wanted.append(AdminAction.position < before)
    if actor_id is not None:
        wanted += [AdminAction.actor_kind == ActorKind.STAFF.value, AdminAction.actor_id == str(actor_id)]
    if student_id is not None:
        wanted += [AdminAction.target_kind == TargetKind.STUDENT.value, AdminAction.target_id == str(student_id)]
    if actions:
        wanted.append(AdminAction.action.in_(actions))
    if outcome is not None:
        wanted.append(AdminAction.outcome == outcome.value)

    found = list(await db.scalars(select(AdminAction).where(*wanted).order_by(AdminAction.position.desc()).limit(limit + 1)))
    rows = found[:limit]
    actors = await names_of_accounts(db, {int(row.actor_id) for row in rows if row.actor_kind == ActorKind.STAFF})
    shown = {uuid.UUID(row.target_id) for row in rows if row.target_kind == TargetKind.STUDENT and row.target_id}
    students = await usernames_of_students(db, shown) if named else {}

    return ActionPage(
        actions=[
            ActionRead(
                position=row.position,
                at=row.at,
                actor_kind=ActorKind(row.actor_kind),
                actor_id=row.actor_id,
                actor_name=actors.get(int(row.actor_id)) if row.actor_kind == ActorKind.STAFF else None,
                action=row.action,
                detail=row.detail,
                outcome=Outcome(row.outcome),
                target_kind=TargetKind(row.target_kind) if row.target_kind else None,
                target_id=row.target_id,
                target_name=students.get(uuid.UUID(row.target_id))
                if row.target_kind == TargetKind.STUDENT and row.target_id
                else None,
                reason=row.reason if named else None,
                device=row.device,
            )
            for row in rows
        ],
        next_before=rows[-1].position if len(found) > limit else None,
    )
