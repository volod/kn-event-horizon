"""The drift policy: what an instance's schema allows KN to do.

A schema that a profile covers allows reads and writes. A schema that differs allows reads only, and
only when the mapped subset is compatible with the nearest reviewed snapshot. Anything else stops
with `schema_drift`. Writes also need the owner's approval, which this policy does not decide.
"""

from typing import Literal

from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import InstanceError
from kn.interchange.inventree.snapshots import COMPATIBLE, MATCHED, Comparison

type Direction = Literal["read", "write"]

_ALLOWED: dict[str, tuple[Direction, ...]] = {
    MATCHED: ("read", "write"),
    COMPATIBLE: ("read",),
}


class DriftError(InstanceError):
    """`schema_drift` with the compatibility report that explains it."""

    def __init__(self, hint: str, comparison: Comparison | None) -> None:
        super().__init__("schema_drift", hint)
        self.comparison = comparison


def allowed(comparison: Comparison | None) -> tuple[Direction, ...]:
    """The directions that a captured schema allows. An unreviewed one allows nothing."""
    return () if comparison is None else _ALLOWED.get(comparison.status, ())


def authorize(comparison: Comparison | None, direction: Direction) -> InventreeProfile:
    """The profile to use for this direction, or a refusal with the compatibility report."""
    if comparison is None:
        raise DriftError("no reviewed snapshot covers this API version", None)
    if direction not in allowed(comparison):
        hint = (
            "writes need a profile reviewed for exactly this schema"
            if direction == "write"
            else "the mapped fields changed; review the schema diff"
        )
        raise DriftError(hint, comparison)
    return comparison.nearest
