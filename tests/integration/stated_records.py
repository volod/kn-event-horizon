"""Records in the wire form of interchange, for a source or a package that states them."""

from typing import Any

from kn.interchange.model import CONTRACT_VERSION, InterchangeContract
from tests.interchange.builders import OFFER, ORG, OTHER_PART, PART, _object, attribute
from tests.interchange.supply_package import FETCHED
from tests.sample_keys import sample_key

PRICE = "0.42"
LATER = "1.25"
THIRD_PART = "kn:019b76da-a800-7000-8000-0000000000a7"
FOURTH_PART = "kn:019b76da-a800-7000-8000-0000000000a8"
LATER_FETCH = "2026-02-15T12:00:00Z"


def records(contract: InterchangeContract) -> tuple[dict[str, Any], ...]:
    return (
        organization(contract),
        part(contract, PART, "LM358DR"),
        part(contract, OTHER_PART, "LM358PWR"),
        part(contract, THIRD_PART, "LM358BIDR"),
        part(contract, FOURTH_PART, "LM2904DR"),
        offer(contract),
        price(1, PRICE),
        price(100, LATER),
        stock(),
        lead(),
        parameter(),
        # Two of one time and one of another: each is a relation of its own.
        substitute(OTHER_PART, "drop_in", "manufacturer"),
        substitute(THIRD_PART, "upgrade", "distributor"),
        substitute(FOURTH_PART, "cross_reference", "analyst", at=LATER_FETCH),
    )


def organization(contract: InterchangeContract) -> dict[str, Any]:
    _schema, document = _object(
        contract,
        "core.organization",
        ORG,
        [
            attribute(contract, "core.organization", "organization.tax_id", "EX123"),
            attribute(contract, "core.organization", "organization.country", "FI"),
        ],
        [stated("organization.name", "Example Instruments")],
    )
    return document


def part(contract: InterchangeContract, kn_id: str, mpn: str) -> dict[str, Any]:
    _schema, document = _object(
        contract,
        "core.manufacturer_part",
        kn_id,
        [
            attribute(contract, "core.manufacturer_part", "part.manufacturer", ORG),
            attribute(contract, "core.manufacturer_part", "part.mpn", mpn),
        ],
        [stated("part.mpn", mpn)],
    )
    return document


def offer(contract: InterchangeContract) -> dict[str, Any]:
    _schema, document = _object(
        contract,
        "core.supplier_offer",
        OFFER,
        [
            attribute(contract, "core.supplier_offer", "offer.supplier", ORG),
            attribute(contract, "core.supplier_offer", "offer.sku", "296-1395-1-ND"),
        ],
        [stated("offer.sku", "296-1395-1-ND")],
    )
    return document


def price(quantity: int, amount: str) -> dict[str, Any]:
    conditions = {"break_qty": quantity}
    return observation(
        "core.price_observation",
        OFFER,
        "core.supplier_offer",
        [
            stated("price.quantity", quantity, conditions=conditions),
            stated("price.unit_price", amount, conditions=conditions),
            stated("price.currency", "USD", conditions=conditions),
            stated("price.customer_class", "list", conditions=conditions),
            stated("price.observed_at", FETCHED, conditions=conditions),
        ],
    )


def stock() -> dict[str, Any]:
    return observation(
        "core.stock_observation",
        OFFER,
        "core.supplier_offer",
        [
            stated("stock.kind", "on_hand"),
            stated("stock.quantity", 40),
            stated("stock.observed_at", FETCHED),
        ],
    )


def lead() -> dict[str, Any]:
    return observation(
        "core.leadtime_observation",
        OFFER,
        "core.supplier_offer",
        [
            stated("leadtime.factory_days", 12),
            stated("leadtime.observed_at", FETCHED),
        ],
    )


def parameter() -> dict[str, Any]:
    return observation(
        "core.parameter_observation",
        PART,
        "core.manufacturer_part",
        [
            stated("parameter.field_id", "voltage"),
            stated("parameter.raw_value", "3.3"),
            stated("parameter.qualifier", "declared"),
            stated("parameter.unit", "V"),
        ],
    )


def substitute(target: str, kind: str, declarer: str, *, at: str = FETCHED) -> dict[str, Any]:
    values = [
        ("substitute.kind", kind),
        ("substitute.declared_by", declarer),
        ("substitute.source_part", PART),
        ("substitute.target_part", target),
    ]
    return {
        "class": "core.substitute_relation",
        "contract_version": CONTRACT_VERSION,
        "fields": [stated(field_id, value, at=at, claim=target) for field_id, value in values],
        "relation_type": "core.substitute",
        "source_class": "core.manufacturer_part",
        "source_kn_id": PART,
        "target_class": "core.manufacturer_part",
        "target_kn_id": target,
    }


def observation(
    class_id: str, subject: str, subject_class: str, fields: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "class": class_id,
        "contract_version": CONTRACT_VERSION,
        "fields": fields,
        "subject_class": subject_class,
        "subject_kn_id": subject,
    }


def stated(
    field_id: str,
    value: object,
    *,
    conditions: dict[str, Any] | None = None,
    at: str = FETCHED,
    claim: str = "",
) -> dict[str, Any]:
    """One field. `claim` tells apart the claims of records that state the same value."""
    content = (sorted((conditions or {}).items()), field_id, value, claim)
    item: dict[str, Any] = {
        "change": "added",
        "field_id": field_id,
        "provenance": {
            # A claim of another instance than the package's: every step must keep its reference.
            "producer_instance_id": "other-instance",
            "claim_key": sample_key("claim", content),
            "fetched_at": at,
            "licence": "CC0-1.0",
            "origin_uri": "https://example.invalid/supply/1",
            "record_version": "1",
        },
        "value": value,
    }
    if conditions:
        item["conditions"] = conditions
    return item
