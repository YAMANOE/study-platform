"""The outbox, inbox and operation tables of S11."""

from ..common.ledger import declare_ledger
from . import SCHEMA

LEDGER = declare_ledger(SCHEMA)
