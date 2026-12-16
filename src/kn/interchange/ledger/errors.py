"""Diagnostics for exchange-ledger rows. Rejected values stay out of the hint."""

from collections.abc import Sequence

from kn.contracts.diagnostics import ContractError


class LedgerError(ContractError):
    """The first diagnostic is the message; `diagnostics` keeps every finding."""

    def __init__(self, diagnostics: Sequence[ContractError]) -> None:
        items = tuple(diagnostics)
        if not items:
            raise ValueError("a ledger error needs a diagnostic")
        self.diagnostics = items
        first = items[0]
        super().__init__(first.location, first.rule, first.hint)
