"""One interchange snapshot: identity objects and the field readings to package."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from kn.evidence.model import Claim
from kn.identity.model import SourceKey
from kn.interchange.claim_reference import PRODUCER
from kn.interchange.export.evidenced import Stated

# The object that an observation claim belongs to now, or none when a split leaves it open.
type ClaimOwner = Callable[[Claim], str | None]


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
    # The stored claim. The provenance can name the claim of another instance instead.
    claim_key: str | None = None
    # One value of a set field, which can have several readings with the same conditions. The best
    # one comes first.
    member: bool = False


@dataclass(frozen=True, slots=True)
class ObjectSnapshot:
    """Lifecycle, published identity and field readings for one class of a KN ID."""

    kn_id: str
    class_id: str
    state: str
    redirects: tuple[str, ...] = ()
    # In journal order. The audience decides which statement of a field stands.
    identifiers: tuple[Stated, ...] = ()
    attributes: tuple[Stated, ...] = ()
    readings: tuple[Reading, ...] = ()
    verification: dict[str, Any] | None = None
    # Every class of the object with its validity, also those that have ended.
    classes: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class Statement:
    """One current claim of an observation or a relation, before condition sets become records."""

    kn_id: str
    class_id: str
    field_id: str
    conditions: dict[str, Any]
    reading: Reading
    # The source record that states it.
    record: SourceKey


@dataclass(frozen=True, slots=True)
class ObservationSnapshot:
    """One observation of a subject. Readings share the condition set that groups the claims."""

    class_id: str
    subject_kn_id: str
    subject_class: str
    readings: tuple[Reading, ...] = ()


@dataclass(frozen=True, slots=True)
class RelationSnapshot:
    """One relation between two objects in the snapshot."""

    class_id: str
    source_kn_id: str
    source_class: str
    target_kn_id: str
    target_class: str
    readings: tuple[Reading, ...] = ()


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


def attributed(snapshot: Snapshot, producer: str) -> Snapshot:
    """The snapshot with `producer` on every claim that no other instance produced."""

    def named(readings: tuple[Reading, ...]) -> tuple[Reading, ...]:
        return tuple(
            item
            if item.provenance is None
            else replace(item, provenance={PRODUCER: producer, **item.provenance})
            for item in readings
        )

    return replace(
        snapshot,
        objects=tuple(replace(item, readings=named(item.readings)) for item in snapshot.objects),
        observations=tuple(
            replace(item, readings=named(item.readings)) for item in snapshot.observations
        ),
        relations=tuple(
            replace(item, readings=named(item.readings)) for item in snapshot.relations
        ),
    )
