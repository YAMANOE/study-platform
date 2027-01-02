"""Practice errors. An error whose answer carries more than a code sets it in ``extra``."""

import uuid

from ..common.exceptions import (
    ContentTooLargeError,
    ResourceExistsError,
    ResourceNotFoundError,
    ServiceUnavailableError,
    ValidationError,
)
from .constants import SHEET_MAX_BYTES
from .schemas import PositionRead, SheetRead


class NoPositionError(ResourceNotFoundError):
    public_detail = "No position is saved for this activity."
    code = "no_position"


class NoSheetError(ResourceNotFoundError):
    public_detail = "No sheet is saved for this activity."
    code = "no_sheet"


class NoRejectedCopyError(ResourceNotFoundError):
    public_detail = "No such copy."
    code = "no_rejected_copy"


class NoArchivedSheetError(ResourceNotFoundError):
    public_detail = "No such archived sheet."
    code = "no_archived_sheet"


class NoHintsError(ResourceNotFoundError):
    public_detail = "No hints are prepared for this question."
    code = "no_hints"


class HintOutOfOrderError(ResourceExistsError):
    """The second hint counts on the first having been read (D95, D96)."""

    public_detail = "Open the first hint before the second."
    code = "hint_out_of_order"


class StalePositionError(ResourceExistsError):
    """A later write was stored already (D228)."""

    public_detail = "A later position is already saved."
    code = "stale_position"

    def __init__(self, stored: PositionRead) -> None:
        super().__init__(f"stale position for {stored.activity_id}")
        self.extra = {"position": stored.model_dump(mode="json")}


class SheetConflictError(ResourceExistsError):
    """The sheet changed since the caller read it. Both copies are kept (D109)."""

    public_detail = "This sheet was changed somewhere else. Both copies are kept."
    code = "sheet_conflict"

    def __init__(self, stored: SheetRead, rejected_copy_id: uuid.UUID) -> None:
        super().__init__(f"sheet conflict on {stored.activity_id}")
        self.extra = {"sheet": stored.model_dump(mode="json"), "rejected_copy_id": str(rejected_copy_id)}


class SheetLimitError(ValidationError):
    public_detail = "This sheet holds more than one sheet can."
    code = "sheet_limit"

    def __init__(self, limit: str, maximum: int, received: int) -> None:
        super().__init__(f"{received} {limit}, over {maximum}")
        self.extra = {"limit": limit, "maximum": maximum, "received": received}


class SheetTooLargeError(ContentTooLargeError):
    public_detail = "This request is larger than a sheet can be."
    code = "sheet_too_large"

    def __init__(self) -> None:
        super().__init__(f"body over {SHEET_MAX_BYTES} bytes")
        self.extra = {"maximum_bytes": SHEET_MAX_BYTES}


class SheetChangedError(ResourceExistsError):
    """What is on the student's screen is not the sheet that is saved."""

    public_detail = "The saved sheet is at another revision."
    code = "sheet_changed"


class NothingToCorrectError(ValidationError):
    public_detail = "Nothing is written on this sheet."
    code = "nothing_to_correct"


class CorrectionUnavailableError(ServiceUnavailableError):
    """No model that can read a sheet is set up, or it gave no answer that holds together. No attempt is counted."""

    public_detail = "Sheets are not corrected now."
    code = "correction_unavailable"

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.extra = {"message": "التصحيح غير جاهز بعد."}


class NoBankQuestionsError(ResourceNotFoundError):
    public_detail = "No checked questions are prepared for this lesson."
    code = "no_bank_questions"


class NoSimilarQuestionError(ResourceNotFoundError):
    public_detail = "The bank has no other question like this one."
    code = "no_similar_question"


class NoBankAttemptError(ResourceNotFoundError):
    """Also for another student's attempt."""

    public_detail = "No such attempt."
    code = "no_bank_attempt"


class NoBankOptionError(ResourceNotFoundError):
    public_detail = "This question has no such option."
    code = "no_such_option"


class BankAttemptFinishedError(ResourceExistsError):
    """It was solved, or its solution is open: another answer would show nothing."""

    public_detail = "This question is finished."
    code = "attempt_finished"


class QuestionWithdrawnError(ResourceExistsError):
    """What the student did stays on record. They are given another question instead (D114)."""

    public_detail = "This question was taken back for review."
    code = "question_withdrawn"

    def __init__(self, question: str) -> None:
        super().__init__(f"{question} may not be given")
        self.extra = {"message": "سحبنا هذا السؤال لمراجعته، ولن يُحسب عليك. انتقل إلى سؤال آخر."}
