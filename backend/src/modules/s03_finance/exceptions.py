"""Activation code errors. Those a student meets carry an Arabic ``message`` to show as it is."""

import uuid

from ..common.exceptions import PermissionDeniedError, ResourceExistsError, ResourceNotFoundError


class NoSuchAccountError(ResourceNotFoundError):
    public_detail = "No student account has this username."
    code = "student_not_found"


class TransferUsedError(ResourceExistsError):
    """One transfer has one code, however often it is entered."""

    public_detail = "A code was already issued for this transfer."
    code = "transfer_used"

    def __init__(self, code_id: uuid.UUID | None) -> None:
        """``None`` when that code was revoked a moment later: asking again will do."""
        super().__init__(f"transfer has code {code_id}")
        self.extra = {"code_id": str(code_id) if code_id else None}


class CodeNotFoundError(ResourceNotFoundError):
    public_detail = "No such activation code."
    code = "activation_code_not_found"


class CodeOverError(ResourceExistsError):
    public_detail = "The code was used or revoked before."
    code = "activation_code_over"


class BatchNotFoundError(ResourceNotFoundError):
    public_detail = "No such batch of codes."
    code = "code_batch_not_found"


class BatchOverError(ResourceExistsError):
    public_detail = "The batch was activated or stopped before."
    code = "code_batch_over"


class TooManyCodesError(ResourceExistsError):
    public_detail = "No more codes can be made in batches today."
    code = "codes_of_the_day_reached"

    def __init__(self, left: int) -> None:
        super().__init__(f"{left} codes left in these 24 hours")
        self.extra = {"left": left}


class ConsentBeforeCodeError(PermissionDeniedError):
    """The code is not touched: it can be typed again once there is consent (D246)."""

    public_detail = "Consent is needed before a plan can start."
    code = "consent_required"
    extra = {"message": "نحتاج موافقة ولي أمرك أولًا، أو موافقتك أنت إذا أتممت 18 سنة. رمزك محفوظ لك، أدخله بعد الموافقة."}


class CodeWrongError(ResourceNotFoundError):
    """No such code, a revoked one, or another account's: the answer is the same, so it tells nothing of other codes."""

    public_detail = "This code is not valid for this account."
    code = "activation_code_wrong"
    extra = {"message": "هذا الرمز غير صحيح."}


class CodeAlreadyUsedError(ResourceExistsError):
    public_detail = "This code was used before."
    code = "activation_code_used"
    extra = {"message": "هذا الرمز مستخدم."}


class CodeExpiredError(ResourceExistsError):
    public_detail = "This code is too old."
    code = "activation_code_expired"
    extra = {"message": "انتهت صلاحية هذا الرمز."}
