"""A plan names the claim of this instance behind each value of its objects."""

from dataclasses import replace

from kn.evidence.ranking import Audience
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.build import Remote
from kn.interchange.inventree.export.model import OWNER_EDIT
from kn.interchange.inventree.export.profile import ExportProfile
from tests.interchange.builders import provenance
from tests.interchange.inventree.test_write_export import (
    _AS_OF,
    NAME,
    _binding,
    _offer_snapshot,
    _plan,
)
from tests.interchange.ledger_fixture import kn
from tests.sample_keys import sample_key

PROFILE = ExportProfile(profile_id="supply", create_parts=True)
PERMITTED = Audience(name="shared", rights=frozenset({"permitted"}))
PRICES = {"price.quantity": 1, "price.unit_price": "0.42", "price.currency": "USD"}


def _key(field_id: str) -> str:
    return sample_key("claim", field_id)


def _reading(field_id: str, value: object, rights: str = "permitted") -> Reading:
    """A value of an imported package cites the claim of its producer."""
    cited = provenance()
    assert cited["claim_key"] != _key(field_id)
    return Reading(
        field_id, "added", value, True, provenance=cited, rights=rights, claim_key=_key(field_id)
    )


def test_each_carrier_of_a_value_names_its_own_claim() -> None:
    native, metadata, parameter = NAME, "part.description_long", "compliance.lead_free"
    snapshot = _offer_snapshot(tuple(_reading(name, value) for name, value in PRICES.items()))
    company, part, offer = snapshot.objects
    held = (
        *part.readings,
        _reading(metadata, "A long text"),
        _reading(parameter, True),
        _reading("part.description_short", "Hidden", "restricted"),
    )
    objects = (
        replace(company, readings=(_reading(native, "Seller"),)),
        replace(part, readings=held),
        offer,
    )
    plan = _plan(replace(snapshot, objects=objects), PROFILE, audience=PERMITTED)
    sent = {item.field_id for change in plan.objects for item in change.fields}
    assert {native, metadata, "parameter.raw_value", *PRICES} <= sent
    assert plan.claims == tuple(sorted(map(_key, (native, metadata, parameter, *PRICES))))


def test_a_conflict_names_the_claim_of_the_value_that_it_shows() -> None:
    company = ObjectSnapshot(
        kn("b1"), "core.organization", "active", readings=(_reading(NAME, "KN Export"),)
    )
    plan = _plan(
        Snapshot(_AS_OF, (company,)),
        bindings=(_binding("company", "core.organization", kn("b1"), "9"),),
        remotes=(Remote("company", "9", {NAME: "Owner Edit"}),),
        last_writes={("company", "9", NAME): "KN Export"},
    )
    assert (plan.objects, [item.reason for item in plan.conflicts]) == ((), [OWNER_EDIT])
    assert plan.claims == (_key(NAME),)
