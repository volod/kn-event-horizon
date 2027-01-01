"""The rows of the observation tables: one for each reading that a source record states."""

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from itertools import batched
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.physical import extensions
from kn.contracts.row_keys import row_key
from kn.domains.space.contract import space_contract, space_tables
from kn.domains.space.model import Field, Table
from kn.domains.space.readings import readings
from kn.domains.space.row_values import Refuse, broken_rules, column_value
from kn.domains.space.schema import TABLES, field_id
from kn.domains.space.store import Row, replace_rows
from kn.evidence.model import Claim
from kn.evidence.read import LOOKUP_BATCH, lookup, version_claims
from kn.evidence.values import Missing, NumberValue
from kn.evidence.withdrawn import WithdrawnClaim
from kn.identity.state import State

type Tables = Mapping[str, sa.Table]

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
        for name, by_record in held.items():
            expected = {
                row[key]: row
                for record, items in by_record.items()
                for key, row in _rows(connection, state, OBSERVATIONS[name], record, items, refuse)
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


def _rows(
    connection: Connection,
    state: State,
    table: Table,
    record: str,
    items: Sequence[Claim | WithdrawnClaim],
    refuse: Refuse,
) -> Iterator[tuple[str, Row]]:
    key = next(field.name for field in table.fields if field.pk)
    declared = extensions(
        next(f for f in space_contract().table(table.name).fields if f.name == key)
    )
    claims = [item for item in items if isinstance(item, Claim)]
    gone = [item for item in items if isinstance(item, WithdrawnClaim)]
    for reading in readings(claims, gone):
        row, misfits = _row(connection, state, table, reading)
        if misfits:
            refuse(table, record, misfits)
            continue
        row[key] = row_key(space_contract(), declared["key"]["kinds"][0], row)
        yield key, row


def _row(
    connection: Connection, state: State, table: Table, reading: Sequence[Claim]
) -> tuple[Row, set[str]]:
    """The row of a reading, and the fields for which there can be none."""
    position = {field.name: index for index, field in enumerate(table.fields)}
    stated = sorted(reading, key=lambda claim: position[COLUMNS[claim.field_id][1].name])
    newest = max(stated, key=lambda claim: claim.recorded_at)
    row: Row = {field.name: None for field in table.fields}
    misfits: set[str] = set()
    for name, claims in _by_column(stated).items():
        field = COLUMNS[claims[0].field_id][1]
        try:
            if len(claims) > 1 or name in _PROVENANCE or field.pk:
                raise ValueError("a source states one value of a column that is not KN's own")
            row[name] = column_value(connection, state, field, claims[0].value)
        except ValueError:
            misfits.add(name)
    row.update({name: read(newest) for name, read in _PROVENANCE.items()})
    _fill(row, stated, newest)
    if not misfits and table.derive is not None:
        misfits |= _derive(table, row)
    key = next(field.name for field in table.fields if field.pk)
    broken = {name for names in broken_rules(table, row) for name in names} - {key}
    return row, misfits | broken


def _by_column(claims: Iterable[Claim]) -> dict[str, list[Claim]]:
    """The claims of each column. A set that lost an item still has its other items."""
    found: dict[str, list[Claim]] = defaultdict(list)
    for claim in claims:
        found[COLUMNS[claim.field_id][1].name].append(claim)
    return {
        name: [item for item in items if not isinstance(item.value, Missing)] or items[:1]
        for name, items in found.items()
    }


def _fill(row: Row, stated: Sequence[Claim], newest: Claim) -> None:
    """What the source states once for the whole record, and why no number is known."""
    newest_first = sorted(stated, key=lambda claim: claim.recorded_at, reverse=True)
    starts = [claim.valid_from.at for claim in newest_first if claim.valid_from is not None]
    ends = [claim.valid_to.at for claim in newest_first if claim.valid_to is not None]
    given = {
        "valid_from": next(iter(starts), None),
        "valid_to": next(iter(ends), None),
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
