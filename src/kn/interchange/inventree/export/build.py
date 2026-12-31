"""Compare permitted KN values with the counterpart and build one deterministic plan.

An object KN has not written is created. A field KN wrote is updated when KN is the side that
changed. A counterpart edit of a KN-owned field is a conflict: apply records the claim and does
not overwrite it. After a review, the plan leaves an accepted edit alone and offers the KN value
in place of a rejected one. Nothing is deleted.
"""

from dataclasses import dataclass, field
from itertools import chain

from kn.evidence.ranking import Audience
from kn.interchange.export.model import Snapshot
from kn.interchange.export.naming import Named, named_objects
from kn.interchange.export.render import NO_KEY
from kn.interchange.inventree.export.bodies import incomplete, parents, unavailable, wire
from kn.interchange.inventree.export.choose import (
    Candidate,
    collect,
    undecided,
)
from kn.interchange.inventree.export.model import (
    METADATA,
    NO_OBJECT,
    NO_OWNER,
    NO_PART,
    NOT_OURS,
    ORDER,
    OWNER_EDIT,
    TIED_RANK,
    WAITING,
    Blocked,
    ExportPlan,
    FieldChange,
    ObjectChange,
    PlanConflict,
    estimate_for,
)
from kn.interchange.inventree.export.parameters import (
    TEMPLATE,
    check_units,
    parameter_group,
    templates,
)
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.review import FieldHistory
from kn.interchange.inventree.export.shapes import Group, Link, Remote, holds, rights
from kn.interchange.inventree.losses import NOT_REPRESENTABLE, loss_report
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.compare import decide
from kn.interchange.sync.model import ACTION_REVIEW, Decision, FieldView
from kn.interchange.sync.sent import Sent, SentValues, keeps

_CREATED = frozenset({"created_by_kn", "template_created_by_kn"})
METADATA_CALLS = 2
_KN_RANK = "first_party"
_OWNER_RANK = "owner_entered"


def build_plan(
    *,
    instance: str,
    export_profile: ExportProfile,
    adapter: InventreeProfile,
    schema_digest: str,
    contract: InterchangeContract,
    snapshot: Snapshot,
    audience: Audience,
    owners: tuple[FieldOwner, ...],
    remotes: tuple[Remote, ...],
    bindings: tuple[Binding, ...],
    last_writes: SentValues,
    history: FieldHistory | None = None,
    waiting: frozenset[str] = frozenset(),
) -> ExportPlan:
    """One plan. The same inputs produce the same document and the same plan ID."""
    chosen, excluded = collect(snapshot, adapter, owners, audience)
    named = named_objects(snapshot, contract, audience)
    identities = _identities(named)
    readable = {kn_id for _class_id, kn_id in named}
    bound = _bindings(bindings)
    compared = _Compared(
        instance,
        contract,
        last_writes,
        history or FieldHistory(),
        {
            Link(item.resource, item.counterpart_key): kn_id
            for (_, kn_id, series), item in bound.items()
            if not series
        },
    )
    remote_by_key = {(item.resource, item.key): item for item in remotes}
    objects: list[ObjectChange] = []
    conflicts: list[PlanConflict] = []
    blocked: list[Blocked] = []
    groups = check_units(_groups(chosen), bound, remote_by_key, blocked)
    # Nothing is written to an object of an unsettled identity change, and nothing refers to it.
    ready: set[tuple[str, str, str]] = {key for key in bound if key[1] not in waiting}
    # Plan templates after their owners are known. Apply still creates them first.
    for group in chain(groups, templates(groups, objects)):
        if group.kn_id in waiting:
            blocked.append(Blocked(group.resource, group.kn_id, group.series, WAITING))
            continue
        if not _is_named(group, contract, named, readable):
            ready.discard((group.resource, group.kn_id, group.series))
            blocked.append(Blocked(group.resource, group.kn_id, group.series, NO_KEY))
            continue
        _place(
            group,
            export_profile,
            adapter,
            compared,
            identities,
            bound,
            remote_by_key,
            ready,
            objects,
            conflicts,
            blocked,
        )
    ordered = tuple(sorted(objects, key=_object_order))
    held = tuple(sorted(conflicts, key=_conflict_order))
    stopped = tuple(sorted(blocked, key=_blocked_order))
    # A create, or an update that binds an object found by its natural key, reads and then
    # writes the metadata.
    metadata = METADATA_CALLS * sum(
        _metadata(adapter, item.resource)
        and (item.action == "create" or (item.resource, item.kn_id, item.series) not in bound)
        for item in ordered
    )
    return ExportPlan(
        instance,
        export_profile.profile_id,
        adapter.profile_id,
        schema_digest,
        contract.version,
        contract.digest,
        ordered,
        held,
        stopped,
        _losses(adapter, contract),
        excluded,
        estimate_for(ordered, held, metadata),
        undecided(snapshot, adapter),
        claims=_claims(chosen, named, (*ordered, *held)),
    )


def _is_named(
    group: Group, contract: InterchangeContract, named: Named, readable: set[str]
) -> bool:
    """Whether the audience may read a complete key of the object, or of the one it belongs to."""
    if not group.kn_id:
        return True
    if contract.classes_by_id[group.class_id].kind == "object":
        return (group.class_id, group.kn_id) in named
    return group.kn_id in readable


def _claims(
    chosen: tuple[Candidate, ...],
    named: Named,
    planned: tuple[ObjectChange | PlanConflict, ...],
) -> tuple[str, ...]:
    """The claims behind the values and the identity attributes of the planned objects."""
    objects = {item.kn_id for item in planned}
    found = {item.claim for item in chosen if item.claim and item.kn_id in objects}
    for item in planned:
        shown = named.get((item.class_id, item.kn_id), {})
        found |= {attribute.claim_key for attribute in shown.values()}
    return tuple(sorted(found))


@dataclass(frozen=True, slots=True)
class _Compared:
    """What a field is compared with besides the counterpart value."""

    instance: str
    contract: InterchangeContract
    last_writes: SentValues
    history: FieldHistory
    bound: dict[Link, str]
    # Objects found by their natural key. Apply binds one only when it has a change of its own.
    matched: dict[Link, str] = field(default_factory=dict)


def _place(
    group: Group,
    export_profile: ExportProfile,
    adapter: InventreeProfile,
    compared: _Compared,
    identities: dict[tuple[str, str], dict[str, str]],
    bound: dict[tuple[str, str, str], Binding],
    remotes: dict[tuple[str, str], Remote],
    ready: set[tuple[str, str, str]],
    objects: list[ObjectChange],
    conflicts: list[PlanConflict],
    blocked: list[Blocked],
) -> None:
    mapping = adapter.resource(group.resource)
    if mapping is None:
        return
    binding = bound.get((group.resource, group.kn_id, group.series))
    remote = _remote(group, mapping, binding, remotes, identities)
    if remote is not None and binding is None:
        compared.matched[Link(remote.resource, remote.key)] = group.kn_id
    # Checked before the parents, so that no supplier part is created only for this object.
    lacking = incomplete(group, identities, ready) if remote is None else None
    if lacking is not None:
        ready.discard((group.resource, group.kn_id, group.series))
        blocked.append(Blocked(group.resource, group.kn_id, group.series, lacking))
        return
    if (remote is None or group.resource != "parameter") and not parents(
        group, export_profile, adapter, identities, ready, objects
    ):
        parent_reason = NO_OWNER if group.resource == "parameter" else NO_PART
        blocked.append(Blocked(group.resource, group.kn_id, group.series, parent_reason))
        return
    reason = unavailable(group, export_profile, mapping, bound)
    if reason is not None:
        blocked.append(Blocked(group.resource, group.kn_id, group.series, reason))
        return
    if remote is None:
        _create(group, mapping, identities, objects, ready, adapter)
        return
    if mapping.capabilities.scope in _CREATED and binding is None:
        blocked.append(Blocked(group.resource, group.kn_id, group.series, NOT_OURS))
        return
    _compare(group, mapping, remote, binding, compared, ready, objects, conflicts, blocked)


def _compare(
    group: Group,
    mapping: ResourceMapping,
    remote: Remote,
    binding: Binding | None,
    compared: _Compared,
    ready: set[tuple[str, str, str]],
    objects: list[ObjectChange],
    conflicts: list[PlanConflict],
    blocked: list[Blocked],
) -> None:
    """Plan the changes and the conflicts of an object that InvenTree already has."""
    changes, found = _differences(group, remote, binding, compared)
    conflicts.extend(found)
    absent = _unbound(mapping, changes, ready)
    if absent:
        reason = NO_OBJECT + ", ".join(sorted(absent))
        blocked.append(Blocked(group.resource, group.kn_id, group.series, reason))
    fields = tuple(item for item in changes if item.field_id not in absent)
    if fields:
        objects.append(_update(group, remote.key, fields))
        ready.add((group.resource, group.kn_id, group.series))


def _unbound(
    mapping: ResourceMapping, changes: tuple[FieldChange, ...], ready: set[tuple[str, str, str]]
) -> set[str]:
    """The changed references whose new object is neither bound nor in the plan."""
    references = {item.field_id: item.reference for item in mapping.fields if item.reference}
    return {
        item.field_id
        for item in changes
        if item.field_id in references
        and (references[item.field_id], str(item.after), "") not in ready
    }


def _remote(
    group: Group,
    mapping: ResourceMapping,
    binding: Binding | None,
    remotes: dict[tuple[str, str], Remote],
    identities: dict[tuple[str, str], dict[str, str]],
) -> Remote | None:
    """The counterpart object of the binding, or one with the same natural key."""
    remote = None if binding is None else remotes.get((group.resource, binding.counterpart_key))
    if remote is None and mapping.capabilities.scope not in _CREATED:
        return _by_identity(group, remotes, identities)
    return remote


def _create(
    group: Group,
    mapping: ResourceMapping,
    identities: dict[tuple[str, str], dict[str, str]],
    objects: list[ObjectChange],
    ready: set[tuple[str, str, str]],
    adapter: InventreeProfile,
) -> None:
    if not mapping.capabilities.create and group.resource not in {"part", "part_category"}:
        return
    fields = tuple(_change(item, None) for item in group.fields)
    objects.append(
        ObjectChange(
            group.resource,
            group.class_id,
            group.kn_id,
            group.series,
            "create",
            None,
            fields,
            wire(group, identities, adapter),
            rights(group),
        )
    )
    ready.add((group.resource, group.kn_id, group.series))


def _update(group: Group, key: str, fields: tuple[FieldChange, ...]) -> ObjectChange:
    return ObjectChange(
        group.resource,
        group.class_id,
        group.kn_id,
        group.series,
        "update",
        key,
        fields,
        {},
        rights(group),
    )


def _differences(
    group: Group,
    remote: Remote,
    binding: Binding | None,
    compared: _Compared,
) -> tuple[tuple[FieldChange, ...], tuple[PlanConflict, ...]]:
    key = "" if binding is None else binding.counterpart_key
    found = [
        _difference(group, key, item, _current(remote, item, compared), compared)
        for item in group.fields
        if not _unread(remote, key, item, compared)
    ]
    return (
        tuple(item for item in found if isinstance(item, FieldChange)),
        tuple(item for item in found if isinstance(item, PlanConflict)),
    )


def _current(remote: Remote, item: Candidate, compared: _Compared) -> object:
    """What InvenTree holds. A reference is the KN ID of its object when that one is known."""
    link = remote.links.get(item.field_id)
    if link is None:
        return remote.values.get(item.field_id)
    if (kn_id := compared.bound.get(link)) is not None:
        return kn_id
    return item.value if compared.matched.get(link) == item.value else link.document()


def _unread(remote: Remote, key: str, item: Candidate, compared: _Compared) -> bool:
    """The metadata was not read, because KN's value is still the last one that it wrote."""
    if item.carrier != METADATA or item.field_id in remote.values:
        return False
    return keeps(compared.last_writes.get((remote.resource, key, item.field_id), ()), item.value)


def _difference(
    group: Group, key: str, item: Candidate, current: object, compared: _Compared
) -> FieldChange | PlanConflict | None:
    """The write or the conflict of one field, or None when there is nothing to do."""
    if holds(compared.contract, item.field_id, item.value, current, item.scale):
        return None
    target = (group.resource, key, item.field_id)
    receipt = compared.history.receipts.get(target)
    decision = _decision(item, current, compared.last_writes.get(target, ()), compared.contract)
    if decision.write:
        return _change(item, current, receipt)
    if decision.claim is None or not key:
        return None
    reason = TIED_RANK if decision.action == ACTION_REVIEW else OWNER_EDIT
    arrived = compared.history.arrived.get(target)
    conflict = _conflict(group, key, item, current, reason, arrived)
    verdict = compared.history.verdict(conflict, compared.instance)
    if verdict is None:
        return conflict
    return None if verdict.accepted else _change(item, current, receipt, verdict.decision_id)


def _decision(
    item: Candidate, current: object, sent: tuple[Sent, ...], contract: InterchangeContract
) -> Decision:
    spec = contract.fields_by_id.get(item.field_id)
    last = sent[0].value if sent else None
    if not sent:
        base: object = current if _empty(current) else item.value
    elif any(_left(contract, item, value.value, current) for value in sent):
        # The counterpart keeps a value that KN left there, so only KN can have changed.
        base = last = current
    else:
        base = last
    return decide(
        FieldView(
            field_id=item.field_id,
            owner="kn",
            base=base,
            kn=item.value,
            counterpart=current,
            last_write=last,
            claim_rank=_OWNER_RANK,
            kn_rank=_KN_RANK,
            value_kind=None if spec is None else spec.value_kind,
            unit=None if spec is None else spec.unit,
            scale=item.scale,
        )
    )


def _groups(chosen: tuple[Candidate, ...]) -> tuple[Group, ...]:
    grouped: dict[tuple[str, str, str], list[Candidate]] = {}
    for item in chosen:
        resource = "parameter" if item.resource == TEMPLATE else item.resource
        grouped.setdefault((resource, item.kn_id, item.series), []).append(item)
    groups = [
        parameter_group(items)
        if resource == "parameter"
        else Group(
            resource,
            items[0].class_id,
            kn_id,
            series,
            tuple(sorted(items, key=lambda item: (item.field_id, item.native))),
            items[0].subject_resource,
        )
        for (resource, kn_id, series), items in grouped.items()
    ]
    return tuple(
        sorted(groups, key=lambda item: _object_order_key(item.resource, item.kn_id, item.series))
    )


def _change(
    item: Candidate, before: object, receipt: str | None = None, decision: str | None = None
) -> FieldChange:
    return FieldChange(
        item.field_id,
        item.native,
        "kn",
        before,
        item.value,
        item.scale,
        item.carrier,
        receipt,
        decision,
    )


def _conflict(
    group: Group, key: str, item: Candidate, current: object, reason: str, receipt: str | None
) -> PlanConflict:
    return PlanConflict(
        group.resource,
        group.class_id,
        group.kn_id,
        group.series,
        key,
        item.field_id,
        item.value,
        current,
        reason,
        item.scale,
        receipt,
    )


def _bindings(bindings: tuple[Binding, ...]) -> dict[tuple[str, str, str], Binding]:
    return {
        (item.resource, item.subject, item.series): item
        for item in bindings
        if item.ended_at is None and item.status == "active"
    }


def _identities(named: Named) -> dict[tuple[str, str], dict[str, str]]:
    return {
        key: {field_id: str(item.value["normalized"]) for field_id, item in shown.items()}
        for key, shown in named.items()
    }


def _by_identity(
    group: Group,
    remotes: dict[tuple[str, str], Remote],
    identities: dict[tuple[str, str], dict[str, str]],
) -> Remote | None:
    identity = identities.get((group.class_id, group.kn_id), {})
    wanted = _natural(group, identity)
    if wanted is None:
        return None
    matches = [
        remote
        for (resource, _key), remote in remotes.items()
        if resource == group.resource and _natural_remote(group.resource, remote) == wanted
    ]
    if len(matches) == 1:
        return matches[0]
    return None


def _natural(group: Group, identity: dict[str, str]) -> tuple[object, ...] | None:
    values = {item.field_id: item.value for item in group.fields}
    values.update(identity)
    if group.resource == "company":
        return _one(values.get("organization.name"))
    if group.resource == "manufacturer_part":
        return _one(values.get("part.mpn"))
    if group.resource == "supplier_part":
        return _one(values.get("offer.sku"))
    if group.resource == "parameter_template":
        return _one(group.series)
    return None


def _natural_remote(resource: str, remote: Remote) -> tuple[object, ...] | None:
    if resource == "company":
        return _one(remote.values.get("organization.name"))
    if resource == "manufacturer_part":
        return _one(remote.values.get("part.mpn"))
    if resource == "supplier_part":
        return _one(remote.values.get("offer.sku"))
    if resource == "parameter_template":
        return _one(remote.values.get("parameter.native_name"))
    return None


def _one(value: object) -> tuple[object, ...] | None:
    if value is None or value == "":
        return None
    return (value,)


def _losses(adapter: InventreeProfile, contract: InterchangeContract) -> tuple[dict[str, str], ...]:
    rows = [
        {"field_id": item.field_id, "reason": item.reason or ""}
        for item in loss_report(adapter, contract)
        if item.classification == NOT_REPRESENTABLE
    ]
    return tuple(sorted(rows, key=lambda item: item["field_id"]))


def _metadata(adapter: InventreeProfile, resource: str) -> bool:
    mapping = adapter.resource(resource)
    return mapping is not None and mapping.binding == "metadata"


def _left(contract: InterchangeContract, item: Candidate, sent: object, current: object) -> bool:
    if sent is None:
        return _empty(current)
    return holds(contract, item.field_id, sent, current, item.scale)


def _empty(value: object) -> bool:
    return value is None or value == "" or value == []


def _object_order(item: ObjectChange) -> tuple[int, str, str, str]:
    return _object_order_key(item.resource, item.kn_id, item.series)


def _object_order_key(resource: str, kn_id: str, series: str) -> tuple[int, str, str, str]:
    rank = ORDER.index(resource) if resource in ORDER else len(ORDER)
    return (rank, kn_id, series, resource)


def _conflict_order(item: PlanConflict) -> tuple[str, str, str, str]:
    return (item.resource, item.kn_id, item.series, item.field_id)


def _blocked_order(item: Blocked) -> tuple[str, str, str]:
    return (item.resource, item.kn_id, item.series)
