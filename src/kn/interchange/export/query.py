"""Build a snapshot from identity events and the current canonical facts."""

import json
import logging
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.sqlalchemy import metadata
from kn.evidence.asof import facts_as_of
from kn.evidence.lineage import instant
from kn.evidence.store import evidence_tables
from kn.identity.events import Event
from kn.identity.store import contract as identity_contract
from kn.interchange.claim_reference import cited
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.import_issuers import shared_private_values

_LOG = logging.getLogger(__name__)
_CHANGES = {
    "added": "added",
    "changed": "changed",
    "decided": "changed",
    "emptied": "emptied",
    "not_stated": "not_stated",
    "unchanged": "unchanged",
}
_VALUE_COLUMNS = (
    "value_boolean",
    "value_text",
    "value_number",
    "value_date",
    "value_kn_id",
    "value_concept",
)


def assemble(
    objects: Sequence[Mapping[str, Any]],
    redirects: Sequence[Mapping[str, Any]],
    identifiers: Sequence[Mapping[str, Any]],
    attributes: Sequence[Mapping[str, Any]],
    events: Sequence[Mapping[str, Any] | Event],
    readings: Sequence[tuple[str, Reading]],
    *,
    as_of: str,
) -> Snapshot:
    """Objects keep the attributes recorded for that KN ID, including after a merge."""
    parsed = [_event(item) for item in events]
    times = {event_id: occurred for event_id, occurred, _payload in parsed}
    places = {event_id: place for place, event_id in enumerate(times)}
    recorded_attributes = _recorded(parsed, "attribute_recorded", _attribute)
    recorded_identifiers = _recorded(parsed, "identifier_recorded", _identifier)
    table_attributes = _table_attributes(_journaled(attributes, "attribute_id", places))
    table_identifiers = _table_identifiers(_journaled(identifiers, "identifier_id", places))
    _qualify_shared(recorded_identifiers, table_identifiers, shared_private_values(identifiers))
    by_object: dict[str, list[Reading]] = defaultdict(list)
    for kn_id, reading in readings:
        by_object[kn_id].append(reading)
    successors: dict[str, list[str]] = defaultdict(list)
    for row in redirects:
        successors[str(row["kn_id"])].append(str(row["successor"]))
    items = [
        _object(
            row,
            successors,
            recorded_attributes,
            recorded_identifiers,
            table_attributes,
            table_identifiers,
            times,
            by_object,
        )
        for row in objects
    ]
    return Snapshot(as_of, tuple(sorted(items, key=lambda item: (item.class_id, item.kn_id))))


def read_snapshot(connection: Connection, audience: str) -> Snapshot:
    """Read identity, current facts, and observation claims inside the caller's transaction."""
    from kn.interchange.export.claim_read import read_linked
    from kn.interchange.export.observations import linked_fields
    from kn.interchange.load import load
    from kn.quality.project_root import discover_project_root

    tables = metadata(identity_contract()).tables
    as_of = instant(connection.execute(sa.select(sa.func.transaction_timestamp())).scalar_one())
    objects = _rows(connection, tables["identity.objects"])
    known = {str(row["kn_id"]) for row in objects}
    contract = load(discover_project_root())
    owned = frozenset(linked_fields(contract))
    readings = _fact_readings(connection, audience, known, owned)
    events = tables["identity.lifecycle_events"]
    history = sa.select(events).order_by(events.c.sequence)
    built = assemble(
        objects,
        _rows(connection, tables["identity.redirects"]),
        _rows(connection, tables["identity.identifiers"]),
        _rows(connection, tables["identity.attributes"]),
        [dict(row) for row in connection.execute(history).mappings()],
        readings,
        as_of=as_of,
    )
    class_of = {str(row["kn_id"]): str(row["entity_class"]) for row in objects}
    observations, relations, omissions = read_linked(connection, contract, class_of)
    return Snapshot(built.as_of, built.objects, observations, relations, omissions)


def _object(
    row: Mapping[str, Any],
    successors: Mapping[str, list[str]],
    recorded_attributes: Mapping[str, dict[str, dict[str, str]]],
    recorded_identifiers: Mapping[str, dict[tuple[str, str], dict[str, Any]]],
    table_attributes: Mapping[str, dict[str, dict[str, str]]],
    table_identifiers: Mapping[str, dict[tuple[str, str], dict[str, Any]]],
    times: Mapping[str, str],
    readings: Mapping[str, list[Reading]],
) -> ObjectSnapshot:
    kn_id = str(row["kn_id"])
    attributes = recorded_attributes.get(kn_id) or table_attributes.get(kn_id) or {}
    identifiers = recorded_identifiers.get(kn_id) or table_identifiers.get(kn_id) or {}
    return ObjectSnapshot(
        kn_id=kn_id,
        class_id=str(row["entity_class"]),
        state=str(row["state"]),
        redirects=tuple(sorted(successors.get(kn_id, ()))),
        identifiers=tuple(identifiers[key] for key in sorted(identifiers)),
        attributes=tuple(attributes[key] for key in sorted(attributes)),
        readings=tuple(sorted(readings.get(kn_id, ()), key=lambda item: item.field_id)),
        revised_at=times.get(str(row["revision_event"])),
    )


def _fact_readings(
    connection: Connection, audience: str, known: set[str], skip: frozenset[str] = frozenset()
) -> list[tuple[str, Reading]]:
    tables = evidence_tables()
    facts = tables["canonical_facts"]
    fact_rows = [
        dict(row)
        for row in connection.execute(
            facts_as_of(facts).where(facts.c.audience == audience)
        ).mappings()
    ]
    claim_ids = {str(row["claim_key"]) for row in fact_rows if row["claim_key"] is not None}
    claims = _keyed(connection, tables["claims"], "claim_key", claim_ids)
    evidence_ids = {str(row["evidence_id"]) for row in claims.values()}
    evidence = _keyed(connection, tables["evidence_records"], "evidence_id", evidence_ids)
    readings: list[tuple[str, Reading]] = []
    skipped = 0
    for fact in fact_rows:
        if str(fact["field_id"]) in skip:
            continue
        kn_id = str(fact["kn_id"])
        if kn_id not in known:
            skipped += 1
            continue
        reading = _fact(fact, claims, evidence)
        if reading is None:
            skipped += 1
            continue
        readings.append((kn_id, reading))
    if skipped:
        _LOG.info("skipped %d interchange facts", skipped)
    return readings


def _fact(
    fact: Mapping[str, Any],
    claims: Mapping[str, Mapping[str, Any]],
    evidence: Mapping[str, Mapping[str, Any]],
) -> Reading | None:
    changed_at = _text_time(fact["knowledge_from"])
    field_id = str(fact["field_id"])
    validity = _validity(fact)
    conditions = _conditions(fact.get("conditions_json"))
    unstated = Reading(
        field_id=field_id,
        change="not_stated",
        conditions=conditions,
        changed_at=changed_at,
        **validity,
    )
    if fact["claim_key"] is None:
        return unstated
    claim = claims.get(str(fact["claim_key"]))
    if claim is None:
        return None
    change = _CHANGES.get(str(claim["change_kind"]))
    if change is None:
        return None
    if change == "not_stated":
        return unstated
    row = evidence.get(str(claim["evidence_id"]))
    if row is None:
        return None
    has_value, value, missing = _claim_value(claim)
    return Reading(
        field_id=field_id,
        change=change,
        value=value,
        has_value=has_value,
        missing_reason=missing,
        unit=_text(claim.get("normalized_unit")),
        conditions=conditions,
        provenance=_provenance(claim, row),
        rights=str(row["rights"]),
        source_id=str(row["source_id"]),
        changed_at=changed_at,
        **validity,
    )


def _claim_value(row: Mapping[str, Any]) -> tuple[bool, Any, str | None]:
    if row.get("missing_reason") is not None:
        return False, None, str(row["missing_reason"])
    for name in _VALUE_COLUMNS:
        value = row.get(name)
        if value is not None:
            return True, _plain(value), None
    return False, None, None


def _provenance(claim: Mapping[str, Any], evidence: Mapping[str, Any]) -> dict[str, str]:
    """The claim's own reference, or the one that its package stated.

    A claim of this instance names no producer here; the package that carries it adds its own.
    """
    own = {
        "claim_key": str(claim["claim_key"]),
        "record_version": str(claim["source_version_id"]),
    }
    return {
        **(cited(str(evidence.get("locator", ""))) or own),
        "fetched_at": _text_time(evidence["fetched_at"]),
        "licence": str(evidence["rights"]),
        "origin_uri": str(evidence["origin_uri"]),
    }


def _validity(fact: Mapping[str, Any]) -> dict[str, Any]:
    start = fact.get("valid_from")
    end = fact.get("valid_to")
    if start is None and end is None:
        return {}
    return {
        "has_validity": True,
        "valid_from": _optional_time(start),
        "valid_to": _optional_time(end),
    }


def _recorded(
    events: Sequence[tuple[str, str, dict[str, Any]]],
    kind: str,
    convert: Any,
) -> dict[str, dict[Any, dict[str, Any]]]:
    found: dict[str, dict[Any, dict[str, Any]]] = defaultdict(dict)
    for _event_id, _occurred, payload in events:
        if payload.get("kind") != kind:
            continue
        kn_id = str(payload["kn_id"])
        value = convert(payload)
        found[kn_id][value[0]] = value[1]
    return found


def _attribute(payload: Mapping[str, Any]) -> tuple[str, dict[str, str]]:
    field_id = str(payload["field_id"])
    return field_id, {
        "field_id": field_id,
        "normalizer": str(payload["normalizer"]),
        "normalized": str(payload["normalized"]),
        "original": str(payload["original"]),
    }


def _identifier(payload: Mapping[str, Any]) -> tuple[tuple[str, str], dict[str, Any]]:
    namespace = str(payload["namespace"])
    native_id = str(payload["value"])
    item: dict[str, Any] = {
        "authority": str(payload["authority"]),
        "namespace": namespace,
        "native_id": native_id,
    }
    start = _optional_time(payload.get("valid_from"))
    end = _optional_time(payload.get("valid_to"))
    if start is not None:
        item["valid_from"] = start
    if end is not None:
        item["valid_to"] = end
    return (namespace, native_id), item


def _qualify_shared(
    recorded: Mapping[str, dict[tuple[str, str], dict[str, Any]]],
    stored: Mapping[str, dict[tuple[str, str], dict[str, Any]]],
    shared: frozenset[tuple[str, str]],
) -> None:
    """State a private value that two issuers gave to two objects as no proof of identity."""
    for found in (*recorded.values(), *stored.values()):
        for key in found.keys() & shared:
            found[key]["authority"] = "source_qualified"


def _journaled(
    rows: Sequence[Mapping[str, Any]], key: str, places: Mapping[str, int]
) -> list[Mapping[str, Any]]:
    """Rows in the journal order of the events that name them; the last one is current."""
    return sorted(rows, key=lambda row: places[str(row[key])])


def _table_attributes(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, dict[str, str]]]:
    return _recorded(
        [("", "", {**dict(row), "kind": "attribute_recorded"}) for row in rows],
        "attribute_recorded",
        _attribute,
    )


def _table_identifiers(
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, dict[tuple[str, str], dict[str, Any]]]:
    return _recorded(
        [("", "", {**dict(row), "kind": "identifier_recorded"}) for row in rows],
        "identifier_recorded",
        _identifier,
    )


def _event(item: Mapping[str, Any] | Event) -> tuple[str, str, dict[str, Any]]:
    if isinstance(item, Event):
        occurred = item.occurred_at
        return item.event_id, _text_time(occurred), item.payload.model_dump(mode="json")
    document = json.loads(str(item["event_json"]))
    payload = document["payload"]
    if not isinstance(payload, dict):
        raise ValueError("identity event payload must be an object")
    return str(item["event_id"]), _text_time(item["occurred_at"]), payload


def _rows(connection: Connection, table: sa.Table) -> list[dict[str, Any]]:
    query = sa.select(table).order_by(*table.primary_key.columns)
    return [dict(row) for row in connection.execute(query).mappings()]


def _keyed(
    connection: Connection, table: sa.Table, column: str, values: set[str]
) -> dict[str, dict[str, Any]]:
    if not values:
        return {}
    query = sa.select(table).where(table.c[column].in_(sorted(values)))
    return {str(row[column]): dict(row) for row in connection.execute(query).mappings()}


def _conditions(value: object) -> dict[str, Any] | None:
    if value in (None, "", "{}"):
        return None
    if isinstance(value, str):
        parsed = json.loads(value)
        return parsed or None
    if isinstance(value, dict):
        return value or None
    return None


def _plain(value: object) -> object:
    if isinstance(value, datetime):
        return instant(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _text_time(value: object) -> str:
    if isinstance(value, datetime):
        return instant(value)
    if isinstance(value, str):
        return value
    raise ValueError("expected a timestamp")


def _optional_time(value: object) -> str | None:
    if value is None:
        return None
    return _text_time(value)


def _text(value: object) -> str | None:
    if value is None:
        return None
    return str(value)
