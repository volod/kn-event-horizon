"""Comparison snapshots, semantic versions, and upgrade-chain records."""

import re
from dataclasses import dataclass
from typing import Self

from pydantic import Field

from kn.contracts.diagnostics import ContractError
from kn.review.model import Frozen

_VERSION = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")

CONTRACT_RANK = {"compatible": 0, "additive": 1, "breaking": 2}
EXTERNAL_RANK = {"compatible": 0, "compatible_with_review": 1, "breaking": 2}
CLASS_OF = {
    "documentation": "compatible",
    "constraint_clarification": "compatible",
    "new_optional_field": "additive",
    "new_optional_class": "additive",
    "open_enum_value": "additive",
    "rename": "additive",
    "deprecation": "additive",
    "removal": "breaking",
    "type_change": "breaking",
    "unit_change": "breaking",
    "meaning_change": "breaking",
    "optional_to_required": "breaking",
    "closed_enum_narrowed": "breaking",
    "field_removed": "breaking",
    "field_renamed": "breaking",
    "field_moved": "breaking",
    "field_retyped": "breaking",
    "field_read_only": "breaking",
    "filter_renamed": "breaking",
    "filter_retyped": "breaking",
    "endpoint_moved": "breaking",
    "method_changed": "breaking",
    "enum_narrowed": "breaking",
    "required_on_create": "compatible_with_review",
    "enum_value": "compatible_with_review",
    "pagination": "compatible_with_review",
    "authentication": "compatible_with_review",
    "nullable": "compatible_with_review",
    "filter_removed": "breaking",
}


@dataclass(frozen=True)
class SemVer:
    """A semantic version. While the major is 0, a breaking change bumps the minor."""

    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    def _order(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def __lt__(self, other: Self) -> bool:
        return self._order() < other._order()

    def __le__(self, other: Self) -> bool:
        return self._order() <= other._order()

    def __gt__(self, other: Self) -> bool:
        return self._order() > other._order()


def parse_version(value: str) -> SemVer:
    """Parse `major.minor.patch`. The hint never repeats the rejected text."""
    match = _VERSION.fullmatch(value)
    if match is None:
        raise ContractError(("version",), "version", "use a semantic version")
    major, minor, patch = (int(part) for part in match.groups())
    return SemVer(major, minor, patch)


class FieldView(Frozen):
    """One field in a contract diff, keyed by field ID outside this object."""

    value_kind: str
    logical_type: str
    unit: str | None = None
    required: bool = False
    enum: tuple[str, ...] = ()
    enum_open: bool = False
    compatibility: str = "stable"
    aliases: tuple[str, ...] = ()
    storage_field_id: str | None = None
    classes: tuple[str, ...] = ()
    partial_date: bool = False
    meaning: str = ""
    documentation: str = ""
    constraint: str = ""
    accepts: str = ""


class ClassView(Frozen):
    """One class. `signature` is the canonical identity and endpoint shape."""

    kind: str
    required: bool = False
    documentation: str = ""
    signature: str = ""


class ContractView(Frozen):
    """A normalized contract snapshot. Field and class identity is the mapping key."""

    version: str
    fields: dict[str, FieldView] = Field(default_factory=dict)
    classes: dict[str, ClassView] = Field(default_factory=dict)


class FieldRename(Frozen):
    source: str
    target: str


class UpgradeStep(Frozen):
    """A pure rename from one contract version to the next."""

    from_version: str
    to_version: str
    renames: tuple[FieldRename, ...] = ()


class UpgradeChain(Frozen):
    """The supported path to `current`. An empty step list supports only that version."""

    current: str
    steps: tuple[UpgradeStep, ...] = ()


@dataclass(frozen=True)
class Change:
    key: str
    change: str
    classification: str


@dataclass(frozen=True)
class ContractReport:
    classification: str
    required_bump: str
    actual_bump: str
    bump_ok: bool
    from_version: str
    to_version: str
    changes: tuple[Change, ...]


@dataclass(frozen=True)
class ExternalReport:
    classification: str
    from_version: str
    to_version: str
    changes: tuple[Change, ...]
