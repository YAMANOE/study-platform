"""Entitlement errors. The four a student can meet carry an Arabic ``message`` to show as it is."""

import uuid

from ..common.exceptions import PermissionDeniedError, ResourceExistsError, ResourceNotFoundError, ValidationError
from .catalogue import Feature


class ConsentRequiredError(PermissionDeniedError):
    """Before consent only the trial lesson is open (D246)."""

    public_detail = "Consent is needed before this can be opened."
    code = "consent_required"

    def __init__(self, feature: Feature) -> None:
        super().__init__(f"no consent for {feature.key}")
        self.extra = {
            "message": "نحتاج موافقة ولي أمرك أولًا، أو موافقتك أنت إذا أتممت 18 سنة.",
            "feature": feature.key,
        }


class SubscriptionRequiredError(PermissionDeniedError):
    public_detail = "No plan covers this student now."
    code = "subscription_required"

    def __init__(self, feature: Feature) -> None:
        super().__init__(f"no plan for {feature.key}")
        self.extra = {
            "message": "هذه الميزة تحتاج اشتراكًا ساريًا.",
            "feature": feature.key,
            "needed_plan": feature.plan.value,
        }


class FeatureNotInPlanError(PermissionDeniedError):
    public_detail = "The student's plan does not include this feature."
    code = "feature_not_in_plan"

    def __init__(self, feature: Feature) -> None:
        super().__init__(f"{feature.key} needs {feature.plan}")
        self.extra = {
            "message": f"هذه الميزة ليست ضمن باقتك. تبدأ من باقة {feature.plan.label}.",
            "feature": feature.key,
            "needed_plan": feature.plan.value,
        }


class QuotaExhaustedError(PermissionDeniedError):
    """Only the service that ran out stops, and nothing asks for an upgrade (Student-Plans-AR.md, «نفاد الحصة»)."""

    public_detail = "The allowance for this service is used up for this period."
    code = "quota_exhausted"

    def __init__(self, feature: Feature, limit: int, remaining: int) -> None:
        super().__init__(f"{feature.key}: {remaining} left of {limit}")
        self.extra = {
            "message": "حصتك الباقية من هذه الخدمة لا تكفي في هذه الفترة. بقية مزايا باقتك متاحة.",
            "feature": feature.key,
            "limit": limit,
            "remaining": remaining,
        }


class EntitlementNotFoundError(ResourceNotFoundError):
    public_detail = "No such entitlement."
    code = "entitlement_not_found"


class EntitlementOverlapError(ResourceExistsError):
    """One period, one plan. The other is revoked first, or this one starts when it ends."""

    public_detail = "The student already has a plan in this period."
    code = "entitlement_overlap"

    def __init__(self, existing: uuid.UUID) -> None:
        super().__init__(f"overlaps {existing}")
        self.extra = {"entitlement_id": str(existing)}


class EntitlementOverError(ResourceExistsError):
    public_detail = "This entitlement was revoked before, or has ended."
    code = "entitlement_over"


class PeriodInThePastError(ValidationError):
    """An activation that arrives after its period ended opens nothing (D207, case 4)."""

    public_detail = "The period has already ended."
    code = "period_in_the_past"


class UsageSettledError(ResourceExistsError):
    """A confirmed use cannot be released, nor a released one confirmed."""

    public_detail = "This use was already settled the other way."
    code = "usage_settled"
