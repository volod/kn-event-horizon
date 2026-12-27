"""Turn upgraded records into engine deliveries. Omitted fields are not deliveries."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from kn.engine.mapping.model import MappedRecord
from kn.identity.matching.observe import Observation
from kn.identity.model import SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import State
from kn.identity.tracking.changes import delivery_position
from kn.identity.tracking.delivery import Delivery
from kn.interchange.import_identity import (
    field_record,
    identity_observation,
    owner_id,
    record_source,
    require_profile,
    waiting_record,
)
from kn.interchange.import_known import Known
from kn.interchange.import_model import PACKAGE_CODE, OpenedPackage
from kn.interchange.import_order import load_order
from kn.interchange.import_values import applied_rights, fetched_at, field_statement, field_version
from kn.interchange.model import ClassSpec, FieldSpec, InterchangeContract

type Groups = tuple[tuple[Profile, tuple[MappedRecord, ...]], ...]


@dataclass(frozen=True)
class Planned:
    """Object deliveries first, then observations and relations linked to those objects."""

    objects: Groups
    others: Groups
    links: tuple[tuple[SourceKey, str], ...]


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
    replay_state: State | None = None,
) -> Planned:
    """Map stated fields. An inactive object is skipped so a second import does not relink it.

    `known` tells whether a field's record already has a version. A field emptied on first sight
    is not delivered: its version would make an earlier package's value of that field history when
    the packages arrive out of order. On an object that is an omission. On an observation or
    relation, whose current claims are its readings, `waits` tells whether the statement is
    journaled as waiting, so that an earlier value that arrives later is emptied (`import_waiting`).
    """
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
    return Planned(_groups(objects), _groups(others), links)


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
    replay_state: State | None,
) -> _Built | None:
    spec = contract.classes_by_id[str(record["class"])]
    owner = owner_id(record)
    if owner in inactive and replay_state is None:
        return None
    source = record_source(package_producer, record)
    profile = require_profile(profiles, _profile_class(spec, record))
    observation = identity_observation(record, source, package_producer)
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
    links = () if spec.kind == "object" or owner in inactive else ((source, owner),)
    return _Built(spec.kind, profile, rows, links)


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
