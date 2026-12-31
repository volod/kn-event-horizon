"""Applied decisions follow the rows that a withdrawal deletes and a later capture brings back."""

from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from itertools import batched
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection, ScalarResult

from kn.contracts.model import Contract
from kn.contracts.registry import registered_contracts
from kn.evidence.contract import evidence_contract
from kn.evidence.read import LOOKUP_BATCH
from kn.review.model import Decision, Target
from kn.review.queue_store import journals
from kn.review.store import DECISION_CONTRACT, DECISION_DATASET, decision_table, lock, replay
from kn.review.targets import ContractResolver


def forget(connection: Connection, is_deleted: Callable[[Target], bool]) -> None:
    """Take the decisions about deleted rows out of the database, and those about these decisions.

    A rebuild does not apply such a decision, because it does not find the row. The journal keeps it.
    Only an administrator can delete.
    """
    lock(connection)
    table = decision_table()
    waiting: set[str] = set()
    audits: dict[str, set[str]] = defaultdict(set)
    documents: ScalarResult[str] = connection.scalars(sa.select(table.c.event_json))
    for document in documents:
        event = Decision.model_validate_json(document)
        target = event.target
        if (target.contract_id, target.dataset) == (DECISION_CONTRACT, DECISION_DATASET):
            audits[str(target.key[0].value)].add(event.decision_id)
        elif is_deleted(target):
            waiting.add(event.decision_id)
    ended: set[str] = set()
    while waiting:
        ended |= waiting
        waiting = {audit for decision in waiting for audit in audits.get(decision, ())}
    for group in batched(sorted(ended), LOOKUP_BATCH):
        connection.execute(table.delete().where(table.c.decision_id.in_(group)))


def forget_evidence(connection: Connection, deleted: Mapping[str, Collection[str]]) -> None:
    """The same for rows of the evidence contract, by dataset. Each key is one column."""
    contract_id = evidence_contract().contract_id
    if any(deleted.values()):
        forget(
            connection,
            lambda target: (
                target.contract_id == contract_id
                and target.key[0].value in deleted.get(target.dataset, ())
            ),
        )


def reapply(connection: Connection, data_dir: Path, contracts: Sequence[Contract]) -> None:
    """Apply the journaled decisions about rows of the contracts that a load has just written."""
    known = {item.contract_id: item for item in (*registered_contracts(), *contracts)}
    resolver = ContractResolver.registered(tuple(known.values()))
    for contract in contracts:
        replay(connection, journals(data_dir), resolver, contract_id=contract.contract_id)
