"""The confirmations that a fact refresh reads, and the facts that new ones can change."""

from collections.abc import Collection, Iterator, Mapping
from datetime import datetime
from itertools import batched
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence.observations import Repeat
from kn.evidence.read import LOOKUP_BATCH
from kn.identity.state import State

type Tables = Mapping[str, sa.Table]
# The KN ID and field of a fact.
type Place = tuple[str, str]


def stored_repeats(
    connection: Connection,
    tables: Tables,
    ranked: Collection[str],
    claim_keys: Collection[str] | None = None,
) -> list[Repeat]:
    """The confirmations that can count in a selection, of the given claims or of all.

    `ranked` names the fields whose claims rank by their newest observation. Elsewhere only a repeat
    that was observed before its claim counts.
    """
    return [
        Repeat(row.confirmation_id, row.claim_key, row.observed_at, row.recorded_at)
        for row in _confirmed(connection, tables, ranked, "claim_key", claim_keys)
    ]


def moved(
    connection: Connection,
    tables: Tables,
    state: State,
    ranked: Collection[str],
    confirmations: Collection[str],
) -> set[Place]:
    """The facts that these new confirmations can change.

    A source mostly repeats the value that is selected already. That changes nothing, and finding it
    out here saves reading every repeat of the value again at each fetch.
    """
    rows = list(_confirmed(connection, tables, ranked, "confirmation_id", confirmations))
    places = {(kn_id, row.field_id) for row in rows for kn_id in state.resolve(row.kn_id)}
    selected = _selected(connection, tables, places)
    return {
        (row.kn_id, row.field_id)
        for row in rows
        if row.field_id not in ranked
        or (since := selected.get(row.claim_key)) is None
        or row.recorded_at <= since
    }


def _selected(
    connection: Connection, tables: Tables, places: Collection[Place]
) -> dict[str, datetime]:
    """The claims of current facts without an open review, with the last time a claim was compared."""
    facts, outcomes, claims = (
        tables[name] for name in ("canonical_facts", "selection_outcomes", "claims")
    )
    compared = sa.func.max(claims.c.recorded_at)
    since = sa.func.greatest(facts.c.knowledge_from, compared).label("since")
    query = (
        sa.select(facts.c.claim_key, since)
        .join(outcomes, outcomes.c.fact_key == facts.c.fact_key)
        .join(claims, claims.c.claim_key == outcomes.c.claim_key)
        .where(
            facts.c.knowledge_to.is_(None),
            facts.c.claim_key.is_not(None),
            facts.c.review_item_id.is_(None),
        )
        .group_by(facts.c.fact_version_id)
    )
    found: dict[str, datetime] = {}
    for batch in batched(sorted(places), LOOKUP_BATCH):
        limit = sa.tuple_(facts.c.kn_id, facts.c.field_id).in_(batch)
        rows = connection.execute(query.where(limit))
        found.update((row.claim_key, row.since) for row in rows)
    return found


def _confirmed(
    connection: Connection,
    tables: Tables,
    ranked: Collection[str],
    column: str,
    values: Collection[str] | None,
) -> Iterator[sa.Row[Any]]:
    claims, confirmations = tables["claims"], tables["claim_confirmations"]
    query = (
        sa.select(
            confirmations.c.confirmation_id,
            confirmations.c.claim_key,
            confirmations.c.observed_at,
            confirmations.c.recorded_at,
            claims.c.kn_id,
            claims.c.field_id,
        )
        .join(claims, claims.c.claim_key == confirmations.c.claim_key)
        .where(
            sa.or_(
                claims.c.field_id.in_(sorted(ranked)),
                confirmations.c.observed_at < claims.c.observed_at,
            )
        )
    )
    if values is None:
        yield from connection.execute(query)
        return
    for batch in batched(sorted(values), LOOKUP_BATCH):
        limits = [confirmations.c[column].in_(batch)]
        if column == "claim_key":
            # Named on both sides, so that no join reads every claim.
            limits.append(claims.c.claim_key.in_(batch))
        yield from connection.execute(query.where(*limits))
