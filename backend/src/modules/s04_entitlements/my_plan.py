"""What the student sees of their own plan: one screen's worth (D234, D196)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from .access import refusal, standing_of
from .catalogue import FEATURES, Feature, Plan
from .constants import Source
from .models import Entitlement
from .schemas import MyFeature, MyPeriod, MyPlan
from .service import read_feature
from .usage import allowance_of, used_in


def _period(entitlement: Entitlement | None) -> MyPeriod | None:
    if entitlement is None:
        return None

    plan = Plan(entitlement.plan)

    return MyPeriod(
        plan=plan,
        title=plan.label,
        source=Source(entitlement.source),
        starts_at=entitlement.starts_at,
        ends_at=entitlement.ends_at,
    )


async def read_my_plan(db: AsyncSession, student_id: uuid.UUID) -> MyPlan:
    """The student's plan, every feature open or locked, and what is left of the counted ones."""
    standing, current, following = await standing_of(db, student_id)
    used = await used_in(db, current.id) if current else {}

    def mine(feature: Feature) -> MyFeature:
        refused = refusal(standing, feature)
        allowance = allowance_of(standing.plan, feature, used.get(feature.key, 0)) if refused is None else None

        return MyFeature(
            **read_feature(feature).model_dump(),
            open=refused is None,
            locked_by=refused.code if refused else None,
            allowance=allowance,
        )

    return MyPlan(
        current=_period(current),
        next=_period(following),
        consented=standing.consented,
        features=[mine(feature) for feature in FEATURES.values()],
    )
