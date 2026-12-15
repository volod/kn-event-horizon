"""Diagnostics for the interchange contract. Values from the rejected document stay out."""

from collections.abc import Sequence

from kn.contracts.diagnostics import ContractError, Location


def problem(path: Location, rule: str, hint: str) -> ContractError:
    """One value-free diagnostic at a JSON Pointer."""
    return ContractError(path, rule, hint)


class InterchangeError(ContractError):
    """The first diagnostic is the message; `diagnostics` keeps every finding."""

    def __init__(self, diagnostics: Sequence[ContractError]) -> None:
        items = tuple(diagnostics)
        if not items:
            raise ValueError("an interchange error needs a diagnostic")
        self.diagnostics = items
        first = items[0]
        super().__init__(first.location, first.rule, first.hint)
