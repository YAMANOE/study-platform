"""Account recovery errors."""

from collections.abc import Iterable

from ...common.exceptions import PermissionDeniedError, ResourceExistsError, ResourceNotFoundError, ValidationError
from .constants import Evidence


class RecoveryRefusedError(PermissionDeniedError):
    """One answer for a username nobody has, an account without a code, and a wrong code (D158)."""

    public_detail = "The username or the recovery code is incorrect."
    code = "recovery_refused"


class RequestNotFoundError(ResourceNotFoundError):
    public_detail = "No such request."
    code = "recovery_request_not_found"


class RequestNotApprovedError(ResourceExistsError):
    """Still waiting, refused, used, or approved too long ago."""

    public_detail = "This request does not open the account now."
    code = "recovery_not_approved"


class RequestDecidedError(ResourceExistsError):
    public_detail = "This request was decided already."
    code = "recovery_decided"


class OwnerOnlyError(PermissionDeniedError):
    """An approval is an owner's, always (D282), and so is whatever was referred to them (D165)."""

    public_detail = "Only an owner approves a request, or decides one that was referred."
    code = "owner_only"


class EvidenceMissingError(ValidationError):
    public_detail = "The evidence is not enough for this kind of account."
    code = "evidence_missing"

    def __init__(self, missing: Iterable[Evidence]) -> None:
        super().__init__("not enough evidence")
        self.extra = {"missing": sorted(missing)}


class AnotherRequestApprovedError(ResourceExistsError):
    """Two people hold an approval for one account: that is a conflict, and it goes to an owner."""

    public_detail = "Another request for this account is approved. Refer this one to an owner."
    code = "recovery_conflict"
