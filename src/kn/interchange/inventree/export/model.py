"""A dry-run export plan. Its ID is the digest of its canonical document."""

from dataclasses import asdict, dataclass, field
from typing import Any

from kn.interchange.ledger.keys import digest

# Companies and templates first, then parts the later objects point at, then those objects.
ORDER = (
    "company",
    "parameter_template",
    "part_category",
    "part",
    "manufacturer_part",
    "supplier_part",
    "supplier_price_break",
    "parameter",
    "attachment",
)
OWNER_EDIT = "owner_edit"
TIED_RANK = "tied_rank"
NO_OWNER = "missing owner"
NO_PART = "no bound part; part creation is off"
NO_CATEGORY = "category creation is off"
# InvenTree has one template of a name, one parameter of a template and object, and text limits.
NAME_TAKEN = "another template has this name, which InvenTree compares without case"
PLACE_TAKEN = "InvenTree keeps one value of a parameter, and another reading of KN has the place"
OWNER_VALUE = "InvenTree has this parameter already, without a binding of KN"
# Followed by the field ID of the text.
TOO_LONG = "longer than InvenTree accepts: "
CREATE_OFF = "the adapter profile does not create this resource"
# Followed by the field IDs that a create needs and the plan does not have.
MISSING = "missing "
# Followed by the reference fields whose new object is neither bound nor planned.
NO_OBJECT = "missing object of "
# Followed by the reference that InvenTree refuses, because the company does not have that role.
NO_ROLE = "the company has no role flag for "
GONE = "InvenTree no longer has this object; the next import ends its binding"
KNOWN_HERE = "InvenTree no longer has this object, and KN has its values only from there"
MOVED = "its owner moved this object in InvenTree; move it back or delete it"
# Followed by the fields and the counterpart key of the object.
OUTDATED = "InvenTree still has what KN wrote, and KN has no value to send for it now: "
WAITING = "an identity change waits for the owner or the next import"
PROBE_REQUESTS = 2
METADATA = "metadata"


@dataclass(frozen=True, slots=True)
class FieldChange:
    """One KN-owned field. `before` is the counterpart value, or None when creating.

    `last_receipt` is the receipt of the field's last KN write when the plan was built. `decision`
    is the review decision that lets this change replace a counterpart edit.
    """

    field_id: str
    native: str
    owner: str
    before: object
    after: object
    scale: int | None
    carrier: str
    last_receipt: str | None = None
    decision: str | None = None


@dataclass(frozen=True, slots=True)
class ObjectChange:
    """One create or update. `wire` holds API values that are not interchange fields.

    The `counterpart_key` of a create names the gone object that the new one replaces, if any.
    """

    resource: str
    class_id: str
    kn_id: str
    series: str
    action: str
    counterpart_key: str | None
    fields: tuple[FieldChange, ...]
    wire: dict[str, object]
    rights: str


@dataclass(frozen=True, slots=True)
class PlanConflict:
    """A KN-owned field that apply records and does not overwrite until a review rejects it."""

    resource: str
    class_id: str
    kn_id: str
    series: str
    counterpart_key: str
    field_id: str
    kn_value: object
    counterpart_value: object
    reason: str
    scale: int | None
    last_receipt: str | None = None


@dataclass(frozen=True, slots=True)
class Blocked:
    """An object the plan does not write, and why. The reason does not include the value."""

    resource: str
    kn_id: str
    series: str
    reason: str


@dataclass(frozen=True, slots=True)
class Undecided:
    """Values of a mapped field that the plan leaves out, and how many. It names no value.

    The readings of the field tie, or InvenTree has no place for another member of its set.
    """

    class_id: str
    kn_id: str
    field_id: str
    reason: str
    count: int = 1


@dataclass(frozen=True, slots=True)
class ExportPlan:
    """The dry-run document `kn inventree plan` stores."""

    instance: str
    export_profile: str
    adapter_profile: str
    schema_digest: str
    contract_version: str
    contract_digest: str
    objects: tuple[ObjectChange, ...]
    conflicts: tuple[PlanConflict, ...]
    blocked: tuple[Blocked, ...]
    losses: tuple[dict[str, str], ...]
    excluded_rights: int
    estimate: dict[str, int]
    undecided: tuple[Undecided, ...] = ()
    # The entity classes of each named object. A plan ends when one of them changes.
    classes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # The claims behind the values of the planned objects. A plan ends when one is withdrawn.
    claims: tuple[str, ...] = ()

    def document(self) -> dict[str, Any]:
        """The canonical body. The plan ID is its digest, so the body does not carry the ID."""
        return {
            "adapter_profile": self.adapter_profile,
            "blocked": [_blocked(item) for item in self.blocked],
            "claims": list(self.claims),
            "classes": {kn_id: list(found) for kn_id, found in self.classes.items()},
            "conflicts": [_conflict(item) for item in self.conflicts],
            "contract_digest": self.contract_digest,
            "contract_version": self.contract_version,
            "estimate": dict(self.estimate),
            "excluded_rights": self.excluded_rights,
            "export_profile": self.export_profile,
            "instance": self.instance,
            "losses": [dict(item) for item in self.losses],
            "objects": [_object(item) for item in self.objects],
            "schema_digest": self.schema_digest,
            "undecided": [asdict(item) for item in self.undecided],
        }

    @property
    def plan_id(self) -> str:
        return digest(self.document())


def plan_from_document(document: dict[str, Any]) -> ExportPlan:
    """The plan a stored document describes. The caller has already checked its digest."""
    objects = tuple(_load_object(item) for item in document["objects"])
    conflicts = tuple(_load_conflict(item) for item in document["conflicts"])
    blocked = tuple(
        Blocked(item["resource"], item["kn_id"], item["series"], item["reason"])
        for item in document["blocked"]
    )
    losses = tuple(dict(item) for item in document["losses"])
    return ExportPlan(
        str(document["instance"]),
        str(document["export_profile"]),
        str(document["adapter_profile"]),
        str(document["schema_digest"]),
        str(document["contract_version"]),
        str(document["contract_digest"]),
        objects,
        conflicts,
        blocked,
        losses,
        int(document["excluded_rights"]),
        {str(key): int(value) for key, value in document["estimate"].items()},
        tuple(Undecided(**item) for item in document["undecided"]),
        {str(kn_id): tuple(found) for kn_id, found in document["classes"].items()},
        tuple(map(str, document["claims"])),
    )


def _load_object(item: dict[str, Any]) -> ObjectChange:
    return ObjectChange(
        item["resource"],
        item["class_id"],
        item["kn_id"],
        item["series"],
        item["action"],
        item["counterpart_key"],
        tuple(_load_field(field) for field in item["fields"]),
        dict(item["wire"]),
        item["rights"],
    )


def _load_field(item: dict[str, Any]) -> FieldChange:
    return FieldChange(
        item["field_id"],
        item["native"],
        item["owner"],
        item["before"],
        item["after"],
        item["scale"],
        item["carrier"],
        item["last_receipt"],
        item["decision"],
    )


def _load_conflict(item: dict[str, Any]) -> PlanConflict:
    return PlanConflict(
        item["resource"],
        item["class_id"],
        item["kn_id"],
        item["series"],
        item["counterpart_key"],
        item["field_id"],
        item["kn_value"],
        item["counterpart_value"],
        item["reason"],
        item["scale"],
        item["last_receipt"],
    )


def estimate_for(
    objects: tuple[ObjectChange, ...],
    conflicts: tuple[PlanConflict, ...],
    metadata: int,
    companies: int,
    observed: int,
) -> dict[str, int]:
    """Requests apply sends: a probe, each create or field write, its read-back, the check before an
    update, and the metadata calls (`metadata`, a read and a write for each binding stored on an
    object). A field in the metadata is merged, so its write reads the metadata first. `companies` are
    read once before their first part is written. `observed` are the checks of objects that the
    owner may have deleted or moved."""
    field_count = sum(len(item.fields) for item in objects)
    creates = sum(item.action == "create" for item in objects)
    writes = field_count + creates
    checks = sum(len(item.fields) for item in objects if item.action == "update")
    merges = sum(field.carrier == METADATA for item in objects for field in item.fields)
    reads = field_count + checks + merges + len(conflicts) + companies + observed
    total = PROBE_REQUESTS + writes + reads + metadata
    return {
        "metadata": metadata,
        "probe": PROBE_REQUESTS,
        "reads": reads,
        "total": total,
        "writes": writes,
    }


def _object(item: ObjectChange) -> dict[str, object]:
    return {
        "action": item.action,
        "class_id": item.class_id,
        "counterpart_key": item.counterpart_key,
        "fields": [_field(field) for field in item.fields],
        "kn_id": item.kn_id,
        "resource": item.resource,
        "rights": item.rights,
        "series": item.series,
        "wire": item.wire,
    }


def _field(item: FieldChange) -> dict[str, object]:
    return {
        "after": item.after,
        "before": item.before,
        "carrier": item.carrier,
        "decision": item.decision,
        "field_id": item.field_id,
        "last_receipt": item.last_receipt,
        "native": item.native,
        "owner": item.owner,
        "scale": item.scale,
    }


def _conflict(item: PlanConflict) -> dict[str, object]:
    return {
        "class_id": item.class_id,
        "counterpart_key": item.counterpart_key,
        "counterpart_value": item.counterpart_value,
        "field_id": item.field_id,
        "kn_id": item.kn_id,
        "kn_value": item.kn_value,
        "last_receipt": item.last_receipt,
        "reason": item.reason,
        "resource": item.resource,
        "scale": item.scale,
        "series": item.series,
    }


def _blocked(item: Blocked) -> dict[str, str]:
    return {
        "kn_id": item.kn_id,
        "reason": item.reason,
        "resource": item.resource,
        "series": item.series,
    }
