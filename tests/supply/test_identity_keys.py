"""Supply identity keys: the match profiles resolve what the contract's unique keys allow.

A manufacturer part is its legal manufacturer plus its exact MPN, stored and indexed as the mpn-v1
normalized MPN. A supplier offer is its supplier plus its SKU. A record that shares such a key
with a known object is never minted as a second object, because the projection row of that second
object would collide with the first under the contract's unique index.
"""

from typing import Any

import pytest

from kn.contracts.physical import extensions
from kn.identity.matching.resolve import resolve
from kn.identity.profiles import Profile
from kn.supply.contract import supply_contract
from tests.identity.test_matching import calibrated, observation, profile, registry

MAKER = "kn:019b76da-a800-7000-8000-0000000000b1"
SUPPLIER = "kn:019b76da-a800-7000-8000-0000000000c1"
VARIANT, OTHER_VARIANT = (f"kn:019b76da-a800-7000-8000-0000000000d{n}" for n in (1, 2))
PART_KEY = {"part.manufacturer": MAKER, "part.mpn": "LM358DR"}
OFFER_KEY = {"offer.supplier": SUPPLIER, "offer.sku": "296-1395-1-ND", "offer.variant": VARIANT}


def _decision(config: Profile, known: dict[str, str], incoming: dict[str, str]) -> str:
    match = resolve(registry(config, [{"attributes": known}]), config, observation(incoming))
    return match.decision


@pytest.mark.parametrize("variant", ["lm358dr", " LM358DR ", "Lm358dR", "\uff2c\uff2d358DR"])
def test_an_mpn_that_differs_only_in_case_or_blanks_is_the_same_part(variant: str) -> None:
    incoming = {**PART_KEY, "part.mpn": variant}
    uncalibrated = profile("core.manufacturer_part")
    assert _decision(uncalibrated, PART_KEY, incoming) == "review"
    assert _decision(calibrated(uncalibrated), PART_KEY, incoming) == "link"


@pytest.mark.parametrize("variant", ["LM358-DR", "LM358 DR", "LM358.DR"])
def test_an_mpn_that_differs_in_punctuation_is_another_part(variant: str) -> None:
    config = calibrated(profile("core.manufacturer_part"))
    assert _decision(config, PART_KEY, {**PART_KEY, "part.mpn": variant}) == "mint"


def test_a_packaging_suffix_joins_the_base_part_only_when_the_mapping_separates_it() -> None:
    config = calibrated(profile("core.manufacturer_part"))
    base = {"part.manufacturer": MAKER, "part.mpn": "LM358D"}
    # The full orderable MPN is its own exact MPN: no normalizer guesses a vendor's suffix grammar.
    assert _decision(config, base, {**base, "part.mpn": "LM358DR"}) == "mint"
    # A source mapping that states the base MPN and the suffix reaches the base part.
    assert _decision(config, base, {**base, "part.packaging_suffix": "R"}) == "link"


def test_a_supplier_sku_that_names_another_variant_is_reviewed_never_minted() -> None:
    uncalibrated = profile("core.supplier_offer")
    moved = {**OFFER_KEY, "offer.variant": OTHER_VARIANT}
    assert _decision(uncalibrated, OFFER_KEY, moved) == "review"
    assert _decision(calibrated(uncalibrated), OFFER_KEY, moved) == "review"


def test_a_supplier_sku_without_its_variant_reaches_the_known_offer() -> None:
    config = calibrated(profile("core.supplier_offer"))
    incoming = {key: value for key, value in OFFER_KEY.items() if key != "offer.variant"}
    assert _decision(config, OFFER_KEY, incoming) == "link"
    other_sku = {**OFFER_KEY, "offer.sku": "296-1395-2-ND"}
    assert _decision(config, OFFER_KEY, other_sku) == "mint"


def _identity_tables() -> list[tuple[str, dict[str, Any]]]:
    return [
        (table.name, identity)
        for table in supply_contract().tables
        if isinstance(identity := extensions(table).get("identity"), dict)
    ]


@pytest.mark.parametrize(("table", "identity"), _identity_tables())
def test_the_contract_declares_the_attributes_of_its_match_profile(
    table: str, identity: dict[str, Any]
) -> None:
    entity = extensions(next(item for item in supply_contract().tables if item.name == table))
    config = profile(str(entity["entityClass"]))
    assert identity["matchProfile"] == config.profile_id
    declared = {item["fieldId"]: item for item in identity["attributes"]}
    assert set(declared) <= {item.field_id for item in config.attributes}
    for item in config.attributes:
        if item.field_id in declared:
            assert declared[item.field_id] == {
                "fieldId": item.field_id,
                "normalizer": item.normalizer,
                "comparator": item.comparator,
                "authority": item.authority,
            }


# Contract columns that store a normalized form of a profile attribute.
DERIVED = {"part.mpn_normalized": "part.mpn"}


@pytest.mark.parametrize(("table", "identity"), _identity_tables())
def test_every_unique_key_of_an_identity_table_is_a_blocking_key(
    table: str, identity: dict[str, Any]
) -> None:
    found = next(item for item in supply_contract().tables if item.name == table)
    config = profile(str(extensions(found)["entityClass"]))
    field_ids = {field.name: DERIVED.get(field.field_id, field.field_id) for field in found.fields}
    unique = [index for index in extensions(found).get("index", []) if index.get("unique")]
    blocking = {frozenset(key) for key in config.blocking_keys}
    for index in unique:
        assert frozenset(field_ids[name] for name in index["fields"]) in blocking, index["name"]
    assert identity["matchProfile"] == config.profile_id
