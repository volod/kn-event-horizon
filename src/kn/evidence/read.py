"""Reconstruct immutable claim models from registered storage rows."""

import json
from collections.abc import Collection, Iterable, Iterator, Mapping
from itertools import batched
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.evidence.model import Claim, Evidence
from kn.evidence.records import Time

# Bound parameters of one lookup.
LOOKUP_BATCH = 500
VALUE_FIELDS = (
    ("text", "value_text", "text"),
    ("number", "value_number", "number"),
    ("boolean", "value_boolean", "boolean"),
    ("date", "value_date", "date"),
    ("concept", "value_concept", "concept"),
    ("object", "value_kn_id", "kn_id"),
    ("missing", "missing_reason", "reason"),
)


def claim(row: Mapping[str, Any], evidence: Evidence) -> Claim:
    kind, column, member = next(item for item in VALUE_FIELDS if row[item[1]] is not None)
    value = {"kind": kind, member: row[column]}
    if kind == "text":
        value["language"] = row["value_language"]
    if kind == "number":
        value.update(normalized_unit=row["normalized_unit"], conversion_rule=row["conversion_rule"])
    data = {name: row[name] for name in Claim.model_fields if name in row}
    data.update(
        conditions=json.loads(row["conditions_json"]),
        evidence=evidence,
        value=value,
    )
    for name in ("event", "published", "valid_from", "valid_to"):
        column = name if name.startswith("valid") else name + "_at"
        data[name] = (
            Time(at=row[column], precision=row[name + "_precision"])
            if row[column] is not None
            else None
        )
    return Claim.model_validate(data)


def claims(connection: Connection, tables: Mapping[str, sa.Table]) -> list[Claim]:
    evidence = connection.execute(sa.select(tables["evidence_records"])).mappings()
    return _models(connection.execute(sa.select(tables["claims"])).mappings(), evidence)


def stored_evidence(
    connection: Connection, tables: Mapping[str, sa.Table], evidence_id: str
) -> Evidence:
    table = tables["evidence_records"]
    query = sa.select(table).where(table.c.evidence_id == evidence_id)
    return evidence_of(connection.execute(query).mappings().one())


def evidence_of(row: RowMapping) -> Evidence:
    return Evidence.model_validate({name: row[name] for name in Evidence.model_fields})


def stored_claim(
    connection: Connection, tables: Mapping[str, sa.Table], claim_key: str
) -> Claim | None:
    table = tables["claims"]
    query = sa.select(table).where(table.c.claim_key == claim_key)
    row = connection.execute(query).mappings().one_or_none()
    if row is None:
        return None
    return claim(dict(row), stored_evidence(connection, tables, row["evidence_id"]))


def stored_claims(
    connection: Connection, tables: Mapping[str, sa.Table], keys: Collection[str]
) -> list[Claim]:
    table, records = tables["claims"], tables["evidence_records"]
    rows = list(lookup(connection, table, table.c.claim_key, keys))
    cited = {row["evidence_id"] for row in rows}
    return _models(rows, lookup(connection, records, records.c.evidence_id, cited))


def superseded_subjects(
    connection: Connection, tables: Mapping[str, sa.Table], claims: Iterable[Claim]
) -> set[tuple[str, str]]:
    """The object and field of each claim that these claims replace, also when it is another object."""
    table = tables["claims"]
    places = {item.supersedes for item in claims if item.supersedes is not None}
    return {
        (row["kn_id"], row["field_id"])
        for column in (table.c.claim_key, table.c.renews)
        for row in lookup(connection, table, column, places)
    }


def related_claims(
    connection: Connection,
    tables: Mapping[str, sa.Table],
    kn_ids: Collection[str],
    fields: Collection[str],
) -> list[Claim]:
    """Every claim that can shape the facts of these objects and fields, and few others.

    These are the claims about the objects, each claim that replaces one of them, and the
    predecessor whose subject an emptied claim joins. A claim that renews one stands for it.
    """
    table = tables["claims"]
    limit = table.c.field_id.in_(sorted(fields))
    found: dict[str, RowMapping] = {}
    arrived = list(lookup(connection, table, table.c.kn_id, kn_ids, limit))
    while arrived:
        found.update((row["claim_key"], row) for row in arrived)
        keys = {_place(row) for row in arrived}
        emptied = [row for row in arrived if row["change_kind"] == "emptied"]
        named = {row["supersedes"] for row in emptied} | {row["precedes"] for row in arrived}
        named -= {None, *(_place(row) for row in found.values())}
        arrived = [
            row
            for row in (
                *lookup(connection, table, table.c.supersedes, keys),
                *lookup(connection, table, table.c.precedes, {_place(row) for row in emptied}),
                *lookup(connection, table, table.c.claim_key, named),
                *lookup(connection, table, table.c.renews, named),
            )
            if row["claim_key"] not in found
        ]
    records = tables["evidence_records"]
    cited = {row["evidence_id"] for row in found.values()}
    return _models(found.values(), lookup(connection, records, records.c.evidence_id, cited))


def version_claims(
    connection: Connection,
    tables: Mapping[str, sa.Table],
    versions: Collection[str],
    fields: Collection[str],
) -> list[Claim]:
    """What these versions of source records state about these fields."""
    table, records = tables["claims"], tables["evidence_records"]
    limit = table.c.field_id.in_(sorted(fields))
    rows = list(lookup(connection, table, table.c.source_version_id, versions, limit))
    cited = {row["evidence_id"] for row in rows}
    return _models(rows, lookup(connection, records, records.c.evidence_id, cited))


def _place(row: RowMapping) -> str:
    return str(row["renews"] or row["claim_key"])


def lookup(
    connection: Connection,
    table: sa.Table,
    column: sa.Column[Any],
    values: Collection[str],
    *limits: sa.ColumnElement[bool],
) -> Iterator[RowMapping]:
    """The rows whose column has one of the values, read in bounded statements."""
    for batch in batched(sorted(values), LOOKUP_BATCH):
        query = sa.select(table).where(column.in_(batch), *limits)
        yield from connection.execute(query).mappings()


def _models(rows: Iterable[RowMapping], evidence: Iterable[RowMapping]) -> list[Claim]:
    records = {row["evidence_id"]: evidence_of(row) for row in evidence}
    return [claim(dict(row), records[row["evidence_id"]]) for row in rows]
