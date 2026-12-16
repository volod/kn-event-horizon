"""Ledger diagnostics for sync decisions. Hints do not repeat rejected values."""

from kn.interchange.ledger.checks import problem
from kn.interchange.ledger.errors import LedgerError


def refuse(rule: str, hint: str) -> LedgerError:
    """One diagnostic with an empty location. The hint names the rule, not the value."""
    return LedgerError((problem((), rule, hint),))
