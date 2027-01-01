"""An owner changes one part of a price break that KN wrote, and KN gets the whole price."""

from decimal import Decimal

import pytest
import sqlalchemy as sa

from kn.evidence.values import NumberValue
from tests.interchange.inventree.detail_support import Runner, adds_nothing, repeats
from tests.interchange.inventree.import_support import SOURCE, VENDOR, ProfileFile, run
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import bind, text, vendor
from tests.interchange.inventree.price_support import (
    BREAK,
    CURRENCY,
    OTHER,
    PRICE,
    QUANTITY,
    prices,
    written_price,
)


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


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
    offer, price = written_price(instance_profile, instance_site, imported)
    imported()
    assert prices(import_engine, instance_profile, offer) == {SOURCE: [OTHER]}, "no claim"
    kept, price[native] = price[native], edited
    skipped = imported()["exchange"]["skipped"]
    assert skipped == ({} if expected else {"value_invalid": 1})
    shown = [OTHER, expected] if expected else [OTHER]
    assert prices(import_engine, instance_profile, offer) == {SOURCE: shown}
    repeats(instance_profile, imported)
    price[native] = kept
    imported()
    assert prices(import_engine, instance_profile, offer) == {SOURCE: [OTHER]}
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
    assert written_price(instance_profile, instance_site, imported)[0] == offer
    price = instance_site.one(BREAK, 1)
    for value, expected in (
        (0.2, {SOURCE: [OTHER, ["0.2", "1", "USD"]]}),
        (0.1, {SOURCE: [OTHER], VENDOR: [["0.1", "1", "USD"]]}),
    ):
        price["price"] = value
        imported()
        assert prices(import_engine, instance_profile, offer) == expected
