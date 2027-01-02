"""The current facts of objects, with the claims that state each selected value."""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.evidence.model import Claim
from kn.evidence.ranking import DEFAULT_AUDIENCE
from kn.evidence.read import lookup, stored_claims
from kn.evidence.records import json_object

# The outcomes of the claims that state the selected value or a member of the selected set.
_STATING = ("filled", "corroborated")


@dataclass(frozen=True)
class Selected:
    """The current version of one fact. `claims` has the chosen claim and those that agree with it."""

    version: str
    known_from: datetime
    chosen: Claim | None
    claims: tuple[Claim, ...]

    def records(self) -> set[str]:
        return {claim.record_id for claim in self.claims}


def selected_facts(
    connection: Connection,
    tables: Mapping[str, sa.Table],
    kn_ids: Collection[str] | None,
    fields: Collection[str],
) -> dict[str, dict[str, Selected]]:
    """The current facts of these objects, or of all, by KN ID and field ID."""
    current = _current(connection, tables["canonical_facts"], kn_ids, fields)
    outcomes = tables["selection_outcomes"]
    limit = outcomes.c.outcome.in_(_STATING)
    stating: dict[str, set[str]] = defaultdict(set)
    for row in lookup(connection, outcomes, outcomes.c.fact_version_id, current, limit):
        stating[row["fact_version_id"]].add(row["claim_key"])
    chosen = {version: row["claim_key"] for version, row in current.items() if row["claim_key"]}
    keys = {*chosen.values(), *(key for version in chosen for key in stating[version])}
    claims = {claim.key: claim for claim in stored_claims(connection, tables, keys)}
    ended = _replaced(connection, tables, [claims[key] for key in keys - {*chosen.values()}])
    found: dict[str, dict[str, Selected]] = defaultdict(dict)
    for version, row in current.items():
        key = chosen.get(version)
        named = set() if key is None else {key, *stating[version]} - ended
        found[row["kn_id"]][row["field_id"]] = Selected(
            version,
            row["knowledge_from"],
            None if key is None else claims[key],
            tuple(claims[item] for item in sorted(named)),
        )
    return found


def _current(
    connection: Connection,
    facts: sa.Table,
    kn_ids: Collection[str] | None,
    fields: Collection[str],
) -> dict[str, RowMapping]:
    """A value under conditions belongs to an observation, so only a fact without any counts."""
    limits = (
        facts.c.field_id.in_(sorted(fields)),
        facts.c.knowledge_to.is_(None),
        facts.c.audience == DEFAULT_AUDIENCE,
        facts.c.conditions_json == json_object({}),
    )
    rows: Iterable[RowMapping] = (
        connection.execute(sa.select(facts).where(*limits)).mappings()
        if kn_ids is None
        else lookup(connection, facts, facts.c.kn_id, kn_ids, *limits)
    )
    return {row["fact_version_id"]: row for row in rows}


def _replaced(
    connection: Connection, tables: Mapping[str, sa.Table], claims: Collection[Claim]
) -> set[str]:
    """The claims that their source replaced since. A fact version keeps naming one that agreed."""
    places = {claim.place for claim in claims}
    followed = {
        row["supersedes"]
        for name in ("claims", "withdrawn_claims")
        for row in lookup(connection, tables[name], tables[name].c.supersedes, places)
    }
    return {claim.key for claim in claims if claim.place in followed}
