"""Read the current observation and relation claims of one snapshot."""

import json
import logging
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from itertools import batched
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.sqlalchemy import metadata
from kn.evidence.lineage import instant
from kn.evidence.model import Claim, Evidence
from kn.evidence.read import LOOKUP_BATCH, claim, lookup
from kn.evidence.store import evidence_tables
from kn.evidence.withdrawn import place_of, places, shown_withdrawals
from kn.identity.model import SourceKey
from kn.identity.store import contract as identity_contract
from kn.interchange.export.model import (
    ClaimOwner,
    ExportLoss,
    ObservationSnapshot,
    Reading,
    RelationSnapshot,
)
from kn.interchange.export.observations import (
    SPLIT_SUBJECT,
    WITHDRAWN_CONDITIONS,
    Statement,
    collect_observations,
    linked_fields,
)
from kn.interchange.export.query import _CHANGES, _claim_value, _provenance, _validity
from kn.interchange.field_values import wire_form
from kn.interchange.model import FieldSpec, InterchangeContract

_LOG = logging.getLogger(__name__)


def read_linked(
    connection: Connection,
    contract: InterchangeContract,
    classes: Mapping[str, tuple[str, ...]],
    owner: ClaimOwner | None = None,
) -> tuple[tuple[ObservationSnapshot, ...], tuple[RelationSnapshot, ...], tuple[ExportLoss, ...]]:
    """Current claims of known objects, grouped into observation and relation records."""
    owned = linked_fields(contract)
    if not owned or not classes:
        return (), (), ()
    statements: list[Statement] = []
    unknown: list[ExportLoss] = []
    skipped = 0
    found = _claims(connection, frozenset(owned), frozenset(classes))
    records = _records(connection, found)
    conditions = _stated_conditions(connection, found)
    for item in found:
        spec = contract.fields_by_id[item.field_id]
        record = records[item.record_id]
        subject = item.kn_id if owner is None else owner(item)
        if subject is None:
            unknown.append(
                ExportLoss(SPLIT_SUBJECT, owned[item.field_id], item.kn_id, item.field_id)
            )
            continue
        held = conditions.get(item.key, item.conditions)
        if held is None:
            loss = ExportLoss(WITHDRAWN_CONDITIONS, owned[item.field_id], item.kn_id, item.field_id)
            unknown.append(loss)
            continue
        stated = _statement(item, subject, owned[item.field_id], spec, record, held)
        if stated is None:
            skipped += 1
            continue
        statements.append(stated)
    if skipped:
        _LOG.info("skipped %d interchange observation claims", skipped)
    observations, relations, omissions = collect_observations(statements, classes, contract)
    return observations, relations, (*omissions, *unknown)


def _claims(
    connection: Connection, field_ids: frozenset[str], kn_ids: frozenset[str]
) -> list[Claim]:
    """Current claims in the journal order of their versions, the order that settles equal ones.

    A withdrawn claim still replaces its predecessor, as in fact selection. A late claim is replaced by
    the newer one that it precedes. A claim that renews another one is replaced by what follows that.
    """
    tables = evidence_tables()
    claims = tables["claims"]
    events = metadata(identity_contract()).tables["identity.lifecycle_events"]
    newer = places(tables, "newer")
    query = (
        sa.select(claims)
        .outerjoin(events, events.c.event_id == claims.c.source_version_id)
        .where(claims.c.field_id.in_(sorted(field_ids)))
        .where(
            ~sa.exists(
                sa.select(newer.c.claim_key).where(
                    sa.or_(
                        newer.c.supersedes == place_of(claims),
                        newer.c.claim_key == claims.c.precedes,
                    )
                )
            )
        )
        .order_by(events.c.sequence, claims.c.claim_key)
    )
    # The objects are every known one, too many to name in a statement.
    rows = [dict(row) for row in connection.execute(query).mappings() if row["kn_id"] in kn_ids]
    evidence = tables["evidence_records"]
    evidence_ids = {str(row["evidence_id"]) for row in rows}
    found = lookup(connection, evidence, evidence.c.evidence_id, evidence_ids)
    records = {
        str(row["evidence_id"]): Evidence.model_validate(
            {name: row[name] for name in Evidence.model_fields}
        )
        for row in found
    }
    loaded: list[Claim] = []
    for row in rows:
        record = records.get(str(row["evidence_id"]))
        if record is None:
            continue
        loaded.append(claim(row, record))
    return loaded


def _records(connection: Connection, claims: Sequence[Claim]) -> dict[str, SourceKey]:
    """The tracked source record of each claim, by record ID."""
    records = metadata(identity_contract()).tables["identity.source_records"]
    named = {item.record_id for item in claims}
    return {
        str(row["record_id"]): SourceKey(source=row["source"], key=row["native_key"])
        for row in lookup(connection, records, records.c.record_id, named)
    }


def _stated_conditions(
    connection: Connection, claims: Sequence[Claim]
) -> dict[str, dict[str, Any] | None]:
    """The conditions of emptied claims that name none, by claim key.

    A set that loses a member leaves them out. Such a claim empties the reading of the claim before
    it, as in fact selection. None means that they went with a withdrawn claim, so nothing tells
    which reading is empty.
    """
    tables = evidence_tables()
    waiting = {
        item.place: [item.key]
        for item in claims
        if item.change_kind == "emptied" and not item.conditions
    }
    found: dict[str, dict[str, Any] | None] = {key: {} for keys in waiting.values() for key in keys}
    while waiting:
        before: dict[str, list[str]] = defaultdict(list)
        for key, predecessor in _predecessors(connection, tables, waiting).items():
            before[predecessor] += waiting[key]
        stated, unnamed = _conditions(connection, tables, before)
        for name, conditions in stated.items():
            found.update(dict.fromkeys(before[name], conditions))
        waiting = {name: before[name] for name in unnamed}
    return found


def _conditions(
    connection: Connection, tables: Mapping[str, sa.Table], claims: Collection[str]
) -> tuple[dict[str, dict[str, Any] | None], set[str]]:
    """The conditions stated in these places, and those of emptied claims that name none."""
    gone = shown_withdrawals(connection, tables, claims)
    stated: dict[str, dict[str, Any] | None] = {
        row["claim_key"]: None for row in gone if row["conditional"]
    }
    unnamed: set[str] = set()
    held = tables["claims"]
    renewed = lookup(connection, held, held.c.renews, claims)
    for row in (*lookup(connection, held, held.c.claim_key, claims), *renewed):
        conditions, place = json.loads(row["conditions_json"]), row["renews"] or row["claim_key"]
        if row["change_kind"] == "emptied" and not conditions:
            stated.pop(place, None)
            unnamed.add(place)
        else:
            stated[place] = conditions
    return stated, unnamed


def _predecessors(
    connection: Connection, tables: Mapping[str, sa.Table], claims: Collection[str]
) -> dict[str, str]:
    """The claim right before each of these: a late one that stands before it, if there is any."""
    held = places(tables, "held")
    columns = (held.c.claim_key, held.c.supersedes, held.c.precedes)
    rows = [
        row
        for batch in batched(sorted(claims), LOOKUP_BATCH)
        for row in connection.execute(
            sa.select(*columns).where(
                sa.or_(held.c.claim_key.in_(batch), held.c.precedes.in_(batch))
            )
        )
    ]
    placed = {(row.supersedes, row.precedes) for row in rows if row.precedes is not None}
    pairs = [(row.supersedes, row.claim_key) for row in rows if row.supersedes is not None]
    pairs += [(row.claim_key, row.precedes) for row in rows if row.precedes is not None]
    return {
        after: first for first, after in pairs if after in claims and (first, after) not in placed
    }


def _statement(
    item: Claim,
    subject: str,
    class_id: str,
    spec: FieldSpec,
    record: SourceKey,
    conditions: Mapping[str, Any],
) -> Statement | None:
    change = _CHANGES.get(str(item.change_kind))
    if change is None:
        return None
    row = item.row()
    evidence = item.evidence
    changed_at = instant(evidence.fetched_at)
    validity = _validity({"valid_from": row.get("valid_from"), "valid_to": row.get("valid_to")})
    reading = _reading(item, row, change, changed_at, validity, spec)
    return Statement(
        subject,
        class_id,
        item.field_id,
        dict(conditions),
        reading,
        record,
    )


def _reading(
    item: Claim,
    row: dict[str, Any],
    change: str,
    changed_at: str,
    validity: dict[str, Any],
    spec: FieldSpec,
) -> Reading:
    if change == "not_stated":
        return Reading(field_id=item.field_id, change=change, changed_at=changed_at, **validity)
    has_value, value, missing = _claim_value(row)
    unit = row.get("normalized_unit")
    return Reading(
        field_id=item.field_id,
        change=change,
        value=wire_form(value, spec),
        has_value=has_value,
        missing_reason=missing,
        unit=None if unit is None else str(unit),
        provenance=_provenance(row, _evidence(item)),
        rights=str(item.evidence.rights),
        source_id=str(item.source_id),
        changed_at=changed_at,
        claim_key=item.key,
        **validity,
    )


def _evidence(item: Claim) -> dict[str, object]:
    evidence = item.evidence
    return {
        "fetched_at": evidence.fetched_at,
        "locator": evidence.locator,
        "origin_uri": evidence.origin_uri,
        "rights": evidence.rights,
    }
