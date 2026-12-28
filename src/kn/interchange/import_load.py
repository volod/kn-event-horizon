"""Turn upgraded records into engine deliveries. Omitted fields are not deliveries."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any

from kn.engine.mapping.model import MappedRecord, ObjectRef
from kn.evidence.values import ObjectValue
from kn.identity.issuers import IdentifierKey
from kn.identity.matching.observe import Observation
from kn.identity.model import SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import State
from kn.identity.tracking.changes import delivery_position
from kn.identity.tracking.delivery import Delivery
from kn.interchange.field_values import fetched_at, field_statement
from kn.interchange.import_identity import (
    identity_observation,
    object_fields,
    require_profile,
    waiting_record,
)
from kn.interchange.import_known import Known
from kn.interchange.import_model import NO_ISSUERS, PACKAGE_CODE, OpenedPackage
from kn.interchange.import_order import load_order
from kn.interchange.import_values import applied_rights, field_version
from kn.interchange.model import ClassSpec, FieldSpec, InterchangeContract
from kn.interchange.package_records import field_record, object_source, owner_id, record_source

type Groups = tuple[tuple[Profile, tuple[MappedRecord, ...]], ...]


@dataclass(frozen=True)
class Planned:
    """Object deliveries first, then observations and relations linked to those objects."""

    objects: Groups
    others: Groups
    links: tuple[tuple[SourceKey, str], ...]
    # Package objects that a value, an identity or a link names, without a delivery of their own.
    identities: tuple[tuple[Profile, Observation], ...] = ()


@dataclass(frozen=True)
class _Built:
    kind: str
    profile: Profile
    rows: tuple[MappedRecord, ...]
    links: tuple[tuple[SourceKey, str], ...]


def plan_import(
    opened: OpenedPackage,
    contract: InterchangeContract,
    profiles: dict[str, Profile],
    *,
    package_producer: str,
    same_producer: bool,
    record_id: str,
    fetch_id: str,
    inactive: frozenset[str],
    known: Known,
    waits: Known,
    issuers: Mapping[IdentifierKey, str] = NO_ISSUERS,
    replay_state: State | None = None,
) -> Planned:
    """Map stated fields. An inactive object is skipped so a second import does not relink it.

    `known` tells whether a field's record already has a version. A field emptied on first sight
    is not delivered: its version would make an earlier package's value of that field history when
    the packages arrive out of order. On an object that is an omission. On an observation or
    relation, whose current claims are its readings, `waits` tells whether the statement is
    journaled as waiting, so that an earlier value that arrives later is emptied (`import_waiting`).
    """
    # The IDs of this instance's own package are local already.
    names = frozenset() if same_producer else object_fields(contract)
    built = [
        item
        for record in opened.records
        if (
            item := _record(
                record,
                contract,
                profiles,
                package_producer=package_producer,
                same_producer=same_producer,
                record_id=record_id,
                fetch_id=fetch_id,
                inactive=inactive,
                names=names,
                issuers=issuers,
                replay_state=replay_state,
            )
        )
        is not None
    ]
    valued = any(_states_value(row) for item in built for row in item.rows)
    built = [item for item in (_deliverable(each, known, waits, valued) for each in built) if item]
    objects = [item for item in built if item.kind == "object"]
    others = [item for item in built if item.kind != "object"]
    links = tuple(link for item in others for link in item.links)
    # The objects of this instance's own package are minted with their KN IDs.
    subjects = () if same_producer else links
    listed = _listed(opened, profiles, package_producer, inactive, names, issuers)
    identities = tuple(_identities(built, subjects, listed, package_producer, opened))
    return Planned(_groups(objects), _groups(others), links, identities)


def _listed(
    opened: OpenedPackage,
    profiles: dict[str, Profile],
    producer: str,
    inactive: frozenset[str],
    names: frozenset[str],
    issuers: Mapping[IdentifierKey, str],
) -> dict[SourceKey, tuple[Profile, Observation]]:
    """The identity of each active object that the package lists, in the order of its records."""
    found: dict[SourceKey, tuple[Profile, Observation]] = {}
    for record in opened.records:
        if "lifecycle" in record and owner_id(record) not in inactive:
            source = record_source(producer, record)
            observation = identity_observation(record, source, producer, names, issuers)
            found[source] = require_profile(profiles, str(record["class"])), observation
    return found


def _identities(
    built: list[_Built],
    links: tuple[tuple[SourceKey, str], ...],
    listed: dict[SourceKey, tuple[Profile, Observation]],
    producer: str,
    opened: OpenedPackage,
) -> Iterator[tuple[Profile, Observation]]:
    """The listed objects that something names and that no delivery gives an identity.

    One of these can name the next: an offer its variant, that its part, and that its manufacturer.
    """
    rows = [row for item in built for row in item.rows]
    pending = [reference.record for row in rows for reference in row.objects]
    pending += [object_source(producer, owner) for _, owner in links]
    for key, merge in opened.merges.items():
        pending.extend((object_source(producer, key), object_source(producer, merge.survivor)))
    pending += [name for row in rows for name in _names(row.observation)]
    delivered = {row.observation.record for row in rows}
    named: set[SourceKey] = set()
    while pending:
        source = pending.pop()
        if source in listed and source not in named and source not in delivered:
            named.add(source)
            pending.extend(_names(listed[source][1]))
    yield from (item for source, item in listed.items() if source in named)


def _names(observation: Observation) -> list[SourceKey]:
    return [item.named for item in observation.attributes if item.named is not None]


def _deliverable(item: _Built, known: Known, waits: Known, valued: bool) -> _Built | None:
    rows: list[MappedRecord] = []
    for row in item.rows:
        if _states_value(row) or known(row.delivery, valued):
            rows.append(row)
        elif item.kind != "object":
            record = waiting_record(row.delivery.record)
            delivery = row.delivery.model_copy(update={"record": record})
            if waits(delivery, valued):
                rows.append(replace(row, delivery=delivery))
    if not rows:
        return None
    return replace(item, rows=tuple(rows))


def _states_value(row: MappedRecord) -> bool:
    return any(statement.value is not None for statement in row.delivery.statements)


def _record(
    record: dict[str, Any],
    contract: InterchangeContract,
    profiles: dict[str, Profile],
    *,
    package_producer: str,
    same_producer: bool,
    record_id: str,
    fetch_id: str,
    inactive: frozenset[str],
    names: frozenset[str],
    issuers: Mapping[IdentifierKey, str],
    replay_state: State | None,
) -> _Built | None:
    spec = contract.classes_by_id[str(record["class"])]
    owner = owner_id(record)
    if owner in inactive and replay_state is None:
        return None
    source = record_source(package_producer, record)
    profile = require_profile(profiles, _profile_class(spec, record))
    observation = identity_observation(record, source, package_producer, names, issuers)
    rows = _rows(
        record,
        contract,
        source,
        observation,
        profile,
        same_producer=same_producer,
        record_id=record_id,
        fetch_id=fetch_id,
        contract_digest=contract.digest,
    )
    # A later merge or retirement cannot erase a delivery. Restore only the
    # journaled fields at their original positions, never a new link to this owner.
    if owner in inactive and replay_state is not None:
        rows = tuple(
            row for row in rows if delivery_position(replay_state, row.delivery) is not None
        )
    if not rows:
        return None
    if not same_producer:
        rows = tuple(_naming(row, package_producer) for row in rows)
    links = () if spec.kind == "object" or owner in inactive else ((source, owner),)
    return _Built(spec.kind, profile, rows, links)


def _naming(row: MappedRecord, producer: str) -> MappedRecord:
    """The row with the source record of each object that its values name by the producer's ID."""
    objects = tuple(
        ObjectRef(item.field_id, object_source(producer, item.value.kn_id))
        for item in row.delivery.statements
        if isinstance(item.value, ObjectValue)
    )
    return replace(row, objects=objects)


def _rows(
    record: dict[str, Any],
    contract: InterchangeContract,
    source: SourceKey,
    observation: Observation,
    profile: Profile,
    *,
    same_producer: bool,
    record_id: str,
    fetch_id: str,
    contract_digest: str,
) -> tuple[MappedRecord, ...]:
    rows: list[MappedRecord] = []
    for field in record.get("fields", []):
        if not isinstance(field, dict):
            continue
        spec = contract.fields_by_id.get(str(field.get("field_id")))
        if spec is None:
            continue
        mapped = _mapped(
            field,
            spec,
            source,
            observation,
            profile,
            same_producer=same_producer,
            record_id=record_id,
            fetch_id=fetch_id,
            contract_digest=contract_digest,
        )
        if mapped is not None:
            rows.append(mapped)
    return tuple(rows)


def _mapped(
    field: dict[str, Any],
    spec: FieldSpec,
    source: SourceKey,
    observation: Observation,
    profile: Profile,
    *,
    same_producer: bool,
    record_id: str,
    fetch_id: str,
    contract_digest: str,
) -> MappedRecord | None:
    statement = field_statement(field, spec)
    if statement is None:
        return None
    provenance = field["provenance"]
    version = field_version(statement, provenance)
    delivery = Delivery(
        record=field_record(source, spec.field_id),
        parent=source,
        version=version,
        ordering="fetch",
        fetch_id=fetch_id,
        archive_record_id=record_id,
        fetched_at=fetched_at(str(provenance["fetched_at"])),
        origin_uri=str(provenance["origin_uri"]),
        locator_kind="json_pointer",
        rights=applied_rights(same_producer, str(provenance["licence"])),
        code_digest=PACKAGE_CODE,
        contract_digest=contract_digest,
        assertion_type="declared",
        evidence_class="secondary",
        statements=(statement,),
    )
    return MappedRecord(
        locator=statement.locator,
        entity_class=profile.entity_class,
        observation=observation,
        delivery=delivery,
    )


def _groups(items: list[_Built]) -> Groups:
    return in_load_order((item.profile, row) for item in items for row in item.rows)


def in_load_order(items: Iterable[tuple[Profile, MappedRecord]]) -> Groups:
    """Rows by the class that they resolve under, each class in the order of its statements."""
    rows = sorted(items, key=lambda pair: load_order(pair[1].delivery))
    ordered: dict[str, tuple[Profile, list[MappedRecord]]] = {}
    for profile, row in rows:
        slot = ordered.get(profile.entity_class)
        if slot is None:
            ordered[profile.entity_class] = (profile, [row])
        else:
            slot[1].append(row)
    return tuple((profile, tuple(found)) for profile, found in ordered.values())


def _profile_class(spec: ClassSpec, record: dict[str, Any]) -> str:
    if spec.kind == "observation":
        return str(record["subject_class"])
    if spec.kind == "relation":
        return str(record["source_class"])
    return spec.id
