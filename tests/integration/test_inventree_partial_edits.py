"""An owner changes one part of a price break that KN wrote, and KN gets the whole price."""

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
import sqlalchemy as sa

from kn.evidence.values import NumberValue
from kn.interchange.inventree.export.current import read_known
from tests.interchange.inventree.detail_support import Runner, adds_nothing, repeats
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    VENDOR,
    ProfileFile,
    current_ledger,
    run,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import bind, text, vendor, write

BREAK = "supplier_price_break"
PRICE, QUANTITY, CURRENCY = "price.unit_price", "price.quantity", "price.currency"
KN_PRICE: dict[str, Any] = {PRICE: "0.1", QUANTITY: "1", CURRENCY: "USD"}
# The second price break of the offer, which its owner entered.
OTHER = ["0.02", "100", "USD"]


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


def _written(profile: ProfileFile, site: InstanceSite, imported: Runner) -> tuple[str, Any]:
    """KN has written the first price break, and no import has read it yet. Returns the KN ID of its
    offer and the price break."""
    price = site.one(BREAK, 1)
    site.delete(BREAK, 1)
    imported()
    rows = current_ledger(profile).bindings
    offer = next(
        str(row.kn_id)
        for row in rows
        if (row.resource, row.counterpart_key) == ("supplier_part", "1")
    )
    binding = bind(profile, BREAK, "core.price_observation", "1", offer, series="price.first")
    for field_id, value in KN_PRICE.items():
        write(profile, binding, field_id, value, datetime.now(UTC))
    site.objects[BREAK].insert(0, price)
    return offer, price


def _prices(engine: sa.Engine, profile: ProfileFile, offer: str) -> dict[str, list[Any]]:
    """The price, the quantity and the currency of each observation of the offer, by its source."""
    known = read_known(engine, profile.data_dir, INSTANCE, "internal", SOURCE)
    found: dict[str, list[Any]] = defaultdict(list)
    for entry in known.snapshot.observations:
        held = {item.field_id: item for item in entry.readings if item.has_value}
        if entry.subject_kn_id == offer and held.keys() & KN_PRICE.keys():
            assert held.keys() >= KN_PRICE.keys(), "a price without a part of it"
            found[str(held[PRICE].source_id)].append([str(held[name].value) for name in KN_PRICE])
    return {source: sorted(values) for source, values in found.items()}


@pytest.mark.parametrize(
    ("native", "edited", "expected"),
    [
        ("quantity", 77.0, ["0.1", "77", "USD"]),
        ("price_currency", "EUR", ["0.1", "1", "EUR"]),
        ("price", 0.2, ["0.2", "1", "USD"]),
        # KN counts whole pieces. The report names such a price, and nothing of it is a claim.
        ("quantity", 2.5, None),
    ],
)
def test_a_changed_part_gives_the_whole_price_until_it_is_set_back(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
    native: str,
    edited: object,
    expected: list[str] | None,
) -> None:
    offer, price = _written(instance_profile, instance_site, imported)
    imported()
    assert _prices(import_engine, instance_profile, offer) == {SOURCE: [OTHER]}, "no claim"
    kept, price[native] = price[native], edited
    skipped = imported()["exchange"]["skipped"]
    assert skipped == ({} if expected else {"value_invalid": 1})
    shown = [OTHER, expected] if expected else [OTHER]
    assert _prices(import_engine, instance_profile, offer) == {SOURCE: shown}
    repeats(instance_profile, imported)
    price[native] = kept
    imported()
    assert _prices(import_engine, instance_profile, offer) == {SOURCE: [OTHER]}
    adds_nothing(import_engine, instance_profile, imported)


def test_a_price_that_is_set_back_leaves_the_same_price_of_a_vendor(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    """Both state the same conditions, so they are one observation, and the newer one stands for it."""
    offer = vendor(
        import_engine,
        instance_profile,
        "core.supplier_offer",
        "offer",
        {"offer.sku": text("SSX-0001")},
        {
            PRICE: NumberValue(number=Decimal("0.1")),
            QUANTITY: NumberValue(number=Decimal(1)),
            CURRENCY: text("USD"),
        },
        {CURRENCY: "USD", "price.customer_class": "account", QUANTITY: "1"},
    )
    bind(instance_profile, "supplier_part", "core.supplier_offer", "1", offer)
    assert _written(instance_profile, instance_site, imported)[0] == offer
    price = instance_site.one(BREAK, 1)
    for value, expected in (
        (0.2, {SOURCE: [OTHER, ["0.2", "1", "USD"]]}),
        (0.1, {SOURCE: [OTHER], VENDOR: [["0.1", "1", "USD"]]}),
    ):
        price["price"] = value
        imported()
        assert _prices(import_engine, instance_profile, offer) == expected
