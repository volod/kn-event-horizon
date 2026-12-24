"""Refresh canonical histories using applied queue decisions and declared field policies."""

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from functools import partial

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import Contract
from kn.contracts.physical import extensions
from kn.evidence.availability import TOMBSTONED, ClaimEvidenceStatus
from kn.evidence.policy import UpdatePolicy
from kn.evidence.projection import history, subjects, successors, write
from kn.evidence.ranking import Context, RankTable
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.identity.claim_placement import fragment_successor
from kn.identity.journal import Journal
from kn.review.model import Decision
from kn.review.selection import accepted_reviews
from kn.review.store import decision_table


def applied(connection: Connection) -> tuple[Decision, ...]:
    table = decision_table()
    documents: sa.ScalarResult[str] = connection.scalars(sa.select(table.c.event_json))
    return tuple(Decision.model_validate_json(document) for document in documents)


def refresh(
    connection: Connection,
    identity: Journal,
    contracts: Sequence[Contract],
    tables: Mapping[str, sa.Table] | None = None,
    *,
    touched: Collection[tuple[str, str]] | None = None,
    replace_history: bool = False,
) -> None:
    """Rewrite fact histories of declared fields; `touched` limits them to (KN ID, field ID).

    A touched KN ID stands for its current survivors, so a load that claims about a merged
    object refreshes the survivor's facts.
    """
    tables = tables or evidence_tables()
    policies = _policies(contracts, touched)
    if not policies:
        return
    if replace_history:
        _clear_histories(connection, tables, policies)
    withdrawn = _withdrawn(connection, tables)
    state = identity.state()
    scope = (
        None
        if touched is None
        else {(kn_id, field) for item, field in touched for kn_id in state.resolve(item)}
    )
    stored = list(claims(connection, tables))
    grouped, _ = subjects(stored, state.resolve, split_owner=partial(fragment_successor, state))
    superseded = successors(stored)
    reviews = accepted_reviews(applied(connection))
    context = Context(
        ranks=RankTable.read(), reviews=reviews, resolve=state.resolve, positions=state.positions
    )
    for subject, values in grouped.items():
        policy = policies.get(subject.field_id)
        if policy is not None and (scope is None or (subject.kn_id, subject.field_id) in scope):
            versions = history(subject, values, policy, context, superseded, withdrawn=withdrawn)
            write(connection, versions, tables)


def _clear_histories(
    connection: Connection, tables: Mapping[str, sa.Table], policies: Mapping[str, UpdatePolicy]
) -> None:
    facts, outcomes = tables["canonical_facts"], tables["selection_outcomes"]
    fields = facts.c.field_id.in_(policies)
    versions = sa.select(facts.c.fact_version_id).where(fields)
    connection.execute(outcomes.delete().where(outcomes.c.fact_version_id.in_(versions)))
    connection.execute(facts.delete().where(fields))


def _withdrawn(connection: Connection, tables: Mapping[str, sa.Table]) -> dict[str, datetime]:
    status = tables[ClaimEvidenceStatus.TABLE]
    query = sa.select(status.c.claim_key, status.c.tombstoned_at).where(
        status.c.status == TOMBSTONED
    )
    return {row.claim_key: row.tombstoned_at for row in connection.execute(query)}


def _policies(
    contracts: Sequence[Contract], touched: Collection[tuple[str, str]] | None
) -> dict[str, UpdatePolicy]:
    """Declared update policies by field ID, limited to touched fields when given."""
    fields = None if touched is None else {field_id for _, field_id in touched}
    return {
        field.field_id: UpdatePolicy.model_validate(value)
        for contract in contracts
        for table in contract.tables
        for field in table.fields
        if (value := extensions(field).get("updatePolicy")) is not None
        and (fields is None or field.field_id in fields)
    }
