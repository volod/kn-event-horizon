"""Refusals for an InvenTree export plan. Hints name the rule, not the value."""


class ExportError(RuntimeError):
    """A plan or an apply that stops before or during a write."""

    def __init__(self, reason: str, hint: str) -> None:
        super().__init__(f"{reason}: {hint}")
        self.reason = reason
        self.hint = hint


class RefusedError(ExportError):
    """InvenTree refused the values of one create or update. Nothing of that request landed.

    `fields` are the native fields that its answer names."""

    def __init__(self, reason: str, hint: str, fields: tuple[str, ...]) -> None:
        super().__init__(reason, hint)
        self.fields = fields


class GoneError(ExportError):
    """InvenTree answered that an object does not exist."""
