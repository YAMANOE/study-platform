"""What of S04's answer each practice route asks for. S05 says whether an activity is in a trial lesson (D238).

A route with the activity in its address uses ``own_work`` as a dependency. One that names it in its body, or not at
all, calls ``check_activities`` first.
"""

import uuid
from collections.abc import Collection
from datetime import timedelta
from typing import Annotated, Any

from fastapi import Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.dependencies import AsyncSessionDep
from ..common.pagination import MAX_INTEGER_ID
from ..s04_entitlements.access import ENDED_LONG_AGO, Standing, check_feature, require_feature
from ..s05_library.trial import are_trial_activities, is_trial_lesson, is_trial_page
from .schemas import ActivityId, BookId, PlaceWrite

LOCKED: dict[int | str, dict[str, Any]] = {403: {"description": "Not in the student's plan, or no consent yet"}}

ActivityQuery = Annotated[ActivityId, Query(alias="activity", description="Id of an example or a question on a page")]
BookQuery = Annotated[BookId, Query(alias="book")]
FirstPageQuery = Annotated[int, Query(ge=1, le=MAX_INTEGER_ID, description="The lesson's first sheet in the PDF")]


async def _trial_activity(activity_id: ActivityQuery, db: AsyncSessionDep) -> bool:
    return await are_trial_activities(db, [activity_id])


async def _trial_lesson(book_id: BookQuery, first_page: FirstPageQuery, db: AsyncSessionDep) -> bool:
    return await is_trial_lesson(db, book_id, first_page)


def own_work(key: str) -> Any:
    """Reading what the student did on an activity. It stays open when a plan ends (D196)."""
    return require_feature(key, trial_lesson=_trial_activity, after_end=ENDED_LONG_AGO)


OWN_LESSON = require_feature("book.lesson_end", trial_lesson=_trial_lesson, after_end=ENDED_LONG_AGO)


async def check_activities(
    db: AsyncSession, student_id: uuid.UUID, key: str, activity_ids: Collection[str], after_end: timedelta = timedelta(0)
) -> Standing:
    """The student's standing, when the feature is open to them.

    Raises:
        ConsentRequiredError, SubscriptionRequiredError, FeatureNotInPlanError: Why the feature is locked.
    """
    trial = await are_trial_activities(db, activity_ids)
    return await check_feature(db, student_id, key, trial_lesson=trial, after_end=after_end)


async def check_place(db: AsyncSession, student_id: uuid.UUID, asked: PlaceWrite) -> Standing:
    """The student's standing, when the page is open to them.

    Raises:
        BookNotFoundError, PageNotPreparedError: Nobody can open this page.
        ConsentRequiredError, SubscriptionRequiredError, FeatureNotInPlanError: Why the feature is locked.
    """
    trial = await is_trial_page(db, asked.book_id, asked.page)
    return await check_feature(db, student_id, "book.saved_place", trial_lesson=trial)
