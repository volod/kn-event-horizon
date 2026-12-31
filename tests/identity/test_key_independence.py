"""The current record version and its claims do not depend on fetch IDs or event IDs.

The expected outcomes are literal: they are the key-independent baseline of record 0138.
"""

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from kn.identity.tracking.changes import prepare
from kn.identity.tracking.delivery import Delivery, Statement
from tests.every_case import every_case
from tests.identity.tracking_fixtures import (
    PACKAGE,
    PRICE,
    T0,
    MemoryClaims,
    delivery,
    documents,
    linked_journal,
    package,
    price,
    track,
)
from tests.key_schemes import SCHEMES, archive_id, keys_from

NOON = T0 + timedelta(hours=4)


def fetched(scheme: str, name: str, *statements: Statement, **changes: Any) -> Delivery:
    fetch = archive_id(scheme, name)
    data = {"fetch_id": fetch, "archive_record_id": fetch, "fetched_at": NOON, **changes}
    return delivery(*statements, fetch=1, **data)


@every_case("scheme", SCHEMES)
def test_simultaneous_unversioned_fetches_follow_journal_order(scheme: str, tmp_path: Path) -> None:
    with keys_from(scheme):
        journal, _ = linked_journal(tmp_path)
        claims = MemoryClaims()
        sequence = [
            fetched(scheme, name, price(amount))
            for name, amount in (("a", "1.10"), ("b", "1.20"), ("c", "1.10"), ("d", "1.30"))
        ]
        outcomes = [track(journal, claims, item)[0].outcome for item in sequence]
        assert outcomes == ["current"] * len(sequence)
        assert _chain(claims) == ["1.10", "1.20", "1.10", "1.30"]
        # A sighting confirms the version that is current in journal order.
        again = fetched(scheme, "e", price("1.30"))
        assert track(journal, claims, again)[0].outcome == "seen"
        assert len(claims.confirmations) == 1
        # Retried or rebuilt deliveries give the same versions and claims in any order.
        count = len(journal.read())
        restored = MemoryClaims()
        for item in (*sequence, again):
            track(journal, restored, item)
        assert len(journal.read()) == count
        assert restored.claims.keys() == claims.claims.keys()
        assert restored.confirmations.keys() == claims.confirmations.keys()
        assert track(journal, claims, sequence[1])[1] == ()


@every_case("scheme", SCHEMES)
def test_an_interrupted_simultaneous_fetch_is_finished(scheme: str, tmp_path: Path) -> None:
    with keys_from(scheme):
        journal, _ = linked_journal(tmp_path)
        claims = MemoryClaims()
        track(journal, claims, fetched(scheme, "a", price("1.10")))
        item = fetched(scheme, "b", price("1.20"))
        with journal.locked() as locked:
            _, events = prepare(locked, item, actor="engine:fixture")
            locked.append_batch(events[:1])
        tracked, rows, _ = track(journal, claims, item)
        assert tracked.outcome == "current" and len(rows) == 1
        assert _chain(claims) == ["1.10", "1.20"]


@every_case("scheme", SCHEMES)
def test_source_versions_at_one_time_keep_their_declared_order(scheme: str, tmp_path: Path) -> None:
    with keys_from(scheme):
        updated = {"ordering": "updated", "source_updated_at": T0}
        for arrival in (("r1", "r2"), ("r2", "r1")):
            journal, _ = linked_journal(tmp_path / "-".join(arrival))
            claims = MemoryClaims()
            for version in arrival:
                amount = {"r1": "1.10", "r2": "1.20"}[version]
                item = fetched(scheme, version, price(amount), version=version, **updated)
                track(journal, claims, item)
            assert claims.current()[PRICE].original_value == "1.20"
        # A version the source stated ranks above a capture it left unversioned.
        track(journal, claims, fetched(scheme, "x", price("1.90"), **updated))
        assert claims.current()[PRICE].original_value == "1.20"


@every_case("scheme", SCHEMES)
def test_set_members_and_scalars_compare_the_same_way(scheme: str, tmp_path: Path) -> None:
    with keys_from(scheme):
        journal, _ = linked_journal(tmp_path)
        claims = MemoryClaims()
        first = fetched(scheme, "a", package("SOT-23"), sets=(documents("a", "b", "c"),))
        second = fetched(scheme, "b", package("SOT-89"), sets=(documents("c", "d"),))
        track(journal, claims, first)
        tracked, _, _ = track(journal, claims, second)
        texts = {
            getattr(item.value, "text", None)
            for key, item in claims.claims.items()
            if key not in {each.supersedes for each in claims.claims.values()}
        }
        assert texts == {None, "SOT-89", "c", "d"}
        kinds = sorted(item.change for item in tracked.changes)
        assert kinds == ["added", "changed", "removed", "removed", "unchanged"]
        assert claims.current()[PACKAGE].change_kind == "changed"


@every_case("scheme", SCHEMES)
def test_two_stored_claims_for_one_field_are_refused(scheme: str, tmp_path: Path) -> None:
    with keys_from(scheme):
        journal, _ = linked_journal(tmp_path)
        claims = MemoryClaims()
        track(journal, claims, fetched(scheme, "a", price("1.10")))
        (stored,) = claims.claims.values()
        twin = stored.model_copy(update={"original_value": "1.11"})
        claims.store((twin,))
        count = len(journal.read())
        with pytest.raises(ValueError, match=f"several claims for {PRICE}"):
            track(journal, claims, fetched(scheme, "b", price("1.20")))
        assert len(journal.read()) == count


def _chain(claims: MemoryClaims) -> list[str | None]:
    """Original prices from the first claim along its successors."""
    following = {item.supersedes: item for item in claims.claims.values()}
    chain, item = [], following.get(None)
    while item is not None:
        chain.append(item.original_value)
        item = following.get(item.key)
    return chain
