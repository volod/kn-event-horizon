"""Refresh canonical histories using applied queue decisions and declared field policies."""

import json
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import batched
from typing import NamedTuple

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import Contract
from kn.contracts.physical import extensions
from kn.domains.space.projection import project
from kn.domains.space.schema import CONTRACT_ID as SPACE_MODEL
from kn.evidence.fact_store import delete_unanswered, delete_versions, write
from kn.evidence.facts import fact_key
from kn.evidence.model import Claim
from kn.evidence.observations import Observations, Repeat, newest_counts
from kn.evidence.policy import UpdatePolicy
from kn.evidence.projection import history, subjects, successors
from kn.evidence.ranking import Context, RankTable
from kn.evidence.read import LOOKUP_BATCH, claims, related_claims
from kn.evidence.selection import Subject
from kn.evidence.store import evidence_tables
from kn.evidence.supersession import Placed
from kn.evidence.withdrawn import Beside, WithdrawnClaim, withdrawals
from kn.identity.claim_placement import claim_successor
from kn.identity.journal import Journal
from kn.identity.state import State
from kn.review.fact_scope import applied, decisions_about, family
from kn.review.model import Decision
from kn.review.repeats import moved, stored_repeats
from kn.review.selection import accepted_reviews
from kn.review.tags import classification_fields, project_tags
from kn.semantic.classification import classification_policy, classified_scheme
from kn.semantic.structure import semantic_contract


@dataclass(frozen=True)
class Arrived:
    """The keys of the claims and confirmations that a load added."""

    claims: frozenset[str] = frozenset()
    confirmations: frozenset[str] = frozenset()


class Unplaced(NamedTuple):
    """What the projections of a refresh could not place."""

    # Rows or values without a place in the typed tables.
    rows: int = 0
    # Claims of a classification field that name no concept of its scheme.
    classifications: int = 0


def refresh(
    connection: Connection,
    identity: Journal,
    contracts: Sequence[Contract],
    tables: Mapping[str, sa.Table] | None = None,
    *,
    touched: Collection[tuple[str, str]] | None = None,
    arrived: Arrived | None = None,
    records: Collection[str] | None = None,
    replace_history: bool = False,
) -> Unplaced:
    """Rewrite the fact histories of declared fields from the current identity journal."""
    state = identity.state()
    return refresh_from(
        connection,
        state,
        contracts,
        tables,
        touched=touched,
        arrived=arrived,
        records=records,
        replace_history=replace_history,
    )


def refresh_from(
    connection: Connection,
    state: State,
    contracts: Sequence[Contract],
    tables: Mapping[str, sa.Table] | None = None,
    *,
    touched: Collection[tuple[str, str]] | None = None,
    arrived: Arrived | None = None,
    records: Collection[str] | None = None,
    replace_history: bool = False,
) -> Unplaced:
    """Rewrite fact histories of declared fields; `touched` limits them to (KN ID, field ID).

    A touched KN ID stands for its current survivors, so a load that claims about a merged
    object refreshes the survivor's facts. `arrived` names the claims and confirmations that this
    load added. They can change stored versions that the rows before them explain
    (`kn.evidence.fact_store`), and a confirmation touches the facts that it can change.
    `replace_history` first deletes the stored histories, also those of objects that now redirect.

    The typed rows of the domains and the entity tags follow in the same transaction. `records` names
    the source records whose claims or history changed; without it every record of a touched fact is
    read.
    """
    tables = tables or evidence_tables()
    arrived = arrived or Arrived()
    touched = _with_repeated(connection, tables, state, contracts, touched, arrived)
    policies = _policies(connection, contracts, touched)
    if policies:
        _rewrite(connection, state, tables, policies, touched, arrived, replace_history)
    deployed = {contract.contract_id for contract in contracts}
    rows = classifications = 0
    if SPACE_MODEL in deployed:
        rows = project(connection, state, tables, touched=touched, records=records)
    if semantic_contract().contract_id in deployed:
        classified = _classified(touched)
        if classified is None or classified:
            classifications = project_tags(connection, state, tables, classified)
    return Unplaced(rows, classifications)


def _classified(touched: Collection[tuple[str, str]] | None) -> set[str] | None:
    """The objects with a touched classification, or none when every fact is refreshed."""
    if touched is None:
        return None
    return {kn_id for kn_id, field_id in touched if classified_scheme(field_id) is not None}


def _rewrite(
    connection: Connection,
    state: State,
    tables: Mapping[str, sa.Table],
    policies: Mapping[str, UpdatePolicy],
    touched: Collection[tuple[str, str]] | None,
    arrived: Arrived,
    replace_history: bool,
) -> None:
    scope = _scope(state, touched)
    related = None if scope is None else family(state, {kn_id for kn_id, _ in scope})
    if replace_history:
        _clear_histories(connection, tables, policies, state, scope)
    stored, decisions, gone = _read(connection, tables, state, related, policies)
    owner = partial(claim_successor, state)
    grouped, _ = subjects(stored, state.resolve, split_owner=owner, withdrawn=gone)
    keys = None if scope is None else {claim.key for claim in stored}
    known = stored_repeats(connection, tables, _ranked(policies), keys)
    context, context_before = _contexts(state, decisions, known, arrived)
    superseded = successors([*stored, *gone])
    gone_before = _without(gone, arrived.claims)
    before = successors([*_without(stored, arrived.claims), *gone_before])
    beside, beside_before = Beside(gone), Beside(gone_before)
    for subject, values in grouped.items():
        policy = policies.get(subject.field_id)
        if policy is None or not _in_scope(subject, scope):
            continue
        replay = partial(history, subject, policy=policy)
        stated = _without(values, arrived.claims)
        write(
            connection,
            replay(
                values,
                context=context,
                superseded=superseded,
                withdrawn=beside.of(values),
            ),
            tables,
            fact=_fact_key(subject, context),
            earlier=partial(
                replay,
                stated,
                context=context_before,
                superseded=before,
                withdrawn=beside_before.of(stated),
            ),
        )


def _read(
    connection: Connection,
    tables: Mapping[str, sa.Table],
    state: State,
    related: frozenset[str] | None,
    policies: Mapping[str, UpdatePolicy],
) -> tuple[Sequence[Claim], tuple[Decision, ...], tuple[WithdrawnClaim, ...]]:
    """The claims, decisions and withdrawn claims of the related objects, or of all."""
    if related is None:
        return (
            claims(connection, tables),
            applied(connection),
            withdrawals(connection, tables),
        )
    stored = related_claims(connection, tables, related, policies)
    refs = {claim.decision_ref for claim in stored if claim.decision_ref is not None}
    decisions = decisions_about(connection, tables, state, related, refs)
    return stored, decisions, withdrawals(connection, tables, stored)


def _with_repeated(
    connection: Connection,
    tables: Mapping[str, sa.Table],
    state: State,
    contracts: Sequence[Contract],
    touched: Collection[tuple[str, str]] | None,
    arrived: Arrived,
) -> Collection[tuple[str, str]] | None:
    """The touched facts and those that the new confirmations can change; none stands for all."""
    if touched is None or not arrived.confirmations:
        return touched
    ranked = _ranked(_policies(connection, contracts, None))
    return {*touched, *moved(connection, tables, state, ranked, arrived.confirmations)}


def _in_scope(subject: Subject, scope: Collection[tuple[str, str]] | None) -> bool:
    return scope is None or (subject.kn_id, subject.field_id) in scope


def _contexts(
    state: State, decisions: Sequence[Decision], known: Sequence[Repeat], arrived: Arrived
) -> tuple[Context, Context]:
    """What selection reads now, and what it read before the confirmations of the load arrived."""
    context = Context(
        ranks=RankTable.read(),
        reviews=accepted_reviews(decisions),
        resolve=state.resolve,
        positions=state.positions,
        observations=Observations.of(known),
    )
    earlier = Observations.of(item for item in known if item.key not in arrived.confirmations)
    return context, replace(context, observations=earlier)


def _scope(
    state: State, touched: Collection[tuple[str, str]] | None
) -> set[tuple[str, str]] | None:
    """The touched facts under their current KN IDs, or none when every fact is refreshed."""
    if touched is None:
        return None
    return {(kn_id, field) for item, field in touched for kn_id in state.resolve(item)}


def _without[T: Placed](values: Iterable[T], arrived: Collection[str]) -> list[T]:
    return [item for item in values if item.key not in arrived]


def _fact_key(subject: Subject, context: Context) -> str:
    conditions = json.loads(subject.conditions_json)
    return fact_key(subject.kn_id, subject.field_id, conditions, context.audience.name)


def _clear_histories(
    connection: Connection,
    tables: Mapping[str, sa.Table],
    policies: Mapping[str, UpdatePolicy],
    state: State,
    scope: Collection[tuple[str, str]] | None,
) -> None:
    """Delete the stored histories of the declared fields, or of the given facts and their family."""
    facts, items = tables["canonical_facts"], tables["review_items"]
    versions = sa.select(facts.c.fact_version_id)
    if scope is None:
        delete_versions(connection, tables, versions.where(facts.c.field_id.in_(policies)))
        delete_unanswered(connection, tables, items.c.field_id.in_(policies))
        return
    pairs = {(member, field) for key, field in scope for member in family(state, (key,))}
    for batch in batched(sorted(pairs), LOOKUP_BATCH):
        selected = versions.where(sa.tuple_(facts.c.kn_id, facts.c.field_id).in_(batch))
        delete_versions(connection, tables, connection.scalars(selected).all())
        opened = sa.tuple_(items.c.kn_id, items.c.field_id).in_(batch)
        delete_unanswered(connection, tables, opened)


def _ranked(policies: Mapping[str, UpdatePolicy]) -> set[str]:
    """The fields whose claims rank by their newest observation."""
    return {field_id for field_id, policy in policies.items() if newest_counts(policy)}


def _policies(
    connection: Connection,
    contracts: Sequence[Contract],
    touched: Collection[tuple[str, str]] | None,
) -> dict[str, UpdatePolicy]:
    """Declared update policies by field ID, limited to touched fields when given."""
    fields = None if touched is None else {field_id for _, field_id in touched}
    policies = {
        field.field_id: UpdatePolicy.model_validate(value)
        for contract in contracts
        for table in contract.tables
        for field in table.fields
        if (value := extensions(field).get("updatePolicy")) is not None
        and (fields is None or field.field_id in fields)
    }
    shared = classification_policy(contracts)
    if shared is not None:
        policies.update(dict.fromkeys(classification_fields(connection, fields), shared))
    return policies
