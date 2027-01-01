"""Compare permitted KN values with the counterpart and build one deterministic plan.

An object KN has not written is created. A field KN wrote is updated when KN is the side that
changed. A counterpart edit of a KN-owned field is a conflict: apply records the claim and does
not overwrite it. After a review, the plan leaves an accepted edit alone and offers the KN value
in place of a rejected one. A price break, a parameter or a template that InvenTree no longer has is
created again. Nothing is deleted.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from itertools import chain

from kn.evidence.ranking import Audience
from kn.interchange.export.model import Snapshot
from kn.interchange.export.naming import Named, named_objects
from kn.interchange.export.render import NO_KEY
from kn.interchange.inventree.export.bodies import (
    Bound,
    Identities,
    Ready,
    incomplete,
    parents,
    unavailable,
    wire,
)
from kn.interchange.inventree.export.choose import (
    PARAMETER,
    Candidate,
    collect,
)
from kn.interchange.inventree.export.compare import Compared, change, differences
from kn.interchange.inventree.export.gone import REPLACED, checks
from kn.interchange.inventree.export.grouping import groups_of, order_key
from kn.interchange.inventree.export.left_out import undecided
from kn.interchange.inventree.export.model import (
    GONE,
    KNOWN_HERE,
    MOVED,
    NO_OBJECT,
    WAITING,
    Blocked,
    ExportPlan,
    FieldChange,
    ObjectChange,
    PlanConflict,
    estimate_for,
)
from kn.interchange.inventree.export.moved import is_moved, place_checks
from kn.interchange.inventree.export.outdated import ended_fields, outdated
from kn.interchange.inventree.export.parameters import (
    TEMPLATE,
    check_units,
    templates,
)
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.review import FieldHistory
from kn.interchange.inventree.export.roles import (
    COMPANY,
    ROLE,
    Roles,
    checked_companies,
    linked_roles,
)
from kn.interchange.inventree.export.shapes import Group, Link, Remote, members, rights
from kn.interchange.inventree.export.unique import Held, Key, Places, by_preference
from kn.interchange.inventree.losses import loss_report
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.sent import SentValues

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
    source: str | None = None,
    stated_roles: Mapping[str, frozenset[str]] | None = None,
    started: frozenset[Key] = frozenset(),
) -> ExportPlan:
    """One plan. The same inputs produce the same document and the same plan ID.

    `source` is the source ID of the instance, and `stated_roles` the company roles that its imports
    have ever read, by KN ID. `started` are the creates that an apply has begun (`creates`).
    """
    chosen, excluded = collect(snapshot, adapter, owners, audience)
    left_out, withheld = undecided(snapshot, adapter, audience)
    named = named_objects(snapshot, contract, audience)
    identities = _identities(named)
    readable = {kn_id for _class_id, kn_id in named}
    bound = _bindings(bindings)
    compared = Compared(
        instance,
        contract,
        last_writes,
        history or FieldHistory(),
        {
            Link(item.resource, item.counterpart_key): kn_id
            for (_, kn_id, series), item in bound.items()
            if not series
        },
        source=source,
    )
    remote_by_key = {(item.resource, item.key): item for item in remotes}
    roles = Roles(
        adapter,
        any((row.resource, row.field_id, row.owner) == (COMPANY, ROLE, "kn") for row in owners),
        linked_roles(adapter, remotes),
        stated_roles or {},
        _held_roles(bound, remote_by_key),
    )
    inputs = _Inputs(
        export_profile,
        adapter,
        compared,
        contract,
        named,
        readable,
        identities,
        bound,
        Held.of(remotes, bound, started),
    )
    grouped = by_preference(
        (group for group in groups_of(chosen) if not _read_here(group, contract, compared, bound)),
        bound.keys() | started,
    )
    built = _settled(inputs, grouped, remote_by_key, waiting, roles)
    objects, conflicts, blocked = built.objects, built.conflicts, built.blocked
    ordered = tuple(sorted(objects, key=_object_order))
    held = tuple(sorted(conflicts, key=_conflict_order))
    ended = {
        place: fields
        for place, fields in ended_fields(chosen, bound.values(), last_writes, owners).items()
        if place[1] not in waiting
    }
    left = outdated(ended, bound, remote_by_key, last_writes, compared.bound, contract)
    stopped = tuple(sorted((*blocked, *left), key=_blocked_order))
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
        excluded + withheld,
        estimate_for(
            ordered,
            held,
            metadata,
            checked_companies(adapter, ordered),
            checks(ordered) + place_checks(ordered),
        ),
        left_out,
        claims=_claims(chosen, named, (*ordered, *held)),
    )


@dataclass(frozen=True, slots=True)
class _Inputs:
    """What every build of one plan reads and does not change."""

    export_profile: ExportProfile
    adapter: InventreeProfile
    compared: Compared
    contract: InterchangeContract
    named: Named
    readable: set[str]
    identities: Identities
    bound: Bound
    held: Held


@dataclass(frozen=True, slots=True)
class _Built:
    """The objects of a plan, and the roles that its parts asked for."""

    roles: Roles
    ready: Ready
    places: Places
    objects: list[ObjectChange] = field(default_factory=list)
    conflicts: list[PlanConflict] = field(default_factory=list)
    blocked: list[Blocked] = field(default_factory=list)


def _settled(
    inputs: _Inputs,
    grouped: tuple[Group, ...],
    remotes: dict[tuple[str, str], Remote],
    waiting: frozenset[str],
    first: Roles,
) -> _Built:
    """Build until no flag and no template changes what another object may do.

    A part gives its company a flag, and a refused flag blocks parts that ask for others. Each flag is
    decided on its own, so the needed flags settle after the makers and the sellers. A template is known
    only after its parameters. When InvenTree would refuse it, its parameters are blocked, and so is no
    parent created for them. Each round refuses one template more, so this ends.
    """
    refused: dict[str, str] = {}
    while True:
        roles = replace(first, held=dict(first.held), asked={})
        built = _built(inputs, grouped, remotes, waiting, roles, refused)
        while built.roles.asked != (built.roles.needed or {}):
            again = replace(roles, held=dict(roles.held), needed=built.roles.asked, asked={})
            built = _built(inputs, grouped, remotes, waiting, again, refused)
        if not built.places.found:
            return built
        refused = {**refused, **built.places.found}


def _built(
    inputs: _Inputs,
    grouped: tuple[Group, ...],
    remotes: dict[tuple[str, str], Remote],
    waiting: frozenset[str],
    roles: Roles,
    refused: Mapping[str, str],
) -> _Built:
    """Place every object once, with the flags that the companies need as far as they are known."""
    bound = inputs.bound
    # Nothing is written to an object of an unsettled identity change or to one that InvenTree no
    # longer has, and nothing refers to it.
    ready = {
        key for key, item in bound.items() if key[1] not in waiting and not _gone(item, remotes)
    }
    owners = {key[:2]: item.counterpart_key for key, item in bound.items() if not key[2]}
    built = _Built(roles, ready, Places(inputs.held, owners, refused))
    groups = check_units(
        (*_flagged(inputs, grouped, ready, roles), *grouped), bound, remotes, built.blocked
    )
    # Plan templates after their owners are known. Apply still creates them first.
    for group in chain(groups, _templates(groups, built)):
        key = (group.resource, group.kn_id, group.series)
        if group.kn_id in waiting:
            built.blocked.append(Blocked(*key, WAITING))
        elif not _is_named(group, inputs.contract, inputs.named, inputs.readable):
            ready.discard(key)
            built.blocked.append(Blocked(*key, NO_KEY))
        else:
            _place(group, inputs, remotes, built)
    return built


def _templates(groups: tuple[Group, ...], built: _Built) -> Iterator[Group]:
    """The templates of the new parameters. Of names that differ only in case, the one goes first that
    an apply has begun to create."""
    resumed = built.places.held.resumed
    found = templates(groups, built.objects)
    yield from sorted(
        found, key=lambda item: ((TEMPLATE, "", item.series) not in resumed, item.series)
    )


def _read_here(
    group: Group, contract: InterchangeContract, compared: Compared, bound: Bound
) -> bool:
    """An observation that KN only knows from this InvenTree. It is there already, or its owner
    removed it, and an import binds none, so nothing else tells it from a new one."""
    return (
        contract.classes_by_id[group.class_id].kind == "observation"
        and (group.resource, group.kn_id, group.series) not in bound
        and _stated_here(group, compared)
    )


def _stated_here(group: Group, compared: Compared) -> bool:
    """Whether KN has every value of the object from this InvenTree."""
    sources = {item.source_id for item in (*group.fields, *group.template_fields)}
    return compared.source is not None and sources == {compared.source}


def _gone(binding: Binding, remotes: dict[tuple[str, str], Remote]) -> bool:
    """InvenTree no longer has the object."""
    return (binding.resource, binding.counterpart_key) not in remotes


def _lost(group: Group, compared: Compared) -> str | None:
    """Why an object that InvenTree no longer has is not created again, or none when it is."""
    if group.resource not in REPLACED:
        return GONE
    # Its owner entered the values and removed them.
    return KNOWN_HERE if group.kn_id and _stated_here(group, compared) else None


def _flagged(
    inputs: _Inputs, grouped: tuple[Group, ...], ready: Ready, roles: Roles
) -> tuple[Group, ...]:
    """The bound companies that need a flag and have no other field to compare."""
    mapping = inputs.adapter.resource(COMPANY)
    class_id = "" if mapping is None else mapping.class_id or ""
    present = {item.kn_id for item in grouped if item.resource == COMPANY}
    return tuple(
        Group(COMPANY, class_id, kn_id, "", (), "")
        for kn_id in sorted(roles.missing())
        if kn_id not in present
        and (COMPANY, kn_id, "") in ready
        and (class_id, kn_id) in inputs.named
    )


def _held_roles(bound: Bound, remotes: dict[tuple[str, str], Remote]) -> dict[str, set[object]]:
    """The flags of each bound company, by its KN ID."""
    return {
        kn_id: set(members(remotes[COMPANY, item.counterpart_key].values.get(ROLE)))
        for (resource, kn_id, _series), item in bound.items()
        if resource == COMPANY and (COMPANY, item.counterpart_key) in remotes
    }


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


def _place(
    group: Group, inputs: _Inputs, remotes: dict[tuple[str, str], Remote], built: _Built
) -> None:
    adapter, compared, identities = inputs.adapter, inputs.compared, inputs.identities
    mapping = adapter.resource(group.resource)
    if mapping is None:
        return
    key = (group.resource, group.kn_id, group.series)
    binding = inputs.bound.get(key)
    gone = binding is not None and _gone(binding, remotes)
    if gone and (lost := _lost(group, compared)) is not None:
        built.blocked.append(Blocked(*key, lost))
        return
    remote = _remote(group, mapping, binding, remotes, identities)
    if (
        binding is not None
        and remote is not None
        and is_moved(binding, remote.subject, remote.links, compared.bound.get)
    ):
        built.blocked.append(Blocked(*key, MOVED))
        return
    if remote is not None and binding is None:
        compared.matched[Link(remote.resource, remote.key)] = group.kn_id
        built.places.owners[group.resource, group.kn_id] = remote.key
    # Checked before the parents, so that no supplier part is created only for this object.
    reason = _lacking(group, identities, remote, built) or _held_back(
        group, inputs, mapping, remote, built
    )
    if reason is not None:
        built.blocked.append(Blocked(*key, reason))
        return
    if group.resource == PARAMETER:
        built.places.take(group, remote)
    if remote is None:
        _create(group, mapping, identities, built, adapter, binding)
        return
    _compare(group, mapping, remote, binding, compared, built)


def _lacking(
    group: Group, identities: Identities, remote: Remote | None, built: _Built
) -> str | None:
    """Why the object itself cannot be there: a create lacks a field, or a parameter has no place."""
    reason = incomplete(group, identities, built.ready) if remote is None else None
    if reason is not None:
        built.ready.discard((group.resource, group.kn_id, group.series))
    elif group.resource == PARAMETER:
        reason = built.places.parameter(group, remote)
    return reason


def _held_back(
    group: Group, inputs: _Inputs, mapping: ResourceMapping, remote: Remote | None, built: _Built
) -> str | None:
    """Why the object cannot be placed yet, or none. It creates the parents that it may."""
    reason = unavailable(group, inputs.export_profile, mapping, inputs.bound)
    if reason is not None or (remote is not None and group.resource == "parameter"):
        return reason
    return parents(
        group,
        inputs.export_profile,
        inputs.adapter,
        inputs.identities,
        built.ready,
        built.objects,
        built.roles if remote is None else None,
        inputs.bound,
    )


def _compare(
    group: Group,
    mapping: ResourceMapping,
    remote: Remote,
    binding: Binding | None,
    compared: Compared,
    built: _Built,
) -> None:
    """Plan the changes and the conflicts of an object that InvenTree already has."""
    group, stated = _without_roles(group)
    changes, found = differences(group, remote, binding, compared)
    if group.resource == COMPANY:
        key = "" if binding is None else binding.counterpart_key
        flags, refused = built.roles.compared(group, remote, key, stated, compared)
        changes, found = (*changes, *flags), (*found, *refused)
    built.conflicts.extend(found)
    absent = _unbound(mapping, changes, built.ready)
    if absent:
        reason = NO_OBJECT + ", ".join(sorted(absent))
        built.blocked.append(Blocked(group.resource, group.kn_id, group.series, reason))
    fields = []
    for item in changes:
        if item.field_id in absent:
            continue
        unflagged = built.roles.refused(item.field_id, str(item.after))
        if unflagged is None:
            fields.append(item)
        else:
            built.blocked.append(Blocked(group.resource, group.kn_id, group.series, unflagged))
    if fields:
        built.objects.append(_update(group, remote.key, tuple(sorted(fields, key=_field_order))))
        built.ready.add((group.resource, group.kn_id, group.series))


def _without_roles(group: Group) -> tuple[Group, tuple[Candidate, ...]]:
    """The roles of a company are compared flag by flag, and written as one field."""
    if group.resource != COMPANY:
        return group, ()
    stated = tuple(item for item in group.fields if item.field_id == ROLE)
    others = tuple(item for item in group.fields if item.field_id != ROLE)
    return replace(group, fields=others), stated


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
    identities: Identities,
    built: _Built,
    adapter: InventreeProfile,
    gone: Binding | None,
) -> None:
    """Plan a new object, also in place of a bound one that InvenTree no longer has."""
    if not mapping.capabilities.create and group.resource not in {"part", "part_category"}:
        return
    body = wire(group, identities, adapter)
    if group.resource == TEMPLATE and not built.places.template(group, body["model_type"]):
        return
    group, stated = _without_roles(group)
    fields = tuple(change(item, None) for item in group.fields)
    if group.resource == COMPANY:
        fields = tuple(
            sorted((*fields, *built.roles.created(group.kn_id, stated)), key=_field_order)
        )
    built.objects.append(
        ObjectChange(
            group.resource,
            group.class_id,
            group.kn_id,
            group.series,
            "create",
            None if gone is None else gone.counterpart_key,
            fields,
            body,
            rights(group),
        )
    )
    built.ready.add((group.resource, group.kn_id, group.series))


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
    return None


def _natural_remote(resource: str, remote: Remote) -> tuple[object, ...] | None:
    if resource == "company":
        return _one(remote.values.get("organization.name"))
    if resource == "manufacturer_part":
        return _one(remote.values.get("part.mpn"))
    if resource == "supplier_part":
        return _one(remote.values.get("offer.sku"))
    return None


def _one(value: object) -> tuple[object, ...] | None:
    if value is None or value == "":
        return None
    return (value,)


def _losses(adapter: InventreeProfile, contract: InterchangeContract) -> tuple[dict[str, str], ...]:
    rows = [
        {"field_id": item.field_id, "reason": item.reason}
        for item in loss_report(adapter, contract)
        if item.reason is not None
    ]
    return tuple(sorted(rows, key=lambda item: item["field_id"]))


def _metadata(adapter: InventreeProfile, resource: str) -> bool:
    mapping = adapter.resource(resource)
    return mapping is not None and mapping.binding == "metadata"


def _field_order(item: FieldChange) -> tuple[str, str]:
    return (item.field_id, item.native)


def _object_order(item: ObjectChange) -> tuple[int, str, str, str]:
    return order_key(item.resource, item.kn_id, item.series)


def _conflict_order(item: PlanConflict) -> tuple[str, str, str, str]:
    return (item.resource, item.kn_id, item.series, item.field_id)


def _blocked_order(item: Blocked) -> tuple[str, str, str]:
    return (item.resource, item.kn_id, item.series)
