"""Refresh canonical histories using applied queue decisions and declared field policies."""

import json
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from functools import partial

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import Contract
from kn.contracts.physical import extensions
from kn.evidence.availability import TOMBSTONED, ClaimEvidenceStatus
from kn.evidence.fact_store import write
from kn.evidence.facts import fact_key
from kn.evidence.model import Claim
from kn.evidence.policy import UpdatePolicy
from kn.evidence.projection import history, subjects, successors
from kn.evidence.ranking import Context, RankTable
from kn.evidence.read import claims
from kn.evidence.selection import Subject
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
    arrived: Collection[str] = frozenset(),
    replace_history: bool = False,
) -> None:
    """Rewrite fact histories of declared fields; `touched` limits them to (KN ID, field ID).

    A touched KN ID stands for its current survivors, so a load that claims about a merged
    object refreshes the survivor's facts. `arrived` names the claims that this load added; they can
    change stored versions that the claims before them explain (`kn.evidence.fact_store`).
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
    context = Context(
        ranks=RankTable.read(),
        reviews=accepted_reviews(applied(connection)),
        resolve=state.resolve,
        positions=state.positions,
    )
    superseded = successors(stored)
    before = successors(_without(stored, arrived))
    for subject, values in grouped.items():
        policy = policies.get(subject.field_id)
        if policy is None or (scope is not None and (subject.kn_id, subject.field_id) not in scope):
            continue
        replay = partial(history, subject, policy=policy, context=context, withdrawn=withdrawn)
        write(
            connection,
            replay(values, superseded=superseded),
            tables,
            fact=_fact_key(subject, context),
            earlier=partial(replay, _without(values, arrived), superseded=before),
        )


def _without(values: Sequence[Claim], arrived: Collection[str]) -> list[Claim]:
    return [claim for claim in values if claim.key not in arrived]


def _fact_key(subject: Subject, context: Context) -> str:
    conditions = json.loads(subject.conditions_json)
    return fact_key(subject.kn_id, subject.field_id, conditions, context.audience.name)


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
