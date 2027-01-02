"""Constants and the evidence rule of account recovery."""

from datetime import timedelta
from enum import StrEnum

CODE_ISSUED = "RecoveryCodeIssued"
CODE_VOIDED = "RecoveryCodeVoided"
ACCOUNT_RECOVERED = "AccountRecovered"
RECOVERY_ASKED = "RecoveryRequested"
RECOVERY_DECIDED = "RecoveryDecided"
"""Telling the owner of the account of any of these is S14's work, and it is not built. These events are its hook."""

APPROVAL_LIFETIME = timedelta(hours=24)
"""How long an approval waits for its new password. D165 gives no number."""

STATEMENT_MAX_LENGTH = 1000
REASON_MAX_LENGTH = 500


class RequestState(StrEnum):
    OPEN = "open"
    """Waits for an authorised person. It is never closed because the student was silent (D165)."""
    REFERRED = "referred"
    """The information conflicts: only an owner decides, and the account stays as it is."""
    APPROVED = "approved"
    REFUSED = "refused"
    COMPLETED = "completed"


class Decision(StrEnum):
    APPROVE = "approve"
    REFUSE = "refuse"
    REFER = "refer"


class Basis(StrEnum):
    """What kind of account it is, which decides the evidence it takes."""

    PERSONAL_SUBSCRIPTION = "personal_subscription"
    SCHOOL_SUBSCRIPTION = "school_subscription"
    FREE_ACCOUNT = "free_account"


class Evidence(StrEnum):
    PAYMENT_REFERENCE = "payment_reference"
    """An earlier payment's reference, matched. The receipt alone is not enough."""
    LINKED_PROOF = "linked_proof"
    """Independent, and tied to the student before this request: nothing the person asking brings now counts."""
    SCHOOL_ACTIVATION = "school_activation"
    SCHOOL_CONFIRMATION = "school_confirmation"
    """From the school's approved person, over a channel verified before."""
    FAMILY_PHONE = "family_phone"
    """A code that reached the family's number. It proves the number was reached and nothing about whose account it is."""


NEEDED: dict[Basis, frozenset[Evidence]] = {
    Basis.PERSONAL_SUBSCRIPTION: frozenset({Evidence.PAYMENT_REFERENCE, Evidence.LINKED_PROOF}),
    Basis.SCHOOL_SUBSCRIPTION: frozenset({Evidence.SCHOOL_ACTIVATION, Evidence.SCHOOL_CONFIRMATION}),
    Basis.FREE_ACCOUNT: frozenset({Evidence.LINKED_PROOF}),
}
"""D165's table. The family's phone is in none of them, so no code sent there can ever be what decides (D157)."""


def missing_evidence(basis: Basis, seen: frozenset[Evidence]) -> frozenset[Evidence]:
    return NEEDED[basis] - seen
