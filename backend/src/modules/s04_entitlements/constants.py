"""Constants for entitlements."""

from enum import StrEnum

ENTITLEMENT_ACTIVATED = "EntitlementActivated"
ENTITLEMENT_REVOKED = "EntitlementRevoked"
USAGE_RESERVED = "UsageReserved"
USAGE_CONFIRMED = "UsageConfirmed"
USAGE_RELEASED = "UsageReleased"

REASON_MAX_LENGTH = 300
FEATURE_KEY_MAX_LENGTH = 50

NEAR_LIMIT_PERCENT = 80
"""Where the student is told a service is running out (D245)."""


class Source(StrEnum):
    """Where coverage comes from. Orders and school seats join it when they exist."""

    ADMINISTRATIVE = "administrative"
    ACTIVATION_CODE = "activation_code"


class EntitlementState(StrEnum):
    """Read from the dates, never stored, so no job has to run for an entitlement to end on time."""

    SCHEDULED = "scheduled"
    ACTIVE = "active"
    ENDED = "ended"
    REVOKED = "revoked"


class UsageState(StrEnum):
    RESERVED = "reserved"
    CONFIRMED = "confirmed"
    RELEASED = "released"
