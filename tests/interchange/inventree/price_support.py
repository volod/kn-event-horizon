"""A price break that KN wrote, and the prices that KN then knows from the instance."""

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa

from kn.interchange.inventree.export.current import read_known
from tests.interchange.inventree.detail_support import Runner
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    ProfileFile,
    current_ledger,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import bind, write

BREAK = "supplier_price_break"
PRICE, QUANTITY, CURRENCY = "price.unit_price", "price.quantity", "price.currency"
KN_PRICE: dict[str, Any] = {PRICE: "0.1", QUANTITY: "1", CURRENCY: "USD"}
# The second price break of the offer, which its owner entered.
OTHER = ["0.02", "100", "USD"]


def bound_to(profile: ProfileFile, resource: str, key: str) -> str:
    """The KN ID of an object of the instance."""
    rows = current_ledger(profile).bindings
    return next(
        str(row.kn_id)
        for row in rows
        if (row.resource, row.counterpart_key, row.ended_at) == (resource, key, None)
    )


def written_price(profile: ProfileFile, site: InstanceSite, imported: Runner) -> tuple[str, Any]:
    """KN has written the first price break, and no import has read it yet. Returns the KN ID of its
    offer and the price break."""
    price = site.one(BREAK, 1)
    site.delete(BREAK, 1)
    imported()
    offer = bound_to(profile, "supplier_part", "1")
    binding = bind(profile, BREAK, "core.price_observation", "1", offer, series="price.first")
    for field_id, value in KN_PRICE.items():
        write(profile, binding, field_id, value, datetime.now(UTC))
    site.objects[BREAK].insert(0, price)
    return offer, price


def prices(engine: sa.Engine, profile: ProfileFile, offer: str) -> dict[str, list[Any]]:
    """The price, the quantity and the currency of each observation of the offer, by its source."""
    known = read_known(engine, profile.data_dir, INSTANCE, "internal", SOURCE)
    found: dict[str, list[Any]] = defaultdict(list)
    for entry in known.snapshot.observations:
        held = {item.field_id: item for item in entry.readings if item.has_value}
        if entry.subject_kn_id == offer and held.keys() & KN_PRICE.keys():
            assert held.keys() >= KN_PRICE.keys(), "a price without a part of it"
            found[str(held[PRICE].source_id)].append([str(held[name].value) for name in KN_PRICE])
    return {source: sorted(values) for source, values in found.items()}
