"""Whose events the worker delivers, and who receives them.

Imports and literals only. A receiving module adds its handler here, under the event's type; the
handler goes through ``modules.common.events.handle_once``.
"""

from collections.abc import Mapping, Sequence

from ..modules.common.events import EventHandler
from ..modules.common.ledger import Ledger
from ..modules.s01_identity.ledger import LEDGER as identity_ledger
from ..modules.s04_entitlements.ledger import LEDGER as entitlements_ledger
from ..modules.s05_library.ledger import LEDGER as library_ledger
from ..modules.s06_content_prep.ledger import LEDGER as content_ledger
from ..modules.s07_quality.ledger import LEDGER as quality_ledger
from ..modules.s08_practice.ledger import LEDGER as practice_ledger
from ..modules.s09_exams.ledger import LEDGER as exams_ledger
from ..modules.s10_assistant.ledger import LEDGER as assistant_ledger
from ..modules.s11_progress.handlers import on_exam_scored, on_help_opened, on_practice_scored
from ..modules.s11_progress.ledger import LEDGER as progress_ledger
from ..modules.s12_agent_ops.ledger import LEDGER as agent_ops_ledger

LEDGERS: tuple[Ledger, ...] = (
    identity_ledger,
    entitlements_ledger,
    library_ledger,
    practice_ledger,
    exams_ledger,
    progress_ledger,
    content_ledger,
    quality_ledger,
    assistant_ledger,
    agent_ops_ledger,
)
EVENT_HANDLERS: Mapping[str, Sequence[EventHandler]] = {
    "ExamScored": (on_exam_scored,),
    "HelpOpened": (on_help_opened,),
    "PracticeScored": (on_practice_scored,),
}
