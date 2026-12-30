"""Deterministic current and as-of views over claims, facts and relations.

`knowledge_time` asks what KN had recorded at that instant; None asks for the current view.
`valid_time` asks what held at that instant; None applies no validity filter. Intervals are
half-open. A null validity bound is unknown or open, so it never excludes a row.
At an explicit valid time a scheduled successor retires its predecessor only from the start of
its correction chain; a query without a valid time keeps latest-recorded supersession.
"""

from collections.abc import Mapping
from datetime import datetime

import sqlalchemy as sa

from kn.evidence.supersession import SCHEDULED
from kn.evidence.withdrawn import place_of, places
from kn.instants import utc


def claims_as_of(
    tables: Mapping[str, sa.Table],
    knowledge_time: datetime | None = None,
    valid_time: datetime | None = None,
) -> sa.Select[tuple[object, ...]]:
    """Recorded claims in force at the valid time, or the latest-recorded current claims.

    What a withdrawn claim replaced stays replaced.
    """
    claims = tables["claims"]
    clauses: list[sa.ColumnElement[bool]] = [
        _valid(claims, valid_time),
        ~_retired(tables, knowledge_time, valid_time),
    ]
    if knowledge_time is not None:
        clauses.append(claims.c.recorded_at <= utc(knowledge_time))
    return (
        sa.select(claims)
        .where(*clauses)
        .order_by(claims.c.kn_id, claims.c.field_id, claims.c.claim_key)
    )


def facts_as_of(
    facts: sa.Table, knowledge_time: datetime | None = None, valid_time: datetime | None = None
) -> sa.Select[tuple[object, ...]]:
    """The one fact version per fact key whose knowledge interval holds the instant."""
    known = _interval(facts.c.knowledge_from, facts.c.knowledge_to, knowledge_time)
    return (
        sa.select(facts)
        .where(known, _valid(facts, valid_time))
        .order_by(facts.c.kn_id, facts.c.field_id, facts.c.fact_key)
    )


def relations_as_of(
    relations: sa.Table,
    knowledge_time: datetime | None = None,
    valid_time: datetime | None = None,
) -> sa.Select[tuple[object, ...]]:
    known = _interval(relations.c.opened_at, relations.c.closed_at, knowledge_time)
    return (
        sa.select(relations)
        .where(known, _valid(relations, valid_time))
        .order_by(relations.c.relation_key, relations.c.assertion_id)
    )


def _retired(
    tables: Mapping[str, sa.Table], knowledge_time: datetime | None, valid_time: datetime | None
) -> sa.ColumnElement[bool]:
    claims, successor = tables["claims"], places(tables, "successor")
    replaced = sa.select(successor.c.claim_key).where(
        _follows(tables, place_of(claims), claims.c.precedes, successor, knowledge_time)
    )
    if knowledge_time is not None:
        replaced = replaced.where(successor.c.recorded_at <= utc(knowledge_time))
    if valid_time is None:
        return replaced.exists()
    instant = utc(valid_time)
    correction = replaced.where(_correction(successor))
    starts = _schedule_starts(tables, knowledge_time)
    scheduled = (
        replaced.where(successor.c.revision_kind == SCHEDULED)
        .where(starts.c.root == successor.c.claim_key)
        .where(sa.or_(starts.c.valid_from.is_(None), starts.c.valid_from <= instant))
    )
    return sa.or_(correction.exists(), scheduled.exists())


def _follows(
    tables: Mapping[str, sa.Table],
    key: sa.ColumnElement[str],
    precedes: sa.ColumnElement[str | None],
    successor: sa.FromClause,
    knowledge_time: datetime | None,
) -> sa.ColumnElement[bool]:
    """Whether a claim comes right after the one with this key, as `supersession.followers` reads.

    A claim that arrived late stands between that claim and the one that followed it before.
    """
    late = places(tables, "late")
    between = sa.select(late.c.claim_key).where(
        late.c.supersedes == key, late.c.precedes == successor.c.claim_key
    )
    if knowledge_time is not None:
        between = between.where(late.c.recorded_at <= utc(knowledge_time))
    beside = sa.or_(successor.c.supersedes == key, successor.c.claim_key == precedes)
    # A nested query is correlated only with the one around it unless it leaves the others out.
    return sa.and_(beside, ~between.correlate_except(late).exists())


def _schedule_starts(
    tables: Mapping[str, sa.Table], knowledge_time: datetime | None
) -> sa.Subquery:
    """Correction-chain heads of scheduled claims, with the valid-from that starts the cut."""
    claims = places(tables, "scheduled")
    known = [] if knowledge_time is None else [claims.c.recorded_at <= utc(knowledge_time)]
    heads = (
        sa.select(
            claims.c.claim_key.label("root"),
            claims.c.claim_key.label("head"),
            claims.c.valid_from.label("valid_from"),
            claims.c.precedes.label("precedes"),
        )
        .where(claims.c.revision_kind == SCHEDULED, *known)
        .cte("schedule_heads", recursive=True)
    )
    successor = places(tables, "correction")
    walk_known = [] if knowledge_time is None else [successor.c.recorded_at <= utc(knowledge_time)]
    walk = sa.select(
        heads.c.root, successor.c.claim_key, successor.c.valid_from, successor.c.precedes
    ).where(
        _follows(tables, heads.c.head, heads.c.precedes, successor, knowledge_time),
        _correction(successor),
        *walk_known,
    )
    chain = heads.union_all(walk)
    nxt = places(tables, "next_correction")
    nxt_known = [] if knowledge_time is None else [nxt.c.recorded_at <= utc(knowledge_time)]
    continued = (
        sa.select(nxt.c.claim_key)
        .where(
            _follows(tables, chain.c.head, chain.c.precedes, nxt, knowledge_time),
            _correction(nxt),
            *nxt_known,
        )
        .exists()
    )
    return sa.select(chain.c.root, chain.c.valid_from).where(~continued).subquery()


def _correction(table: sa.FromClause) -> sa.ColumnElement[bool]:
    return sa.or_(table.c.revision_kind.is_(None), table.c.revision_kind != SCHEDULED)


def _interval(
    start: sa.ColumnElement[datetime], end: sa.ColumnElement[datetime], at: datetime | None
) -> sa.ColumnElement[bool]:
    if at is None:
        return end.is_(None)
    instant = utc(at)
    return sa.and_(start <= instant, sa.or_(end.is_(None), end > instant))


def _valid(table: sa.Table, at: datetime | None) -> sa.ColumnElement[bool]:
    if at is None:
        return sa.true()
    instant = utc(at)
    return sa.and_(
        sa.or_(table.c.valid_from.is_(None), table.c.valid_from <= instant),
        sa.or_(table.c.valid_to.is_(None), table.c.valid_to > instant),
    )
