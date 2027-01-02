"""A plan names each value of KN that stays in InvenTree after KN has lost its own."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from kn.interchange.export.model import Snapshot
from kn.interchange.inventree.export.model import OUTDATED
from tests.interchange.inventree.test_gone_observations import (
    BREAK,
    BREAKS,
    PARAMETER,
    PARAMETERS,
    _known_here,
)
from tests.interchange.inventree.test_parameter_details import QUALIFIER, _observed
from tests.interchange.inventree.test_stale_edits import (
    COMPANIES,
    WEBSITE,
    Owner,
    _company,
    _kn,
    owner,
)

__all__ = ["owner"]
ENDPOINTS = {BREAK: BREAKS, PARAMETER: PARAMETERS, "company": COMPANIES}
PRICE_FIELDS = "price.currency, price.quantity, price.unit_price"
SITE = "https://a.example"


def _without(snapshot: Snapshot, class_id: str) -> Snapshot:
    kept = tuple(item for item in snapshot.observations if item.class_id != class_id)
    return replace(snapshot, observations=kept)


def _emptied(snapshot: Snapshot) -> Snapshot:
    """The source of the price states every part of it empty."""
    return replace(
        snapshot,
        observations=tuple(
            replace(
                item,
                readings=tuple(
                    replace(entry, value=None, has_value=False, change="emptied")
                    for entry in item.readings
                ),
            )
            if item.class_id == "core.price_observation"
            else item
            for item in snapshot.observations
        ),
    )


FULL = _known_here()
DETAIL = replace(
    FULL,
    observations=(*_without(FULL, "core.parameter_observation").observations, _observed({}, "5")),
)
NAMED = _kn(_company(name="A", website=SITE))


def _edit_price(owner: Owner) -> None:
    owner.row(BREAKS)["price"] = "9.99"
    owner.row(BREAKS)["quantity"] = "3"
    owner.row(BREAKS)["price_currency"] = "EUR"


def _delete_price(owner: Owner) -> None:
    owner.site.delete(BREAKS, owner.row(BREAKS)["pk"])


def _clear_details(owner: Owner) -> None:
    owner.site.metadata["parameter", owner.row(PARAMETERS)["pk"]]["fields"] = {}


def _clear_website(owner: Owner) -> None:
    owner.row()["website"] = ""


@pytest.mark.parametrize(
    ("before", "after", "resource", "fields", "settled"),
    [
        pytest.param(
            FULL,
            _without(FULL, "core.price_observation"),
            BREAK,
            PRICE_FIELDS,
            _delete_price,
            id="price",
        ),
        pytest.param(FULL, _emptied(FULL), BREAK, PRICE_FIELDS, _edit_price, id="emptied-price"),
        pytest.param(
            FULL,
            DETAIL,
            PARAMETER,
            f"parameter.conditions, parameter.max, parameter.normalized_unit, {QUALIFIER}",
            _clear_details,
            id="details",
        ),
        pytest.param(
            NAMED, _kn(_company(name="A")), "company", WEBSITE, _clear_website, id="object-field"
        ),
    ],
)
def test_a_value_that_kn_lost_is_named_until_the_owner_settles_it(
    owner: Owner,
    before: Snapshot,
    after: Snapshot,
    resource: str,
    fields: str,
    settled: Callable[[Owner], None],
) -> None:
    owner.apply(owner.plan(before))
    assert owner.plan(before).blocked == ()
    plan = owner.plan(after)
    key = owner.row(ENDPOINTS[resource])["pk"]
    assert [(item.resource, item.reason) for item in plan.blocked] == [
        (resource, f"{OUTDATED}{fields} (key {key})")
    ]
    assert (plan.objects, plan.conflicts) == ((), ())
    settled(owner)
    assert owner.plan(after).blocked == ()
