"""Store fact histories: idempotent rows, knowledge ends and versions that a late claim changed.

A claim can arrive after later or simultaneous claims were projected. It then changes versions that
are already stored. Those rows are replaced only when the claims known before the load explain every
stored version of the fact.
"""

from collections.abc import Callable, Collection, Iterable, Mapping
from itertools import batched
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence.facts import SelectionOutcome
from kn.evidence.projection import Version
from kn.evidence.read import LOOKUP_BATCH
from kn.evidence.reviews import ReviewItem
from kn.evidence.selection import SELECTOR
from kn.evidence.store import evidence_tables, record

# The history that the stored rows had before the claims of a load arrived.
type Earlier = Callable[[], Iterable[Version]]


def write(
    connection: Connection,
    versions: Iterable[Version],
    tables: Mapping[str, sa.Table] | None = None,
    *,
    fact: str | None = None,
    earlier: Earlier | None = None,
) -> int:
    """Store versions, items and outcomes; set each stored version's knowledge end.

    A stored version of the same fact that this history does not contain refuses the write:
    the projection is rebuilt from claims and decisions, never patched by hand. With `earlier`,
    rows that it contains are replaced instead, and any other row still refuses the write. `fact`
    names the fact key, so a history without versions also replaces the stored ones.
    """
    tables = tables or evidence_tables()
    facts = tables["canonical_facts"]
    ordered = list(versions)
    added = 0
    with connection.begin_nested():
        expected = {version.fact.key: version.fact.knowledge_to for version in ordered}
        keys = {version.fact.fact_key for version in ordered} | ({fact} if fact else set())
        _replace(connection, tables, keys, ordered, earlier)
        for key, end in expected.items():
            connection.execute(
                sa.update(facts).where(facts.c.fact_version_id == key).values(knowledge_to=end)
            )
        for version in ordered:
            added += record(connection, version.records, tables)
    return added


def _replace(
    connection: Connection,
    tables: Mapping[str, sa.Table],
    fact_keys: Collection[str],
    versions: list[Version],
    earlier: Earlier | None,
) -> None:
    """Delete stored versions, outcomes and unanswered items that only the earlier history contains."""
    facts, outcomes, items = (
        tables[name] for name in ("canonical_facts", "selection_outcomes", "review_items")
    )
    stored = _keys(connection, facts.c.fact_version_id, facts.c.fact_key, fact_keys)
    unknown = stored - _versions(versions)
    extra: set[str] = set()
    if earlier is not None:
        extra = _keys(connection, outcomes.c.outcome_id, outcomes.c.fact_key, fact_keys)
        extra -= _outcomes(versions)
    if not unknown and not extra:
        return
    explained = [] if earlier is None else list(earlier())
    refused = sorted(stored - _versions(explained))
    if unknown and refused:
        raise ValueError(f"stored fact versions differ from the projection: {refused[0]}")
    extra &= _outcomes(explained)
    connection.execute(outcomes.delete().where(outcomes.c.outcome_id.in_(extra)))
    delete_versions(connection, tables, unknown)
    delete_unanswered(
        connection,
        tables,
        items.c.fact_key.in_(fact_keys),
        items.c.item_id.not_in(_items(versions)),
    )


def delete_versions(
    connection: Connection, tables: Mapping[str, sa.Table], keys: Collection[str] | sa.Select[Any]
) -> None:
    """Delete stored versions with their outcomes.

    Give the keys, not a query, when they are few beside the table: a join with a query can read the
    whole table. A query is for the versions of every object.
    """
    facts, outcomes = tables["canonical_facts"], tables["selection_outcomes"]
    batches = [keys] if isinstance(keys, sa.Select) else batched(sorted(keys), LOOKUP_BATCH)
    for batch in batches:
        connection.execute(outcomes.delete().where(outcomes.c.fact_version_id.in_(batch)))
        connection.execute(facts.delete().where(facts.c.fact_version_id.in_(batch)))


def delete_unanswered(
    connection: Connection, tables: Mapping[str, sa.Table], *limits: sa.ColumnElement[bool]
) -> None:
    """Delete the review items that a selection opened and that no person has answered.

    The history that replaces a deleted one opens its own items again. An answered item stays,
    because its decision cites it.
    """
    items, decisions = tables["review_items"], tables["review_decisions"]
    opened: sa.ScalarResult[str] = connection.scalars(
        sa.select(items.c.item_id).where(items.c.opened_by == SELECTOR, *limits)
    )
    for batch in batched(sorted(opened), LOOKUP_BATCH):
        answered = _keys(connection, decisions.c.item_id, decisions.c.item_id, batch)
        unanswered = set(batch) - answered
        connection.execute(items.delete().where(items.c.item_id.in_(unanswered)))


def _keys(
    connection: Connection,
    key: sa.Column[str],
    fact_key: sa.Column[str],
    fact_keys: Collection[str],
) -> set[str]:
    return set(connection.scalars(sa.select(key).where(fact_key.in_(fact_keys))))


def _versions(versions: Iterable[Version]) -> set[str]:
    return {version.fact.key for version in versions}


def _items(versions: Iterable[Version]) -> set[str]:
    return {
        row.key for version in versions for row in version.records if isinstance(row, ReviewItem)
    }


def _outcomes(versions: Iterable[Version]) -> set[str]:
    return {
        row.key
        for version in versions
        for row in version.records
        if isinstance(row, SelectionOutcome)
    }
