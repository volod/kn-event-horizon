"""One interchange snapshot: identity objects and the field readings to package."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Reading:
    """One field of one object, as canonical selection and change tracking left it."""

    field_id: str
    change: str
    value: Any = None
    has_value: bool = False
    missing_reason: str | None = None
    unit: str | None = None
    qualifier: str | None = None
    conditions: dict[str, Any] | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    has_validity: bool = False
    provenance: dict[str, str] | None = None
    verification: dict[str, Any] | None = None
    rights: str | None = None
    source_id: str | None = None
    changed_at: str | None = None


@dataclass(frozen=True, slots=True)
class ObjectSnapshot:
    """Lifecycle, published identity and field readings for one KN ID."""

    kn_id: str
    class_id: str
    state: str
    redirects: tuple[str, ...] = ()
    identifiers: tuple[dict[str, Any], ...] = ()
    attributes: tuple[dict[str, str], ...] = ()
    readings: tuple[Reading, ...] = ()
    verification: dict[str, Any] | None = None
    revised_at: str | None = None


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Objects read from one repeatable snapshot, at one as-of instant."""

    as_of: str
    objects: tuple[ObjectSnapshot, ...] = ()


@dataclass(frozen=True, slots=True)
class Selection:
    """Records a package will carry, losses, and per-source rights counts."""

    documents: tuple[tuple[str, dict[str, Any]], ...] = ()
    losses: tuple[dict[str, Any], ...] = ()
    excluded: dict[str, int] = field(default_factory=dict)
    written_sources: dict[str, int] = field(default_factory=dict)
    excluded_sources: dict[str, int] = field(default_factory=dict)
