"""Read and write native InvenTree vocabulary in the semantic schema."""

from collections.abc import Collection, Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection, RowMapping

from kn.contracts.sqlalchemy import metadata
from kn.evidence.store import evidence_tables
from kn.identity.store import contract as identity_contract
from kn.semantic.structure import Row, Snapshot, semantic_contract

TABLES = (
    "namespaces",
    "namespace_labels",
    "terms",
    "labels",
    "alternative_labels",
    "concept_schemes",
    "concepts",
    "concept_mappings",
)
TAGS = "entity_tags"


def read_snapshot(connection: Connection) -> Snapshot:
    """The stored vocabulary, in the contract's JSON wire encoding. Entity tags are no vocabulary."""
    model = metadata(semantic_contract())
    snapshot: Snapshot = {}
    for table in semantic_contract().tables:
        if table.name == TAGS:
            continue
        rows = connection.execute(sa.select(model.tables[f"semantic.{table.name}"])).mappings()
        snapshot[table.name] = [_wire(dict(row)) for row in rows]
    return snapshot


def own_tags(
    connection: Connection, source_id: str, methods: Collection[str]
) -> tuple[sa.Table, list[RowMapping]]:
    """The stored tags that these methods gave for the records of one source."""
    table = metadata(semantic_contract()).tables[f"semantic.{TAGS}"]
    records = metadata(identity_contract()).tables["identity.source_records"]
    query = (
        sa.select(table)
        .join(records, records.c.record_id == table.c.record_id)
        .where(records.c.source == source_id, table.c.method.in_(sorted(methods)))
    )
    return table, list(connection.execute(query).mappings())


def write_rows(connection: Connection, snapshot: Snapshot) -> None:
    """Insert or replace the given rows. The caller owns the transaction."""
    model = metadata(semantic_contract())
    for name in TABLES:
        table = model.tables[f"semantic.{name}"]
        rows = [_native(table, row) for row in snapshot.get(name, [])]
        if not rows:
            continue
        statement = insert(table).values(rows)
        updates = {
            column.name: statement.excluded[column.name]
            for column in table.columns
            if column.name not in {key.name for key in table.primary_key.columns}
        }
        if updates:
            statement = statement.on_conflict_do_update(
                index_elements=list(table.primary_key.columns), set_=updates
            )
        else:
            statement = statement.on_conflict_do_nothing(
                index_elements=list(table.primary_key.columns)
            )
        connection.execute(statement)


def merge(base: Snapshot, extra: Snapshot) -> Snapshot:
    """Replace rows of `extra` in `base` by primary key, keeping every other stored row."""
    merged: Snapshot = {name: list(rows) for name, rows in base.items()}
    contract = semantic_contract()
    for name, rows in extra.items():
        keys = tuple(contract.table(name).primary_key)
        incoming = {_key(row, keys): row for row in rows}
        kept = [row for row in merged.get(name, []) if _key(row, keys) not in incoming]
        merged[name] = [*kept, *incoming.values()]
    return merged


def entity_ids(connection: Connection) -> frozenset[str]:
    """Every KN ID, also of a retired or a split object, which a tag can still name."""
    table = metadata(identity_contract()).tables["identity.objects"]
    rows = connection.execute(sa.select(table.c.kn_id))
    return frozenset(row[0] for row in rows)


def evidence_ids(connection: Connection) -> frozenset[str]:
    table = evidence_tables()["evidence_records"]
    rows = connection.execute(sa.select(table.c.evidence_id))
    return frozenset(row[0] for row in rows)


def delete_terms(connection: Connection, identifiers: frozenset[str]) -> None:
    """Remove mapping terms that this import no longer holds."""
    if not identifiers:
        return
    model = metadata(semantic_contract())
    ids = list(identifiers)
    for name in ("concept_mappings", "labels"):
        table = model.tables[f"semantic.{name}"]
        column = table.c.id if "id" in table.c else table.c.term_id
        connection.execute(sa.delete(table).where(column.in_(ids)))
    terms = model.tables["semantic.terms"]
    connection.execute(sa.delete(terms).where(terms.c.id.in_(ids)))


def _key(row: Mapping[str, object], columns: Sequence[str]) -> tuple[object, ...]:
    return tuple(row[column] for column in columns)


def _wire(row: Row) -> Row:
    return {name: _wire_value(value) for name, value in row.items()}


def _wire_value(value: object) -> object:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return value


def _native(table: sa.Table, row: Mapping[str, object]) -> dict[str, object]:
    return {column.name: row.get(column.name) for column in table.columns}
