"""A stored fact follows the repeats of a value like a projection of the whole history."""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from itertools import permutations
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import Contract, canonical
from kn.evidence import ranking
from kn.evidence.model import Claim
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Delivery, Statement
from kn.identity.tracking.writer import Receipt, track
from kn.review.facts import Arrived, refresh
from tests.evidence.selection_fixtures import DISTRIBUTOR, MAKER, MASS, POLICY, RANKS, T0, kg
from tests.identity.tracking_fixtures import delivery, link, link_existing
from tests.integration.test_review_refresh import _contract

HOUR = timedelta(hours=1)
ARRIVAL = T0 + timedelta(days=60)
OURS, OTHER = SourceKey(source=MAKER, key="1"), SourceKey(source=DISTRIBUTOR, key="2")
LATEST = {"mode": "latest_observed", "timeBasis": "observed"}
FIXED = {"mode": "fixed", "timeBasis": "observed"}
FACTS = ("canonical_facts", "selection_outcomes", "review_items")


def _declared(changes: dict[str, str]) -> Contract:
    """The fixture contract with another update policy."""
    contract = _contract()
    (table,) = contract.tables
    (field,) = table.fields
    extensions = canonical({"updatePolicy": {**POLICY, **changes}})
    changed = replace(field, extensions_json=extensions)
    return replace(contract, tables=(replace(table, fields=(changed,)),))


def _version(record: SourceKey, hour: int, mass: str, number: int) -> Delivery:
    said = Statement(field_id=MASS, value=kg(mass), original_value=mass, locator="/mass")
    return delivery(said, fetch=hour, record=record, version=str(number), ordering="version")


OUR_FIRST, OUR_REPEAT = _version(OURS, 9, "5", 1), _version(OURS, 11, "5", 2)
OTHER_VALUE = _version(OTHER, 10, "9", 1)


@pytest.fixture
def load(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Callable[[Delivery, int, Contract], Receipt]:
    """Track a delivery and refresh its facts like the loader does."""
    monkeypatch.setattr(ranking.RankTable, "read", classmethod(lambda _cls: RANKS))
    journal = Journal(tmp_path)
    link_existing(journal, OTHER, link(journal, OURS))

    def run(item: Delivery, index: int, contract: Contract) -> Receipt:
        at = ARRIVAL + index * HOUR
        receipt = track(seeded_connection, journal, item, actor="fixture", clock=lambda: at)
        added = [row for row in receipt.rows if isinstance(row, Claim)]
        refresh(
            seeded_connection,
            journal,
            (contract,),
            touched={(row.kn_id, row.field_id) for row in added},
            arrived=Arrived(frozenset(row.key for row in added), receipt.confirmed),
        )
        return receipt

    return run


def _rows(connection: Connection) -> dict[str, list[dict[str, Any]]]:
    result = {}
    for name in FACTS:
        table = evidence_tables()[name]
        query = sa.select(table).order_by(*table.primary_key.columns)
        result[name] = [dict(row) for row in connection.execute(query).mappings()]
    return result


@pytest.mark.parametrize(
    ("changes", "wins"), [(LATEST, "5"), (FIXED, "5")], ids=["latest", "fixed"]
)
@pytest.mark.parametrize("order", tuple(permutations((OUR_FIRST, OUR_REPEAT, OTHER_VALUE))))
def test_each_load_leaves_the_facts_of_the_whole_history(
    seeded_connection: Connection,
    tmp_path: Path,
    load: Callable[[Delivery, int, Contract], Receipt],
    order: tuple[Delivery, ...],
    changes: dict[str, str],
    wins: str,
) -> None:
    contract = _declared(changes)
    for index, item in enumerate(order):
        load(item, index, contract)
        stored = _rows(seeded_connection)
        refresh(seeded_connection, Journal(tmp_path), (contract,), replace_history=True)
        assert _rows(seeded_connection) == stored
    (fact,) = (row for row in stored["canonical_facts"] if row["knowledge_to"] is None)
    claims = evidence_tables()["claims"]
    query = sa.select(claims.c.original_value).where(claims.c.claim_key == fact["claim_key"])
    assert seeded_connection.scalar(query) == wins
