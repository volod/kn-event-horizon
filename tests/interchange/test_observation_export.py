"""Export price, stock, lead time, parameters and substitutes from one snapshot."""

import io
import json
from zipfile import ZipFile

from kn.evidence.ranking import Audience
from kn.identity.model import SourceKey
from kn.interchange.export.model import ObservationSnapshot, Reading, RelationSnapshot, Snapshot
from kn.interchange.export.observations import SERIES_CONDITION, Statement, collect_observations
from kn.interchange.export.package import build_package
from kn.interchange.import_identity import record_source
from kn.interchange.load import load
from kn.keys.registry import derive
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import OFFER, OTHER_PART, PART
from tests.interchange.test_package_export import (
    AS_OF,
    EARLY_CHANGE,
    LATE_CHANGE,
    WATERMARK,
    _field,
    _manifest,
)
from tests.sample_keys import sample_key

_OPEN = Audience()
_SHARED = Audience(name="shared", rights=frozenset({"CC0-1.0"}))
_SECRET = "9.99"
_PRICE = "0.42"
_LATER_PRICE = "0.10"
FETCHED = "2026-01-15T12:00:00Z"
_PROVENANCE = {
    "claim_key": sample_key("claim"),
    "producer_instance_id": "other",
    "fetched_at": FETCHED,
    "licence": "CC0-1.0",
    "origin_uri": "https://example.invalid/offers/1",
    "record_version": "1",
}


def test_two_exports_of_one_snapshot_match_and_carry_each_class() -> None:
    contract = load(discover_project_root())
    snapshot = _snapshot()
    first = build_package(snapshot, contract, _OPEN, producer_instance_id="fixture", watermark=None)
    second = build_package(
        snapshot, contract, _OPEN, producer_instance_id="fixture", watermark=None
    )
    assert first == second
    price = _subject(first, "core.price_observation", OFFER)
    stock = _subject(first, "core.stock_observation", OFFER)
    lead = _subject(first, "core.leadtime_observation", OFFER)
    parameter = _subject(first, "core.parameter_observation", PART)
    assert price["subject_class"] == "core.supplier_offer"
    assert _field(price, "price.unit_price")["value"] == _PRICE
    assert _field(price, "price.unit_price")["provenance"] == _PROVENANCE
    assert _field(stock, "stock.quantity")["value"] == 40
    assert _field(lead, "leadtime.factory_days")["value"] == 12
    assert _field(parameter, "parameter.field_id")["value"] == "voltage"
    relation = _lines(first, "core.substitute_relation")[0]
    assert relation["source_kn_id"] == PART
    assert relation["target_kn_id"] == OTHER_PART
    assert _field(relation, "substitute.kind")["value"] == "drop_in"
    manifest = _manifest(first)
    assert manifest["scope"]["classes"] == sorted(contract.classes_by_id)
    assert "core.organization" not in _classes(first)


def test_a_delta_keeps_only_later_observations() -> None:
    contract = load(discover_project_root())
    payload = build_package(
        _snapshot(), contract, _OPEN, producer_instance_id="fixture", watermark=WATERMARK
    )
    manifest = _manifest(payload)
    assert manifest["kind"] == "delta"
    assert manifest["watermark"] == WATERMARK
    assert _classes(payload) == {"core.stock_observation"}
    assert _PRICE.encode() not in payload


def test_a_restricted_price_is_absent_and_counted() -> None:
    contract = load(discover_project_root())
    payload = build_package(
        _restricted(), contract, _SHARED, producer_instance_id="fixture", watermark=None
    )
    assert _SECRET.encode() not in payload
    assert "core.price_observation" not in _classes(payload)
    assert "core.stock_observation" in _classes(payload)
    losses = _losses(payload, "rights_excluded")
    assert {item["field_id"] for item in losses} == {"price.quantity", "price.unit_price"}
    manifest = _manifest(payload)
    rights = next(item for item in manifest["excluded_counts"] if item["reason"] == "rights")
    assert rights["count"] == 2


def test_dotted_conditions_keep_two_price_breaks_apart() -> None:
    contract = load(discover_project_root())
    statements = (
        *_break("1", _PRICE, EARLY_CHANGE),
        *_break("100", _LATER_PRICE, LATE_CHANGE),
    )
    observations, relations, omissions = collect_observations(
        statements, {OFFER: "core.supplier_offer"}, contract
    )
    assert relations == ()
    assert omissions == ()
    assert len(observations) == 2
    assert all(len(item.readings) == 4 for item in observations)
    series = {str(item.readings[0].conditions[SERIES_CONDITION]) for item in observations}
    assert len(series) == 2
    payload = build_package(
        Snapshot(as_of=AS_OF, observations=observations),
        contract,
        _OPEN,
        producer_instance_id="fixture",
        watermark=None,
    )
    prices = _lines(payload, "core.price_observation")
    assert {_field(item, "price.unit_price")["value"] for item in prices} == {_PRICE, _LATER_PRICE}


def test_a_later_statement_of_one_break_replaces_the_earlier() -> None:
    contract = load(discover_project_root())
    conditions = {"break_qty": 1}
    statements = (
        _stated("price.unit_price", conditions, _PRICE, EARLY_CHANGE),
        _stated("price.quantity", conditions, 1, EARLY_CHANGE),
        _stated("price.unit_price", conditions, _LATER_PRICE, LATE_CHANGE),
    )
    observations, _relations, omissions = collect_observations(
        statements, {OFFER: "core.supplier_offer"}, contract
    )
    assert omissions == ()
    assert len(observations) == 1
    assert observations[0].revised_at == LATE_CHANGE
    values = {item.field_id: item.value for item in observations[0].readings}
    assert values == {"price.quantity": 1, "price.unit_price": _LATER_PRICE}
    assert observations[0].readings[0].conditions == conditions


def test_conditions_keep_two_observations_of_one_subject_apart() -> None:
    bare = {
        "class": "core.stock_observation",
        "fields": [{"field_id": "stock.quantity"}],
        "subject_kn_id": OFFER,
    }
    one = _priced(1)
    other = _priced(100)
    fields = {"producer": "local", "record_class": bare["class"], "owner": OFFER}
    assert record_source("local", bare).key == derive("pkgrecord", fields).text
    assert record_source("local", bare) != record_source("other", bare)
    assert record_source("local", one) != record_source("local", other)
    assert record_source("local", one) == record_source("local", _priced(1))


def _priced(quantity: int) -> dict[str, object]:
    return {
        "class": "core.price_observation",
        "fields": [{"conditions": {"break_qty": quantity}}],
        "subject_kn_id": OFFER,
    }


def test_a_substitute_without_its_target_is_a_loss() -> None:
    contract = load(discover_project_root())
    statements = (
        _stated("substitute.kind", {}, "drop_in", FETCHED, kn_id=PART),
        _stated("substitute.target_part", {}, OTHER_PART, FETCHED, kn_id=PART),
    )
    _observations, relations, omissions = collect_observations(
        statements, {PART: "core.manufacturer_part"}, contract
    )
    assert relations == ()
    assert len(omissions) == 1
    assert omissions[0].class_id == "core.substitute_relation"
    assert omissions[0].kn_id == PART


def _snapshot() -> Snapshot:
    early, late = EARLY_CHANGE, LATE_CHANGE
    return Snapshot(
        as_of=AS_OF,
        observations=(
            _observed(
                "core.price_observation",
                OFFER,
                "core.supplier_offer",
                (
                    _reading("price.unit_price", _PRICE, early),
                    _reading("price.quantity", 10, early),
                ),
                early,
            ),
            _observed(
                "core.stock_observation",
                OFFER,
                "core.supplier_offer",
                (_reading("stock.kind", "on_hand", late), _reading("stock.quantity", 40, late)),
                late,
            ),
            _observed(
                "core.leadtime_observation",
                OFFER,
                "core.supplier_offer",
                (_reading("leadtime.factory_days", 12, early),),
                early,
            ),
            _observed(
                "core.parameter_observation",
                PART,
                "core.manufacturer_part",
                (_reading("parameter.field_id", "voltage", early),),
                early,
            ),
        ),
        relations=(
            RelationSnapshot(
                "core.substitute_relation",
                PART,
                "core.manufacturer_part",
                OTHER_PART,
                "core.manufacturer_part",
                (_reading("substitute.kind", "drop_in", early),),
                early,
            ),
        ),
    )


def _restricted() -> Snapshot:
    early = EARLY_CHANGE
    secret = "secret-terms"
    return Snapshot(
        as_of=AS_OF,
        observations=(
            _observed(
                "core.price_observation",
                OFFER,
                "core.supplier_offer",
                (
                    _reading("price.unit_price", _SECRET, early, rights=secret),
                    _reading("price.quantity", 1, early, rights=secret),
                ),
                early,
            ),
            _observed(
                "core.stock_observation",
                OFFER,
                "core.supplier_offer",
                (_reading("stock.quantity", 40, early),),
                early,
            ),
        ),
    )


def _observed(
    class_id: str, kn_id: str, subject_class: str, readings: tuple[Reading, ...], revised_at: str
) -> ObservationSnapshot:
    return ObservationSnapshot(class_id, kn_id, subject_class, readings, revised_at)


def _reading(field_id: str, value: object, changed_at: str, *, rights: str = "CC0-1.0") -> Reading:
    return Reading(
        field_id=field_id,
        change="added",
        value=value,
        has_value=True,
        provenance=dict(_PROVENANCE),
        rights=rights,
        source_id="fixture",
        changed_at=changed_at,
    )


def _break(quantity: str, price: str, changed_at: str) -> tuple[Statement, ...]:
    conditions = {
        "price.currency": "USD",
        "price.customer_class": "list",
        "price.quantity": quantity,
    }
    return (
        _stated("price.quantity", conditions, int(quantity), changed_at),
        _stated("price.unit_price", conditions, price, changed_at),
        _stated("price.currency", conditions, "USD", changed_at),
        _stated("price.customer_class", conditions, "list", changed_at),
    )


def _stated(
    field_id: str,
    conditions: dict[str, object],
    value: object,
    changed_at: str,
    *,
    kn_id: str = OFFER,
) -> Statement:
    prefix = field_id.split(".", 1)[0]
    class_id = {
        "leadtime": "core.leadtime_observation",
        "parameter": "core.parameter_observation",
        "price": "core.price_observation",
        "stock": "core.stock_observation",
        "substitute": "core.substitute_relation",
    }[prefix]
    record = SourceKey(source="fixture", key=kn_id)
    reading = _reading(field_id, value, changed_at)
    return Statement(kn_id, class_id, field_id, conditions, reading, record)


def _subject(payload: bytes, class_id: str, kn_id: str) -> dict[str, object]:
    found = [item for item in _lines(payload, class_id) if item["subject_kn_id"] == kn_id]
    assert len(found) == 1
    return found[0]


def _lines(payload: bytes, class_id: str) -> list[dict[str, object]]:
    with ZipFile(io.BytesIO(payload)) as archive:
        body = archive.read(f"classes/{class_id}.jsonl")
    return [json.loads(line) for line in body.splitlines()]


def _classes(payload: bytes) -> set[str]:
    manifest = _manifest(payload)
    files = manifest["files"]
    assert isinstance(files, list)
    return {str(item["class"]) for item in files}


def _losses(payload: bytes, kind: str) -> list[dict[str, object]]:
    with ZipFile(io.BytesIO(payload)) as archive:
        document = json.loads(archive.read("loss-report.json"))
    return [item for item in document["items"] if item["kind"] == kind]
