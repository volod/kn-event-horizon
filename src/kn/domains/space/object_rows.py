"""The rows of the object and set tables: the current selected facts of each object.

An object has a row when it has the class of the table and a selected value in it. A column without a
selected value is null: unknown, in conflict or cleared. Values that belong together, such as a mass
and its basis, come from one source record or stay out. What qualifies a value, such as the currency of
an amount, stays out when no record states it with the value.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.domains.space.contract import space_tables
from kn.domains.space.model import Field, Table
from kn.domains.space.row_values import Refuse, column_value, oversized
from kn.domains.space.schema import TABLES, field_id
from kn.domains.space.selected_facts import Selected, selected_facts
from kn.domains.space.store import Row, replace_rows
from kn.evidence.read import lookup
from kn.identity.state import State
from kn.supply.objects import fact_digest

PROJECTIONS = {table.name: table for table in TABLES if table.kind in {"object", "set"}}
_CLASSES = {table.name: table.entity_class for table in PROJECTIONS.values() if table.entity_class}

type Found = Mapping[str, Selected]


def project_facts(
    connection: Connection,
    state: State,
    evidence: Mapping[str, sa.Table],
    kn_ids: Collection[str] | None,
    tables: Collection[Table],
    refuse: Refuse,
) -> None:
    """Bring the rows of these objects, or of all, to their current facts."""
    names = {field_id(table.name, item.name) for table in tables for item in _projected(table)}
    selected = selected_facts(connection, evidence, kn_ids, names)
    for table in tables:
        fields = {field_id(table.name, item.name): item.name for item in _projected(table)}
        rows: list[Row] = []
        for kn_id, facts in selected.items():
            found = {name: facts[key] for key, name in fields.items() if key in facts}
            rows.extend(_object_rows(connection, state, table, kn_id, found, refuse))
        target = space_tables()[table.name]
        replace_rows(connection, target, _stored(connection, target, kn_ids), rows)


def _object_rows(
    connection: Connection, state: State, table: Table, kn_id: str, found: Found, refuse: Refuse
) -> Iterator[Row]:
    """The rows that one object has in one table."""
    if not any(item.claims for item in found.values()):
        return
    if not state.classes.has(kn_id, _CLASSES[table.owner or table.name]):
        refuse(table, kn_id, {"entity class"})
        return
    build = _members if table.kind == "set" else _object
    known = {"kn_id": kn_id, **_knowledge(found)}
    for row in build(connection, state, table, kn_id, found, refuse):
        yield {**row, **known}


def _projected(table: Table) -> list[Field]:
    return [item for item in table.fields if item.policy]


def _stored(
    connection: Connection, table: sa.Table, kn_ids: Collection[str] | None
) -> Iterable[RowMapping]:
    if kn_ids is None:
        return connection.execute(sa.select(table)).mappings().all()
    return list(lookup(connection, table, table.c.kn_id, kn_ids))


def _knowledge(found: Found) -> Row:
    """When KN knew the newest of the facts, and which fact versions the row shows."""
    return {
        "projected_at": max(item.known_from for item in found.values()),
        "fact_digest": fact_digest(item.version for item in found.values()),
    }


def _object(
    connection: Connection, state: State, table: Table, kn_id: str, found: Found, refuse: Refuse
) -> Iterator[Row]:
    row: Row = {item.name: None for item in table.fields}
    misfits: set[str] = set()
    fields = {item.name: item for item in _projected(table)}
    chosen = {name: item.chosen for name, item in found.items() if item.chosen is not None}
    for name, claim in chosen.items():
        item = fields[name]
        try:
            row[item.name] = column_value(connection, state, item, claim.value)
        except ValueError:
            misfits.add(item.name)
    apart = {*_broken_pairs(table, row, found), *_foreign_qualifiers(table, row, found)}
    row.update(dict.fromkeys(apart))
    if misfits | apart:
        refuse(table, kn_id, misfits | apart)
    yield row


def _broken_pairs(table: Table, row: Row, found: Found) -> Iterator[str]:
    """The values of each pair that no one source record states."""
    for _, _, names in table.presence:
        if not _one_record(names, row, found):
            yield from (name for name in names if row[name] is not None)


def _foreign_qualifiers(table: Table, row: Row, found: Found) -> Iterator[str]:
    """What qualifies a value of this row, but comes only from records that do not state the value."""
    for value, qualifiers in table.qualified:
        present = [name for name in qualifiers if row[name] is not None and row[value] is not None]
        yield from (name for name in present if not _shared(found, value, name))


def _one_record(names: tuple[str, ...], row: Row, found: Found) -> bool:
    """Whether one source record states all of these values, or none has one."""
    present = [name for name in names if row[name] is not None]
    if len(present) != len(names):
        return not present
    return _shared(found, *names)


def _shared(found: Found, *names: str) -> bool:
    return bool(set.intersection(*(found[name].records() for name in names)))


def _members(
    connection: Connection, state: State, table: Table, kn_id: str, found: Found, refuse: Refuse
) -> Iterator[Row]:
    """A row for each member. With several member columns, a source record states one whole member."""
    columns = {item.name: item for item in _projected(table)}
    members: dict[tuple[Any, ...], Row] = {}
    by_record: dict[str, dict[str, set[Any]]] = defaultdict(lambda: defaultdict(set))
    misfits: set[str] = set()
    for name, item in found.items():
        for claim in item.claims:
            try:
                value = column_value(connection, state, columns[name], claim.value)
            except ValueError:
                misfits.add(name)
                continue
            by_record[claim.record_id if len(columns) > 1 else claim.key][name].add(value)
    for stated in by_record.values():
        row = {name: next(iter(stated[name]), None) for name in columns}
        unfit = _unfit_member(table, stated, row)
        misfits |= unfit
        if not unfit:
            members[tuple(row.values())] = row
    if misfits:
        refuse(table, kn_id, misfits)
    yield from members.values()


def _unfit_member(table: Table, stated: Mapping[str, set[Any]], row: Row) -> set[str]:
    """The columns for which a record states no one value, or one that is too long."""
    if any(len(stated[name]) != 1 for name in row):
        return {*row}
    return oversized(table, row)
