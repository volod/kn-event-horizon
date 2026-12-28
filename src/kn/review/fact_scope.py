"""The claims, withdrawals and decisions that a fact refresh of some objects reads."""

from collections.abc import Collection, Iterable, Mapping
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.evidence.availability import TOMBSTONED, ClaimEvidenceStatus
from kn.evidence.model import Claim
from kn.evidence.read import lookup
from kn.identity.state import State
from kn.review.model import Decision
from kn.review.store import decision_table

type Tables = Mapping[str, sa.Table]


def applied(connection: Connection) -> tuple[Decision, ...]:
    table = decision_table()
    documents: sa.ScalarResult[str] = connection.scalars(sa.select(table.c.event_json))
    return tuple(Decision.model_validate_json(document) for document in documents)


def family(state: State, kn_ids: Iterable[str]) -> frozenset[str]:
    """The current successors of the objects and every object that redirects to one of them."""
    terminals = {terminal for kn_id in kn_ids for terminal in state.resolve(kn_id)}
    return frozenset(terminals.union(*(state.redirect_sources.get(key, ()) for key in terminals)))


def decisions_about(
    connection: Connection, tables: Tables, state: State, kn_ids: Collection[str], refs: set[str]
) -> tuple[Decision, ...]:
    """The decisions about review items of a family, and those that its claims cite.

    A split successor also reads the items of its siblings, which can name a claim that it holds.
    """
    items, reviews, decisions = tables["review_items"], tables["review_decisions"], decision_table()
    related = family(state, kn_ids)
    opened = {row["item_id"] for row in lookup(connection, items, items.c.kn_id, related)}
    answers = lookup(connection, reviews, reviews.c.item_id, opened)
    cited = refs | {row["human_verification_decision_id"] for row in answers} - {None}
    targets = {
        row["target_id"] for row in lookup(connection, decisions, decisions.c.decision_id, cited)
    }
    rows = lookup(connection, decisions, decisions.c.target_id, targets)
    return tuple(Decision.model_validate_json(row["event_json"]) for row in rows)


def withdrawn(
    connection: Connection, tables: Tables, claims: Iterable[Claim] | None = None
) -> dict[str, datetime]:
    """When the evidence of a claim was withdrawn, for the given claims or for all."""
    status = tables[ClaimEvidenceStatus.TABLE]
    removed = status.c.status == TOMBSTONED
    if claims is None:
        rows: Iterable[RowMapping] = connection.execute(sa.select(status).where(removed)).mappings()
    else:
        keys = {claim.key for claim in claims}
        rows = lookup(connection, status, status.c.claim_key, keys, removed)
    return {str(row["claim_key"]): row["tombstoned_at"] for row in rows}
