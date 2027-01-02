"""What an import takes for an echo or a moved observation after an identity change."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest

from kn.identity.model import Merge, Mint, SourceKey
from kn.identity.state import State, replay
from kn.interchange.inventree.imports.batch import Item
from kn.interchange.inventree.imports.echo import Echoes
from kn.interchange.inventree.imports.identify import Resolved
from kn.interchange.inventree.imports.places import Places
from kn.interchange.ledger.model import Binding
from kn.interchange.load import load
from kn.interchange.sync.sent import Sent
from tests.interchange.inventree.import_support import INSTANCE
from tests.interchange.inventree.snapshot_edits import ROOT
from tests.interchange.inventree.test_binding_moves import _chain
from tests.interchange.ledger_fixture import claim, kn

AT = datetime(2026, 12, 17, 20, tzinfo=UTC)
OFFER, OTHER = kn("b1"), kn("b2")
# The position of the merge in the identity journal. An import right before it ends there.
MERGED_AT = 3
BREAK, PART = "supplier_price_break", "supplier_part"


def _state() -> State:
    """Two offers, and then the first one is merged into the second."""
    minted = [
        Mint(
            kn_id=kn_id,
            entity_class="core.supplier_offer",
            anchor=SourceKey(source="fixture:x", key=kn_id),
        )
        for kn_id in (OFFER, OTHER)
    ]
    return replay(_chain((*minted, Merge(kn_id=OFFER, survivor=OTHER))))


def _binding(resource: str, key: str, kn_id: str, series: str = "") -> Binding:
    return Binding(
        INSTANCE,
        resource,
        "core.price_observation" if series else "core.supplier_offer",
        key,
        kn_id,
        "1",
        AT,
        "active",
        "none",
        None,
        None,
        "owner_private",
        claim("a1"),
        series,
    )


def _is_moved(places: Places, subject: str, kn_id: str) -> bool:
    item = cast(Item, SimpleNamespace(resource=BREAK, key="1", native={"part": subject}))
    record = SourceKey(source="fixture:x", key=f"{PART}:{subject}")
    found = Resolved(kn_id, "core.supplier_offer", record, cast(Any, None))
    return places.is_moved(item, found)


@pytest.mark.parametrize(("before", "expected"), [(None, False), (MERGED_AT, True)])
def test_only_a_merge_before_the_import_joins_two_objects(
    before: int | None, expected: bool
) -> None:
    """A rebuild repeats an old import when the journal already has the merge."""
    state = _state()
    bindings = {(BREAK, "1"): [_binding(BREAK, "1", OFFER, "price.first")]}
    assert _is_moved(Places(bindings, state, before), "2", OTHER) == expected
    field_id = "offer.supplier"
    writes = {(PART, "7", field_id): (Sent(OFFER, AT, True),)}
    echoes = Echoes(writes, load(ROOT), state, before)
    assert echoes.is_written(PART, "7", field_id, OTHER, None) != expected


def test_an_inventree_object_that_stands_for_another_kn_object_moves_nothing() -> None:
    """A review gave supplier part 1 to another offer after KN wrote its price."""
    later = AT + timedelta(days=1)
    first = replace(_binding(PART, "1", OFFER), status="closed", ended_at=later)
    second = replace(_binding(PART, "1", OTHER), binding_version="2", bound_at=later)
    bindings = {
        (BREAK, "1"): [_binding(BREAK, "1", OFFER, "price.first")],
        (PART, "1"): [first, second],
    }
    places = Places(bindings, _state(), MERGED_AT)
    assert not _is_moved(places, "1", OTHER)
    assert _is_moved(places, "2", OTHER)
