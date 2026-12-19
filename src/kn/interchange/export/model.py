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
class ObservationSnapshot:
    """One observation of a subject. Readings share the condition set that groups the claims."""

    class_id: str
    subject_kn_id: str
    subject_class: str
    readings: tuple[Reading, ...] = ()
    revised_at: str | None = None


@dataclass(frozen=True, slots=True)
class RelationSnapshot:
    """One relation between two objects in the snapshot."""

    class_id: str
    source_kn_id: str
    source_class: str
    target_kn_id: str
    target_class: str
    readings: tuple[Reading, ...] = ()
    revised_at: str | None = None


@dataclass(frozen=True, slots=True)
class ExportLoss:
    """An observation or relation the snapshot cannot carry. The reason names no value."""

    reason: str
    class_id: str | None = None
    kn_id: str | None = None
    field_id: str | None = None


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Objects, observations and relations read from one repeatable snapshot."""

    as_of: str
    objects: tuple[ObjectSnapshot, ...] = ()
    observations: tuple[ObservationSnapshot, ...] = ()
    relations: tuple[RelationSnapshot, ...] = ()
    omissions: tuple[ExportLoss, ...] = ()


@dataclass(frozen=True, slots=True)
class Selection:
    """Records a package will carry, losses, and per-source rights counts."""

    documents: tuple[tuple[str, dict[str, Any]], ...] = ()
    losses: tuple[dict[str, Any], ...] = ()
    excluded: dict[str, int] = field(default_factory=dict)
    written_sources: dict[str, int] = field(default_factory=dict)
    excluded_sources: dict[str, int] = field(default_factory=dict)
