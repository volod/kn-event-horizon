"""Keep the canonical space tables equal to the claims and facts in the same transaction.

Every change of a fact or a claim goes through `kn.review.facts`, which calls `project` after it: a
load, a merge, a split, a review decision, a withdrawal and a rebuild. The rows are a function of the
stored claims, facts and identities, so an incremental and a complete projection give the same. The
table specs drive it, and a new table needs no code here.
"""

import json
import logging
from collections.abc import Collection, Iterable, Mapping

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.domains.space.model import Table
from kn.domains.space.object_rows import PROJECTIONS, project_facts
from kn.domains.space.observation_rows import COLUMNS, project_readings
from kn.domains.space.row_values import Refuse
from kn.domains.space.schema import field_id
from kn.evidence.read import lookup
from kn.identity.state import State
from kn.review.fact_scope import family

_LOG = logging.getLogger(__name__)
# The object or set table of each projected field ID.
_TABLES = {
    field_id(table.name, field.name): table
    for table in PROJECTIONS.values()
    for field in table.fields
    if field.policy
}


def project(
    connection: Connection,
    state: State,
    evidence: Mapping[str, sa.Table],
    *,
    touched: Collection[tuple[str, str]] | None = None,
    records: Collection[str] | None = None,
) -> int:
    """Project the touched facts and their source records, or everything; return what has no place.

    `touched` names facts by KN ID and field ID. `records` names the source records whose claims
    or history changed; without it they are all records that state a touched field.
    """
    refused: list[str] = []

    def refuse(table: Table, subject: str, fields: Collection[str]) -> None:
        refused.append(subject)
        report = {"event": "row_incomplete", "table": table.name, "subject": subject}
        _LOG.warning(json.dumps({**report, "fields": sorted(fields)}))

    if touched is None:
        project_facts(connection, state, evidence, None, [*PROJECTIONS.values()], refuse)
        records = _records(connection, evidence, None, COLUMNS)
    else:
        _project_touched(connection, state, evidence, touched, refuse)
        if records is None:
            stated = {item for item in touched if item[1] in COLUMNS}
            records = _touched_records(connection, state, evidence, stated)
    project_readings(connection, state, evidence, records, refuse)
    return len(refused)


def _project_touched(
    connection: Connection,
    state: State,
    evidence: Mapping[str, sa.Table],
    touched: Collection[tuple[str, str]],
    refuse: Refuse,
) -> None:
    """Project the object and set tables of these facts, for the objects that stand for theirs."""
    facts = {item for item in touched if item[1] in _TABLES}
    if facts:
        tables = {_TABLES[name].name: _TABLES[name] for _, name in facts}
        objects = family(state, {kn_id for kn_id, _ in facts})
        project_facts(connection, state, evidence, objects, [*tables.values()], refuse)


def _touched_records(
    connection: Connection,
    state: State,
    evidence: Mapping[str, sa.Table],
    stated: Collection[tuple[str, str]],
) -> set[str]:
    """Every source record that states one of these fields for the objects that stand for these."""
    if not stated:
        return set()
    objects = family(state, {kn_id for kn_id, _ in stated})
    return _records(connection, evidence, objects, {name for _, name in stated})


def _records(
    connection: Connection,
    evidence: Mapping[str, sa.Table],
    kn_ids: Collection[str] | None,
    fields: Iterable[str],
) -> set[str]:
    """The source records that state these fields, or did so until a withdrawal."""
    found: set[str] = set()
    for name in ("claims", "withdrawn_claims"):
        table = evidence[name]
        limit = table.c.field_id.in_(sorted(fields))
        if kn_ids is None:
            query = sa.select(table.c.record_id).where(limit).distinct()
            found.update(connection.scalars(query))
        else:
            rows = lookup(connection, table, table.c.kn_id, kn_ids, limit)
            found.update(row["record_id"] for row in rows)
    return found
