"""The question other modules ask: is this request from the device the student studies on? (D160, ``CheckSession``)

``require_study_device`` guards a route, and ``check_study_device`` asks from inside one. ``is_study_device`` only looks.
"""

from typing import Any

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ....infrastructure.dependencies import AsyncSessionDep
from ..student.routes import CurrentStudentDep, SignedInStudent
from . import service
from .constants import StudyUse
from .exceptions import StudyConfirmationRequiredError
from .service import StudyDevice, StudySession

__all__ = [
    "StudyDevice",
    "StudyUse",
    "check_study_device",
    "is_study_device",
    "require_confirmed",
    "require_study_device",
    "study_session",
]


def study_session(caller: SignedInStudent) -> StudySession:
    return StudySession(caller.student.id, caller.account_id, caller.browser_key, caller.session_id)


async def is_study_device(db: AsyncSession, caller: SignedInStudent) -> bool:
    """Whether the caller is on the active study device now. Changes nothing, and is false when none is active."""
    return (await service.read_state(db, study_session(caller))).here


async def check_study_device(db: AsyncSession, caller: SignedInStudent, use: StudyUse = StudyUse.WRITE) -> StudyDevice | None:
    """Return when the request may go on, and raise when study is on another device.

    When no device is active, the caller's becomes the active one. For ``WRITE`` that is part of the caller's own
    transaction: ``db`` must be the session the work is written with, and nothing may commit between the two. The place
    is then held until that commit, so study cannot move in the middle. For ``READ`` it is committed here.

    ``PAPER_PHOTO`` is never refused and answers ``None``.

    Raises:
        StudyElsewhereError, DeviceNotRegisteredError, DeviceUnknownError: Why not.
    """
    if use is StudyUse.PAPER_PHOTO:
        return None

    study, taken = await service.hold_place(db, study_session(caller), writes=use is StudyUse.WRITE)
    if taken and use is StudyUse.READ:
        await db.commit()

    return study


def require_study_device(use: StudyUse = StudyUse.WRITE) -> Any:
    """A dependency that answers with a code and an Arabic message unless the request may go on.

    Example:
        ```python
        @router.put("/sheet", dependencies=[require_study_device()])
        async def save_sheet(...): ...
        ```
    """

    async def dependency(caller: CurrentStudentDep, db: AsyncSessionDep) -> StudyDevice | None:
        return await check_study_device(db, caller, use)

    return Depends(dependency)


def require_confirmed(study: StudyDevice) -> None:
    """For work that may only follow the student to another device once they typed the password: an exam under way.

    Raises:
        StudyConfirmationRequiredError: Study came to this device without it.
    """
    if not study.confirmed:
        raise StudyConfirmationRequiredError(f"device {study.device_id} was not confirmed")
