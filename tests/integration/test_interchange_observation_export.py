"""A full observation export imported into an empty rebuild keeps subjects and provenance."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection

from kn.contracts.model import canonical
from kn.db.rebuild import rebuild
from kn.evidence.ranking import Audience
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.interchange.export.claim_read import _claims
from kn.interchange.export.observations import linked_fields
from kn.interchange.export.package import build_package
from kn.interchange.export.query import read_snapshot
from kn.interchange.import_read import open_package
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.interchange.model import CONTRACT_VERSION, InterchangeContract
from kn.quality.project_root import discover_project_root
from tests.integration.test_interchange_import import _ready, _settle, _stored
from tests.interchange.builders import OFFER, ORG, OTHER_PART, PART, _object, attribute
from tests.interchange.supply_package import FETCHED, PRODUCER
from tests.interchange.test_package_export import _field
from tests.sample_keys import sample_key

_PRICE = "0.42"
_LATER = "1.25"
_THIRD_PART = "kn:019b76da-a800-7000-8000-0000000000a7"
_FOURTH_PART = "kn:019b76da-a800-7000-8000-0000000000a8"
_LATER_FETCH = "2026-02-15T12:00:00Z"


def test_an_export_round_trips_each_observation_and_substitute(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = _ready(rebuild_connection, monkeypatch, tmp_path)
    contract = load(discover_project_root())
    records = _records(contract)
    source = tmp_path / "source.zip"
    source.write_bytes(_seal(contract, records))
    imported = import_package(source, data, connection=rebuild_connection, producer=PRODUCER)
    assert imported["status"] == "imported"
    assert int(str(imported["claims"])) > 0
    snapshot = read_snapshot(rebuild_connection, "internal")
    _in_journal_order(rebuild_connection, data, contract)
    audience = Audience()
    first = build_package(
        snapshot, contract, audience, producer_instance_id=PRODUCER, watermark=None
    )
    second = build_package(
        snapshot, contract, audience, producer_instance_id=PRODUCER, watermark=None
    )
    assert first == second
    _exported(first, records)
    fresh = tmp_path / "fresh"
    monkeypatch.setenv("DATA_DIR", str(fresh))
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive-fresh"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index-fresh"))
    _settle(rebuild_connection)
    rebuild(rebuild_connection, data_dir=fresh)
    exported = tmp_path / "exported.zip"
    exported.write_bytes(first)
    again = import_package(exported, fresh, connection=rebuild_connection, producer=PRODUCER)
    assert again["status"] == "imported"
    _rebuilt(rebuild_connection, contract, records)
    returned = build_package(
        read_snapshot(rebuild_connection, "internal"),
        contract,
        audience,
        producer_instance_id=PRODUCER,
        watermark=None,
    )
    assert _substitutes(returned) == _substitutes(first)
    assert len(_substitutes(first)) == 3


def _substitutes(payload: bytes) -> list[dict[str, Any]]:
    return [item for item in _documents(payload) if item["class"] == "core.substitute_relation"]


def _in_journal_order(connection: Connection, data: Path, contract: InterchangeContract) -> None:
    """Of equal statements the export cites the one journaled first, so it reads them that way."""
    state = Journal(data).state()
    found = _claims(connection, frozenset(linked_fields(contract)), frozenset(state.objects))
    places = [state.positions[str(item.source_version_id)] for item in found]
    assert len(places) > 1
    assert places == sorted(places)
    assert [item.key for item in found] != sorted(item.key for item in found)


def _exported(payload: bytes, records: tuple[dict[str, Any], ...]) -> None:
    opened = _documents(payload)
    offer = next(item for item in opened if item.get("kn_id") == OFFER)
    assert all(field["field_id"] != "price.unit_price" for field in offer["fields"])
    for record in records:
        if "lifecycle" in record:
            continue
        found = _same(opened, record)
        for field in record["fields"]:
            got = _field(found, str(field["field_id"]))
            assert got["value"] == field["value"]
            assert got["provenance"]["claim_key"] == field["provenance"]["claim_key"]
            assert got["provenance"]["origin_uri"] == field["provenance"]["origin_uri"]
            assert got["provenance"]["fetched_at"] == field["provenance"]["fetched_at"]
            assert got.get("conditions") == field.get("conditions")
    prices = [item for item in opened if item["class"] == "core.price_observation"]
    assert {_field(item, "price.unit_price")["value"] for item in prices} == {_PRICE, _LATER}
    stock = next(item for item in opened if item["class"] == "core.stock_observation")
    assert _field(stock, "stock.quantity")["value"] == 40


def _rebuilt(
    connection: Connection, contract: InterchangeContract, records: tuple[dict[str, Any], ...]
) -> None:
    indexed = _index(connection)
    for record in records:
        if "lifecycle" in record:
            continue
        owner = str(record.get("subject_kn_id") or record["source_kn_id"])
        for field in record["fields"]:
            conditions = field.get("conditions") or {}
            provenance = field["provenance"]
            cited = f"claim:other-instance/{provenance['claim_key']}/"
            stated = indexed[(owner, str(field["field_id"]), canonical(conditions))]
            found = [item for item in stated if item.evidence.locator.startswith(cited)]
            assert len(found) == 1
            claim = found[0]
            assert claim.evidence.origin_uri == provenance["origin_uri"]
            assert claim.evidence.rights == provenance["licence"]
            spec = contract.fields_by_id[str(field["field_id"])]
            assert _stored(claim.value, field, spec)


def _records(contract: InterchangeContract) -> tuple[dict[str, Any], ...]:
    return (
        _organization(contract),
        _part(contract, PART, "LM358DR"),
        _part(contract, OTHER_PART, "LM358PWR"),
        _part(contract, _THIRD_PART, "LM358BIDR"),
        _part(contract, _FOURTH_PART, "LM2904DR"),
        _offer(contract),
        _price(1, _PRICE),
        _price(100, _LATER),
        _stock(),
        _lead(),
        _parameter(),
        # Two of one time and one of another: each is a relation of its own.
        _substitute(OTHER_PART, "drop_in", "manufacturer"),
        _substitute(_THIRD_PART, "upgrade", "distributor"),
        _substitute(_FOURTH_PART, "cross_reference", "analyst", at=_LATER_FETCH),
    )


def _organization(contract: InterchangeContract) -> dict[str, Any]:
    _schema, document = _object(
        contract,
        "core.organization",
        ORG,
        [
            attribute(contract, "core.organization", "organization.tax_id", "EX123"),
            attribute(contract, "core.organization", "organization.country", "FI"),
        ],
        [_stated("organization.name", "Example Instruments")],
    )
    return document


def _part(contract: InterchangeContract, kn_id: str, mpn: str) -> dict[str, Any]:
    _schema, document = _object(
        contract,
        "core.manufacturer_part",
        kn_id,
        [
            attribute(contract, "core.manufacturer_part", "part.manufacturer", ORG),
            attribute(contract, "core.manufacturer_part", "part.mpn", mpn),
        ],
        [_stated("part.mpn", mpn)],
    )
    return document


def _offer(contract: InterchangeContract) -> dict[str, Any]:
    _schema, document = _object(
        contract,
        "core.supplier_offer",
        OFFER,
        [
            attribute(contract, "core.supplier_offer", "offer.supplier", ORG),
            attribute(contract, "core.supplier_offer", "offer.sku", "296-1395-1-ND"),
        ],
        [_stated("offer.sku", "296-1395-1-ND")],
    )
    return document


def _price(quantity: int, amount: str) -> dict[str, Any]:
    conditions = {"break_qty": quantity}
    return _observation(
        "core.price_observation",
        OFFER,
        "core.supplier_offer",
        [
            _stated("price.quantity", quantity, conditions=conditions),
            _stated("price.unit_price", amount, conditions=conditions),
            _stated("price.currency", "USD", conditions=conditions),
            _stated("price.customer_class", "list", conditions=conditions),
            _stated("price.observed_at", FETCHED, conditions=conditions),
        ],
    )


def _stock() -> dict[str, Any]:
    return _observation(
        "core.stock_observation",
        OFFER,
        "core.supplier_offer",
        [
            _stated("stock.kind", "on_hand"),
            _stated("stock.quantity", 40),
            _stated("stock.observed_at", FETCHED),
        ],
    )


def _lead() -> dict[str, Any]:
    return _observation(
        "core.leadtime_observation",
        OFFER,
        "core.supplier_offer",
        [
            _stated("leadtime.factory_days", 12),
            _stated("leadtime.observed_at", FETCHED),
        ],
    )


def _parameter() -> dict[str, Any]:
    return _observation(
        "core.parameter_observation",
        PART,
        "core.manufacturer_part",
        [
            _stated("parameter.field_id", "voltage"),
            _stated("parameter.raw_value", "3.3"),
            _stated("parameter.qualifier", "declared"),
            _stated("parameter.unit", "V"),
        ],
    )


def _substitute(target: str, kind: str, declarer: str, *, at: str = FETCHED) -> dict[str, Any]:
    stated = [
        ("substitute.kind", kind),
        ("substitute.declared_by", declarer),
        ("substitute.source_part", PART),
        ("substitute.target_part", target),
    ]
    return {
        "class": "core.substitute_relation",
        "contract_version": CONTRACT_VERSION,
        "fields": [_stated(field_id, value, at=at, claim=target) for field_id, value in stated],
        "relation_type": "core.substitute",
        "source_class": "core.manufacturer_part",
        "source_kn_id": PART,
        "target_class": "core.manufacturer_part",
        "target_kn_id": target,
    }


def _observation(
    class_id: str, subject: str, subject_class: str, fields: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "class": class_id,
        "contract_version": CONTRACT_VERSION,
        "fields": fields,
        "subject_class": subject_class,
        "subject_kn_id": subject,
    }


def _stated(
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


def _seal(contract: InterchangeContract, records: tuple[dict[str, Any], ...]) -> bytes:
    from kn.interchange.import_read import seal_package

    return seal_package(records, contract, producer=PRODUCER, as_of=FETCHED, rights="permitted")


def _documents(payload: bytes) -> list[dict[str, Any]]:
    opened = open_package(payload, load(discover_project_root()))
    return list(opened.records)


def _same(records: list[dict[str, Any]], wanted: dict[str, Any]) -> dict[str, Any]:
    found = [item for item in records if _identity(item) == _identity(wanted)]
    assert len(found) == 1
    return found[0]


def _identity(record: dict[str, Any]) -> tuple[object, ...]:
    if "subject_kn_id" in record:
        marker = canonical([field.get("conditions") for field in record["fields"]])
        return (record["class"], record["subject_kn_id"], marker)
    return (record["class"], record.get("source_kn_id"), record.get("target_kn_id"))


def _index(connection: Connection) -> dict[tuple[str, str, str], list[Any]]:
    grouped: dict[tuple[str, str, str], list[Any]] = {}
    for claim in claims(connection, evidence_tables()):
        key = (claim.kn_id, claim.field_id, canonical(claim.conditions))
        grouped.setdefault(key, []).append(claim)
    return grouped
