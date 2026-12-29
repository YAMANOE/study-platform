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
from ..modules.s08_practice.ledger import LEDGER as practice_ledger

LEDGERS: tuple[Ledger, ...] = (identity_ledger, entitlements_ledger, library_ledger, practice_ledger)
EVENT_HANDLERS: Mapping[str, Sequence[EventHandler]] = {}
