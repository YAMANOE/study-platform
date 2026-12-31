"""Why a model may not be called. The ones a student can meet carry an Arabic ``message`` to show as it is."""

from datetime import datetime

from ..common.exceptions import PermissionDeniedError, ServiceUnavailableError

UNAVAILABLE = "مساعدك غير جاهز الآن. الكتاب والفيديو والتدريب متاحة."


class ModelUnavailableError(ServiceUnavailableError):
    """No model is set up, or the owners stopped the task."""

    public_detail = "The assistant is not available now."
    code = "assistant_unavailable"

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.extra = {"message": UNAVAILABLE}


class ModelLimitError(PermissionDeniedError):
    """Only the assistant stops: books, videos and practice stay (D193)."""

    public_detail = "The assistant's limit is reached."
    code = "assistant_limit"

    def __init__(self, limit: str, message: str, again_at: datetime) -> None:
        super().__init__(limit)
        self.extra = {"limit": limit, "message": message, "again_at": again_at.isoformat()}
