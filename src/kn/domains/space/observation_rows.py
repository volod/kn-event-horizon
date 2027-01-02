"""The rows of the observation tables: one for each reading that a source record states."""

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from itertools import batched
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.physical import extensions
from kn.contracts.row_keys import fits_row_key, row_key
from kn.domains.space.contract import space_contract, space_tables
from kn.domains.space.model import Field, Table
from kn.domains.space.readings import Held, Reading, readings
from kn.domains.space.row_values import Refuse, broken_rules, column_value, oversized
from kn.domains.space.schema import TABLES, field_id
from kn.domains.space.store import Row, replace_rows
from kn.evidence.availability import ClaimEvidenceStatus
from kn.evidence.model import Claim
from kn.evidence.read import LOOKUP_BATCH, lookup, version_claims
from kn.evidence.values import Missing, NumberValue
from kn.evidence.withdrawn import WithdrawnClaim
from kn.identity.state import State
from kn.identity.tracking.slots import SlotKey, baseline

type Tables = Mapping[str, sa.Table]
# The slot of a withdrawn claim and the change set that made it, by claim key.
type Made = Mapping[str, tuple[SlotKey, str | None]]

OBSERVATIONS = {table.name: table for table in TABLES if table.kind == "observation"}
# The observation table and the column of each field ID.
COLUMNS: dict[str, tuple[Table, Field]] = {
    field_id(table.name, field.name): (table, field)
    for table in OBSERVATIONS.values()
    for field in table.fields
}
# What KN knows about the newest claim of a reading. No source states these columns.
_PROVENANCE: dict[str, Callable[[Claim], Any]] = {
    "claim_id": lambda claim: claim.key,
    "source_id": lambda claim: claim.source_id,
    "source_version_id": lambda claim: claim.source_version_id,
    "evidence_id": lambda claim: claim.evidence.key,
    "assertion_type": lambda claim: claim.assertion_type,
    "observed_at": lambda claim: claim.observed_at,
    "recorded_at": lambda claim: claim.recorded_at,
}


def project_readings(
    connection: Connection,
    state: State,
    evidence: Tables,
    records: Collection[str],
    refuse: Refuse,
) -> None:
    """Bring the rows of these source records to what their claims state now."""
    for batch in batched(sorted(records), LOOKUP_BATCH):
        versions = {
            version: record for record in batch for version in state.record_versions.get(record, ())
        }
        held: dict[str, dict[str, list[Claim | WithdrawnClaim]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for item in _placed(connection, evidence, versions):
            held[COLUMNS[item.field_id][0].name][item.record_id].append(item)
        made = _made(connection, evidence, held)
        for name, by_record in held.items():
            expected = {
                row[key]: row
                for record, items in by_record.items()
                for key, row in _rows(
                    connection, state, OBSERVATIONS[name], record, items, made, refuse
                )
            }
            table = space_tables()[name]
            stored = lookup(connection, table, table.c.source_version_id, versions)
            replace_rows(connection, table, stored, expected.values())


def _placed(
    connection: Connection, evidence: Tables, versions: Collection[str]
) -> Iterator[Claim | WithdrawnClaim]:
    """The claims of these source versions in the observation tables, with the withdrawn ones."""
    yield from version_claims(connection, evidence, versions, COLUMNS)
    withdrawn = evidence[WithdrawnClaim.TABLE]
    limit = withdrawn.c.field_id.in_(COLUMNS)
    for row in lookup(connection, withdrawn, withdrawn.c.source_version_id, versions, limit):
        yield WithdrawnClaim.of(row)


def _made(
    connection: Connection, evidence: Tables, held: Mapping[str, Mapping[str, Iterable[Held]]]
) -> Made:
    """What the place of a withdrawn claim does not tell about its statement."""
    gone = {
        item.key
        for records in held.values()
        for items in records.values()
        for item in items
        if isinstance(item, WithdrawnClaim)
    }
    status = evidence[ClaimEvidenceStatus.TABLE]
    return {
        row["claim_key"]: ((row["field_id"], row["source_item_key"]), row["change_set_id"])
        for row in lookup(connection, status, status.c.claim_key, gone)
    }


def _since(state: State, one: Held, made: Made) -> Callable[[Held], int]:
    """The position of the version that first states a claim of the record of this one."""
    known = baseline(state, state.versions[one.source_version_id].record)

    def position(item: Held) -> int:
        if isinstance(item, Claim):
            slot, change_set_id = (item.field_id, item.source_item_key), item.change_set_id
        else:
            slot, change_set_id = made[item.key]
        return known.since(slot, item.source_version_id, change_set_id)

    return position


def _rows(
    connection: Connection,
    state: State,
    table: Table,
    record: str,
    items: Sequence[Claim | WithdrawnClaim],
    made: Made,
    refuse: Refuse,
) -> Iterator[tuple[str, Row]]:
    key = next(field.name for field in table.fields if field.pk)
    declared = extensions(
        next(f for f in space_contract().table(table.name).fields if f.name == key)
    )
    kind = declared["key"]["kinds"][0]
    claims = [item for item in items if isinstance(item, Claim)]
    gone = [item for item in items if isinstance(item, WithdrawnClaim)]
    for reading in readings(claims, gone, _since(state, items[0], made)):
        row, misfits = _row(connection, state, table, reading)
        if not misfits and not fits_row_key(space_contract(), kind, row):
            misfits = {key}
        if misfits:
            refuse(table, record, misfits)
            continue
        row[key] = row_key(space_contract(), kind, row)
        yield key, row


def _row(
    connection: Connection, state: State, table: Table, reading: Reading
) -> tuple[Row, set[str]]:
    """The row of a reading, and the fields for which there can be none."""
    position = {field.name: index for index, field in enumerate(table.fields)}
    stated = sorted(reading.claims, key=lambda claim: position[COLUMNS[claim.field_id][1].name])
    newest = max(stated, key=lambda claim: claim.recorded_at)
    row: Row = {field.name: None for field in table.fields}
    misfits = {COLUMNS[item][1].name for item in reading.withdrawn}
    for name, claims in _by_column(stated).items():
        field = COLUMNS[claims[0].field_id][1]
        try:
            if len(claims) > 1 or name in _PROVENANCE or field.pk:
                raise ValueError("a source states one value of a column that is not KN's own")
            row[name] = column_value(connection, state, field, claims[0].value)
        except ValueError:
            misfits.add(name)
    row.update({name: read(newest) for name, read in _PROVENANCE.items()})
    _fill(row, stated, newest, reading.timed)
    if not misfits and table.derive is not None:
        misfits |= _derive(table, row)
    key = next(field.name for field in table.fields if field.pk)
    broken = {name for names in broken_rules(table, row) for name in names} - {key}
    return row, misfits | broken | oversized(table, row)


def _by_column(claims: Iterable[Claim]) -> dict[str, list[Claim]]:
    """The claims of each column. A set that lost an item still has its other items."""
    found: dict[str, list[Claim]] = defaultdict(list)
    for claim in claims:
        found[COLUMNS[claim.field_id][1].name].append(claim)
    return {
        name: [item for item in items if not isinstance(item.value, Missing)] or items[:1]
        for name, items in found.items()
    }


def _fill(row: Row, stated: Sequence[Claim], newest: Claim, timed: Claim | None) -> None:
    """What the source states once for the whole record, and why no number is known."""
    start, end = (None, None) if timed is None else (timed.valid_from, timed.valid_to)
    given = {
        "valid_from": None if start is None else start.at,
        "valid_to": None if end is None else end.at,
        "received_at": newest.evidence.fetched_at,
        "missing_reason": _missing_reason(stated),
    }
    row.update({name: value for name, value in given.items() if name in row and row[name] is None})


def _missing_reason(stated: Sequence[Claim]) -> str | None:
    numbers = [claim.value for claim in stated if COLUMNS[claim.field_id][1].logical == "number"]
    if any(isinstance(value, NumberValue) for value in numbers):
        return None
    return next((value.reason for value in numbers if isinstance(value, Missing)), None)


def _derive(table: Table, row: Row) -> set[str]:
    """Add the derived columns. A source that states another value for one is refused."""
    assert table.derive is not None
    try:
        derived = table.derive(row)
    except ValueError:
        return {"derived columns"}
    different = {name for name, value in derived.items() if row[name] not in {None, value}}
    row.update({name: value for name, value in derived.items() if name not in different})
    return different
