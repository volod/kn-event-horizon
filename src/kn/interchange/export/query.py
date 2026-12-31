"""Build a snapshot from identity events and the current canonical facts."""

import json
import logging
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from functools import partial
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
from kn.interchange.export.classes import (
    ObjectClasses,
    class_attributes,
    class_readings,
    object_classes,
)
from kn.interchange.export.evidenced import Stated
from kn.interchange.export.identity_evidence import find_evidence
from kn.interchange.export.identity_origins import Entry, FindEvidence, identities
from kn.interchange.export.model import ClaimOwner, ObjectSnapshot, Reading, Snapshot
from kn.interchange.field_values import wire_form
from kn.interchange.model import InterchangeContract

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
    contract: InterchangeContract,
    objects: Sequence[Mapping[str, Any]],
    classes: Mapping[str, ObjectClasses],
    redirects: Sequence[Mapping[str, Any]],
    identifiers: Sequence[Mapping[str, Any]],
    attributes: Sequence[Mapping[str, Any]],
    events: Sequence[Mapping[str, Any] | Event],
    readings: Sequence[tuple[str, Reading]],
    *,
    as_of: str,
    evidence: FindEvidence,
) -> Snapshot:
    """One entry for each class of an object, which keeps what was recorded for its KN ID.

    An attribute or an identifier without evidence is not in the snapshot.
    """
    named = identities([Entry.of(item) for item in events], attributes, identifiers, evidence)
    by_object: dict[str, list[Reading]] = defaultdict(list)
    for kn_id, reading in readings:
        by_object[kn_id].append(reading)
    successors: dict[str, list[str]] = defaultdict(list)
    for row in redirects:
        successors[str(row["kn_id"])].append(str(row["successor"]))
    items = [
        ObjectSnapshot(
            kn_id=kn_id,
            class_id=class_id,
            state=str(row["state"]),
            redirects=tuple(sorted(successors.get(kn_id, ()))),
            identifiers=tuple(sorted(named.identifiers.get(kn_id, ()), key=_identifier_order)),
            attributes=class_attributes(class_id, contract, named.attributes.get(kn_id, ())),
            readings=class_readings(
                class_id, classes[kn_id].current, contract, by_object.get(kn_id, ())
            ),
            classes=classes[kn_id].stated,
        )
        for row in objects
        for kn_id in (str(row["kn_id"]),)
        for class_id in classes[kn_id].current
    ]
    return Snapshot(as_of, tuple(sorted(items, key=lambda item: (item.class_id, item.kn_id))))


def read_snapshot(
    connection: Connection, audience: str, owner: ClaimOwner | None = None
) -> Snapshot:
    """Read identity, current facts, and observation claims inside the caller's transaction.

    An observation keeps the subject that its claims recorded, unless `owner` names another one.
    """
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
    readings = _fact_readings(connection, audience, known, contract, owned)
    events = tables["identity.lifecycle_events"]
    history = [
        dict(row)
        for row in connection.execute(sa.select(events).order_by(events.c.sequence)).mappings()
    ]
    classes = object_classes(
        _rows(connection, tables["identity.object_classes"]),
        {str(row["event_id"]): str(row["kind"]) for row in history},
    )
    built = assemble(
        contract,
        objects,
        classes,
        _rows(connection, tables["identity.redirects"]),
        _rows(connection, tables["identity.identifiers"]),
        _rows(connection, tables["identity.attributes"]),
        history,
        readings,
        as_of=as_of,
        evidence=partial(find_evidence, connection),
    )
    current = {kn_id: item.current for kn_id, item in classes.items()}
    observations, relations, omissions = read_linked(connection, contract, current, owner)
    return Snapshot(built.as_of, built.objects, observations, relations, omissions)


def _fact_readings(
    connection: Connection,
    audience: str,
    known: set[str],
    contract: InterchangeContract,
    skip: frozenset[str],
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
        reading = _fact(fact, claims, evidence, contract)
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
    contract: InterchangeContract,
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
    spec = contract.fields_by_id.get(field_id)
    return Reading(
        field_id=field_id,
        change=change,
        value=value if spec is None else wire_form(value, spec),
        has_value=has_value,
        missing_reason=missing,
        unit=_text(claim.get("normalized_unit")),
        conditions=conditions,
        provenance=_provenance(claim, row),
        rights=str(row["rights"]),
        source_id=str(row["source_id"]),
        changed_at=changed_at,
        claim_key=str(claim["claim_key"]),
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


def _identifier_order(item: Stated) -> tuple[str, str]:
    return item.value["namespace"], item.value["native_id"]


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
