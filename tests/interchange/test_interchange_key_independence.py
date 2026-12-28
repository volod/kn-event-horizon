"""Exports, plans and first loads give the same values whatever the keys are."""

import io
import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from zipfile import ZipFile

import pytest

from kn.evidence.ranking import Audience
from kn.evidence.values import DateValue, Missing, NumberValue
from kn.i18n import Translator
from kn.i18n.inventree_output import inventree_result
from kn.identity.events import event
from kn.identity.model import Attribute, Identifier, Merge, Mint, SourceKey
from kn.identity.projection import rows
from kn.identity.state import replay
from kn.interchange.errors import InterchangeError
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.export.observations import Statement, collect_observations, wire_conditions
from kn.interchange.export.package import build_package, verify_bytes
from kn.interchange.export.query import _fact, assemble
from kn.interchange.export.select import UNKNOWN_FIELD, select
from kn.interchange.export.ties import CONDITION_SETS, DISPUTED, latest
from kn.interchange.import_identity import load_profiles
from kn.interchange.import_load import plan_import
from kn.interchange.import_order import refuse_ties
from kn.interchange.import_read import open_package, seal_package
from kn.interchange.inventree.export.store import load_plan, save_plan
from kn.interchange.load import load
from kn.interchange.model import CONTRACT_VERSION
from kn.quality.project_root import discover_project_root
from kn.review import model
from tests.interchange.builders import OFFER, ORG, OTHER_PART, PART, SUCCESSOR
from tests.interchange.inventree.test_write_export import _binding, _plan
from tests.key_schemes import SCHEMES, keys_from
from tests.sample_keys import archive_id, sample_key

EARLY = "2026-01-15T00:00:00Z"
LATE = "2026-06-01T00:00:00Z"
AS_OF = "2026-06-15T00:00:00Z"
AT = datetime(2026, 6, 1, tzinfo=UTC)
CONTRACT = load(discover_project_root())
PRICE = "price.unit_price"
STOCK = "stock.quantity"
RECORD = SourceKey(source="fixture", key="record")
_CLASSES = {
    OFFER: "core.supplier_offer",
    PART: "core.manufacturer_part",
    OTHER_PART: "core.manufacturer_part",
    SUCCESSOR: "core.manufacturer_part",
}

type Stated = tuple[str, str, object, str]
NOT_FOUND = Missing(reason="not_found")
NOT_APPLICABLE = Missing(reason="not_applicable")


def _reading(name: str, field_id: str, value: object, at: str, **extra: Any) -> Reading:
    """A reading whose claim key follows the key scheme. No value is an empty statement."""
    missing = value.reason if isinstance(value, Missing) else None
    stated = value is not None and missing is None
    provenance = {
        "claim_key": sample_key("claim", model.digest(name)),
        "producer_instance_id": "other",
        "fetched_at": at,
        "licence": "permitted",
        "origin_uri": "https://example.invalid/1",
        "record_version": "1",
    }
    change = "emptied" if value is None else "added"
    return Reading(
        field_id,
        change,
        value if stated else None,
        stated,
        missing_reason="source_empty" if value is None else missing,
        provenance=provenance,
        rights="permitted",
        source_id="fixture",
        changed_at=at,
        **extra,
    )


def _statements(kn_id: str, class_id: str, stated: Sequence[Stated]) -> list[Statement]:
    """Statements in the order of their claim keys, which says nothing about their content."""
    found = [
        Statement(kn_id, class_id, field_id, {}, _reading(name, field_id, value, at), RECORD)
        for name, field_id, value, at in stated
    ]
    return sorted(found, key=lambda item: str((item.reading.provenance or {})["claim_key"]))


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize(
    ("stated", "expected"),
    [
        pytest.param(
            [("a", PRICE, "4.21", LATE), ("b", PRICE, "4.35", LATE)], None, id="different-values"
        ),
        pytest.param(
            [("a", PRICE, "4.21", LATE), ("b", PRICE, "4.21", LATE)], "4.21", id="equal-values"
        ),
        pytest.param(
            [("a", PRICE, None, LATE), ("b", PRICE, "4.21", LATE)], "4.21", id="value-and-empty"
        ),
        pytest.param(
            [("a", PRICE, "5.00", EARLY), ("b", PRICE, "4.21", LATE)], "4.21", id="later-value"
        ),
        pytest.param(
            [
                ("a", PRICE, "5.00", "2026-06-01T00:00:00Z"),
                ("b", PRICE, "4.21", "2026-06-01T00:00:00.500000Z"),
            ],
            "4.21",
            id="later-by-a-fraction",
        ),
        pytest.param(
            [("a", PRICE, NOT_FOUND, LATE), ("b", PRICE, "4.21", LATE)], "4.21", id="value-missing"
        ),
        pytest.param(
            [("a", PRICE, NOT_FOUND, LATE), ("b", PRICE, NOT_APPLICABLE, LATE)],
            None,
            id="different-reasons",
        ),
        pytest.param(
            [("a", PRICE, NOT_FOUND, LATE), ("b", PRICE, NOT_FOUND, LATE)],
            "not_found",
            id="equal-reasons",
        ),
        pytest.param(
            [("a", PRICE, None, LATE), ("b", PRICE, NOT_FOUND, LATE)],
            "not_found",
            id="missing-and-empty",
        ),
    ],
)
def test_statements_of_one_time_export_one_value_or_a_conflict(
    scheme: str, stated: list[Stated], expected: str | None
) -> None:
    with keys_from(scheme):
        observations, _, omissions = collect_observations(
            _statements(OFFER, "core.price_observation", stated), _CLASSES, CONTRACT
        )
    values = [
        item.value if item.has_value else item.missing_reason
        for record in observations
        for item in record.readings
    ]
    lost = [(item.reason, item.kn_id, item.field_id) for item in omissions]
    assert values == ([] if expected is None else [expected])
    assert lost == ([(DISPUTED, OFFER, PRICE)] if expected is None else [])


@pytest.mark.parametrize("scheme", SCHEMES)
def test_a_relation_with_two_targets_of_one_time_is_a_conflict(scheme: str) -> None:
    target = "substitute.target_part"
    stated: list[Stated] = [
        ("a", target, OTHER_PART, LATE),
        ("b", target, SUCCESSOR, LATE),
        ("c", "substitute.kind", "drop_in", LATE),
    ]
    with keys_from(scheme):
        _, relations, omissions = collect_observations(
            _statements(PART, "core.substitute_relation", stated), _CLASSES, CONTRACT
        )
    assert relations == ()
    assert [(item.reason, item.field_id) for item in omissions] == [(DISPUTED, target)]


@pytest.mark.parametrize("scheme", SCHEMES)
def test_a_survivor_exports_the_identity_attribute_journaled_last(scheme: str) -> None:
    record = SourceKey(source="fixture", key="absorbed")
    with keys_from(scheme):
        history: list[Any] = []

        def add(payload: object) -> None:
            history.append(
                event(
                    payload,
                    previous=history[-1] if history else None,
                    occurred_at=AT,
                    actor="engine:fixture",
                    reason="Fixture history",
                    evidence="archive:fixture",
                    decision_ref="decision:fixture",
                )
            )

        def name(value: str) -> Attribute:
            return Attribute(
                kn_id=PART,
                field_id="organization.name",
                original=value,
                normalized=value,
                normalizer="legal-name-v1",
                profile_digest="a" * 64,
                record=record,
            )

        def number(day: int) -> Identifier:
            return Identifier(
                kn_id=PART,
                namespace="tax",
                issuer=f"issuer-{day}",
                value="EX123",
                authority="source_qualified",
                valid_from=datetime(2026, 1, day, tzinfo=UTC),
                valid_to=datetime(2026, 1, day + 1, tzinfo=UTC),
            )

        add(Mint(kn_id=PART, entity_class="core.organization", anchor=record))
        survivor = SourceKey(source="fixture", key="survivor")
        add(Mint(kn_id=ORG, entity_class="core.organization", anchor=survivor))
        for value, day in (("Older", 1), ("Newer", 2)):
            add(name(value))
            add(number(day))
        add(Merge(kn_id=PART, survivor=ORG))
        state = replay(tuple(history))
        projected = rows(state)
        # The database returns these tables in the order of their primary keys.
        snapshot = assemble(
            projected["objects"],
            projected["redirects"],
            sorted(projected["identifiers"], key=lambda row: str(row["identifier_id"])),
            sorted(projected["attributes"], key=lambda row: str(row["attribute_id"])),
            projected["lifecycle_events"],
            (),
            as_of=AS_OF,
        )
    found = next(item for item in snapshot.objects if item.kn_id == ORG)
    assert [item["normalized"] for item in found.attributes] == ["Newer"]
    assert [item["valid_from"] for item in found.identifiers] == ["2026-01-02T00:00:00Z"]


def _part(readings: dict[str, tuple[str, dict[str, Any] | None]]) -> Snapshot:
    """A part whose weight readings arrive in the order of their fact keys."""
    held = [
        _reading(name, "physical.weight", value, LATE, conditions=conditions, unit="kg")
        for name, (value, conditions) in readings.items()
    ]
    held.sort(key=lambda item: model.digest(["fact", item.conditions]))
    attributes = tuple(
        {"field_id": field_id, "normalizer": normalizer, "normalized": value, "original": value}
        for field_id, normalizer, value in (
            ("part.manufacturer", "identifier-v1", ORG),
            ("part.mpn", "mpn-v1", "LM358DR"),
        )
    )
    part = ObjectSnapshot(
        PART, "core.manufacturer_part", "active", attributes=attributes, readings=tuple(held)
    )
    return Snapshot(AS_OF, (part,))


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize(
    ("readings", "expected", "left"),
    [
        ({"a": ("0.1", {"tray": 1}), "b": ("0.2", {"tray": 2})}, None, 2),
        ({"a": ("0.1", {"tray": 1}), "b": ("0.2", None), "c": ("0.3", {"tray": 2})}, "0.2", 2),
        ({"a": ("0.1", {"tray": 1})}, "0.1", 0),
    ],
    ids=["no-general-reading", "general-reading", "one-condition-set"],
)
def test_a_field_with_several_condition_sets_exports_its_general_reading(
    scheme: str,
    readings: dict[str, tuple[str, dict[str, Any] | None]],
    expected: str | None,
    left: int,
    tmp_path: Any,
) -> None:
    with keys_from(scheme):
        snapshot = _part(readings)
        payload = build_package(
            snapshot, CONTRACT, Audience(), producer_instance_id="fixture", watermark=None
        )
        binding = _binding("manufacturer_part", "core.manufacturer_part", PART, "1")
        plan = _plan(snapshot, bindings=(binding,))
        save_plan(tmp_path, plan)
        assert load_plan(tmp_path, plan.plan_id) == plan
    with ZipFile(io.BytesIO(payload)) as archive:
        document = json.loads(archive.read("classes/core.manufacturer_part.jsonl"))
        losses = json.loads(archive.read("loss-report.json"))["items"]
    assert [item["value"] for item in document["fields"]] == ([expected] if expected else [])
    assert sum(item["count"] for item in losses if item["reason"] == CONDITION_SETS) == left
    weights = [
        change.after
        for item in plan.objects
        if (item.resource, item.series) == ("parameter", "physical.weight")
        for change in item.fields
    ]
    assert weights == ([expected] if expected else [])
    named = [(item.kn_id, item.field_id, item.reason) for item in plan.undecided]
    assert named == ([(PART, "physical.weight", CONDITION_SETS)] if left else [])


def test_a_plan_reports_a_disputed_observation() -> None:
    _, _, omissions = collect_observations(
        _statements(
            OFFER,
            "core.price_observation",
            [("a", PRICE, "4.21", LATE), ("b", PRICE, "4.35", LATE)],
        ),
        _CLASSES,
        CONTRACT,
    )
    plan = _plan(Snapshot(AS_OF, omissions=omissions))
    assert [(item.kn_id, item.field_id) for item in plan.undecided] == [(OFFER, PRICE)]
    counts = {name: 0 for name in ("objects", "conflicts", "blocked", "requests", "excluded")}
    text = inventree_result(
        Translator(),
        {
            **counts,
            "instance": "fixture",
            "plan_id": plan.plan_id,
            "status": "planned",
            "undecided": len(plan.undecided),
        },
    )
    assert text.endswith("Undecided: 1.")


def test_a_parameter_template_takes_no_rights_from_one_of_its_parts() -> None:
    def rights(first: str, second: str) -> list[str]:
        objects = tuple(
            ObjectSnapshot(
                kn_id,
                "core.manufacturer_part",
                "active",
                readings=(Reading("part.series", "added", "LM", True, rights=token),),
            )
            for kn_id, token in ((PART, first), (OTHER_PART, second))
        )
        bindings = tuple(
            _binding("manufacturer_part", obj.class_id, obj.kn_id, str(index))
            for index, obj in enumerate(objects, 1)
        )
        plan = _plan(Snapshot(AS_OF, objects), bindings=bindings)
        return [item.rights for item in plan.objects if item.resource == "parameter_template"]

    assert rights("permitted", "restricted") == rights("restricted", "permitted")
    assert rights("permitted", "permitted") == ["permitted"]


@pytest.mark.parametrize("scheme", SCHEMES)
def test_original_and_imported_conditions_name_one_exported_record(scheme: str) -> None:
    """An import stores the digest of a condition set that the wire cannot carry."""
    original = {"price.quantity": "1"}

    def package(first: str, second: str) -> tuple[list[str], list[str]]:
        imported = wire_conditions(original)
        assert imported is not None and set(imported) == {"series"}
        statements = [
            Statement(OFFER, "core.price_observation", PRICE, conditions, reading, RECORD)
            for conditions, reading in (
                (original, _reading("a", PRICE, first, LATE)),
                (imported, _reading("b", PRICE, second, LATE)),
            )
        ]
        observations, _, omissions = collect_observations(statements, _CLASSES, CONTRACT)
        return _exported(Snapshot(AS_OF, observations=observations, omissions=omissions))

    with keys_from(scheme):
        assert package("4.21", "4.21") == (["4.21"], [])
        assert package("4.21", "4.35") == ([], [DISPUTED])


def _exported(snapshot: Snapshot, watermark: str | None = None) -> tuple[list[str], list[str]]:
    """The values or missing reasons of a package that verification accepts, and its losses."""
    payload = build_package(
        snapshot, CONTRACT, Audience(), producer_instance_id="fixture", watermark=watermark
    )
    fields = [
        field for record in open_package(payload, CONTRACT).records for field in record["fields"]
    ]
    with ZipFile(io.BytesIO(payload)) as archive:
        losses = json.loads(archive.read("loss-report.json"))["items"]
    return (
        [str(field.get("value", field.get("missing_reason"))) for field in fields],
        [item["reason"] for item in losses for _ in range(item["count"])],
    )


def test_missing_reasons_of_two_condition_sets_are_two_records() -> None:
    statements = [
        Statement(
            OFFER,
            "core.stock_observation",
            STOCK,
            {"warehouse": warehouse},
            _reading(warehouse, STOCK, value, LATE),
            RECORD,
        )
        for warehouse, value in (("a", NOT_FOUND), ("b", NOT_APPLICABLE), ("c", None), ("d", 40))
    ]
    observations, _, omissions = collect_observations(statements, _CLASSES, CONTRACT)
    assert omissions == ()
    snapshot = Snapshot(AS_OF, observations=observations)
    values, lost = _exported(snapshot)
    assert select(snapshot, CONTRACT, Audience(), watermark=None).written_sources == {"fixture": 4}
    assert sorted(values) == ["40", "not_applicable", "not_found", "source_empty"]
    assert lost == []


def test_equal_statements_cite_the_first_by_origin_and_differ_by_validity() -> None:
    first = _reading("a", PRICE, "4.21", LATE)
    second = replace(
        _reading("b", PRICE, "4.21", LATE),
        provenance={**(first.provenance or {}), "origin_uri": "https://example.invalid/0"},
    )
    assert latest([first, second], lambda item: item) is second
    assert latest([second, first], lambda item: item) is second
    limited = replace(first, has_validity=True, valid_from=EARLY)
    assert latest([first, limited], lambda item: item) is None
    assert latest([limited, replace(limited, valid_from=LATE)], lambda item: item) is None


def test_an_observation_is_revised_at_its_latest_instant() -> None:
    whole, fraction = "2026-06-01T00:00:00Z", "2026-06-01T00:00:00.500000Z"
    stated: list[Stated] = [("a", PRICE, "4.21", fraction), ("b", "price.quantity", 1, whole)]
    observations, _, _ = collect_observations(
        _statements(OFFER, "core.price_observation", stated), _CLASSES, CONTRACT
    )
    assert [item.revised_at for item in observations] == [fraction]


def test_a_fact_without_a_statement_keeps_its_conditions() -> None:
    fact = {
        "claim_key": None,
        "conditions_json": {"tray": 1},
        "field_id": "physical.weight",
        "knowledge_from": LATE,
    }
    found = _fact(fact, {}, {})
    assert found is not None
    assert (found.change, found.conditions) == ("not_stated", {"tray": 1})


def test_a_delta_reports_the_readings_left_out_since_its_watermark() -> None:
    def part(field_id: str, *times: str) -> Snapshot:
        held = [
            _reading(str(tray), field_id, "0.1", at, conditions={"tray": tray}, unit="kg")
            for tray, at in enumerate(times)
        ]
        found = _part({}).objects[0]
        return Snapshot(AS_OF, (replace(found, readings=tuple(held), revised_at=LATE),))

    watermark = "2026-03-01T00:00:00Z"
    weight = part("physical.weight", EARLY, LATE)
    assert _exported(weight)[1] == [CONDITION_SETS] * 2
    assert _exported(weight, watermark)[1] == [CONDITION_SETS]
    assert _exported(part("fixture.unknown", LATE, LATE))[1] == [UNKNOWN_FIELD] * 2
    # The plan names mapped fields only.
    assert _plan(part("fixture.unknown", LATE, LATE)).undecided == ()


def _stock(
    name: str,
    value: object,
    at: str = EARLY,
    *,
    field_id: str = STOCK,
    origin: str = "https://example.invalid/1",
) -> dict[str, Any]:
    """One stock observation without conditions, so each one is a fetch of the same record."""
    field: dict[str, Any] = {
        "change": "emptied" if value is None else "added",
        "field_id": field_id,
        "provenance": {
            "claim_key": sample_key("claim", model.digest(name)),
            "producer_instance_id": "other",
            "fetched_at": at,
            "licence": "permitted",
            "origin_uri": origin,
            "record_version": model.digest([name, "version"]),
        },
    }
    if value is None:
        field["missing_reason"] = "source_empty"
    elif isinstance(value, Missing):
        field["missing_reason"] = value.reason
    else:
        field["value"] = value
    return {
        "class": "core.stock_observation",
        "contract_version": CONTRACT_VERSION,
        "fields": [field],
        "subject_class": "core.supplier_offer",
        "subject_kn_id": OFFER,
    }


def _loaded(records: list[dict[str, Any]]) -> list[tuple[object, str]]:
    """What a first load states and cites, in the order in which it journals the versions."""
    payload = seal_package(records, CONTRACT, producer="other", as_of=AS_OF)
    planned = plan_import(
        open_package(payload, CONTRACT),
        CONTRACT,
        load_profiles(),
        package_producer="other",
        same_producer=False,
        record_id=archive_id("record"),
        fetch_id=archive_id("fetch"),
        inactive=frozenset(),
        known=lambda *_: True,
        waits=lambda *_: False,
    )
    return [
        (_shown(row.delivery.statements[0].value), row.delivery.origin_uri[-1])
        for _, group in planned.others
        for row in group
    ]


def _shown(value: Any) -> object:
    if isinstance(value, NumberValue):
        return int(value.number)
    if isinstance(value, DateValue):
        return str(value.date)
    return value.reason if isinstance(value, Missing) else value


@pytest.mark.parametrize("scheme", SCHEMES)
def test_a_first_load_orders_fetches_of_one_time_by_what_they_state(scheme: str) -> None:
    def values(*records: dict[str, Any]) -> list[object]:
        return [value for value, _ in _loaded(list(records))]

    def expected(name: str, value: object) -> dict[str, Any]:
        return _stock(name, value, field_id="stock.expected_on")

    zero = "https://example.invalid/0"
    with keys_from(scheme):
        assert values(_stock("a", 40), _stock("b", None)) == [None, 40]
        assert values(_stock("a", 40, LATE), _stock("b", 50), _stock("c", None)) == [None, 50, 40]
        # The text of a date sorts before that of a missing reason, so only the strength decides.
        assert values(
            expected("a", "2026-02-01"), expected("b", NOT_FOUND), expected("c", None)
        ) == [None, "not_found", "2026-02-01"]
        # A value decides, so the missing reasons beside it need no order.
        assert values(_stock("a", NOT_FOUND), _stock("b", NOT_APPLICABLE), _stock("c", 40)) == [
            "not_applicable",
            "not_found",
            40,
        ]
        equal = [_stock("a", 40), _stock("b", 40, origin=zero)]
        assert _loaded(equal) == [(40, "0"), (40, "1")]


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize(
    ("first", "second"), [(40, 50), (NOT_FOUND, NOT_APPLICABLE)], ids=["values", "reasons"]
)
def test_two_statements_of_one_fetch_time_are_refused(
    scheme: str, first: object, second: object
) -> None:
    with keys_from(scheme):
        payload = seal_package(
            [_stock("a", first), _stock("b", second)], CONTRACT, producer="other", as_of=AS_OF
        )
    for check in (open_package, verify_bytes):
        with pytest.raises(InterchangeError) as refused:
            check(payload, CONTRACT)
        assert refused.value.rule == "conflict"


def test_one_value_under_two_condition_sets_of_one_record_is_refused() -> None:
    """The sets of all fields name the record, so two fetches can swap them between fields."""

    def record(*warehouses: str) -> dict[str, Any]:
        stated = [("stock.kind", "on_hand"), (STOCK, 40), ("stock.expected_on", "2026-02-01")]
        fields = [
            {
                **_stock(field_id, value, field_id=field_id)["fields"][0],
                "conditions": {"warehouse": warehouse},
            }
            for (field_id, value), warehouse in zip(stated, warehouses, strict=True)
        ]
        return {**_stock("record", 40), "fields": fields}

    refuse_ties([record("a", "a", "b"), record("a", "a", "b")], CONTRACT)
    with pytest.raises(InterchangeError) as refused:
        refuse_ties([record("a", "a", "b"), record("a", "b", "a")], CONTRACT)
    assert refused.value.rule == "conflict"
