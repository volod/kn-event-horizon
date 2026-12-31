"""The loss report, the drift policy, and the commands that show them."""

import json
import logging
from typing import Any

import pytest

from kn.cli import main
from kn.interchange.inventree.losses import CLASSIFICATIONS, counts, loss_report
from kn.interchange.inventree.policy import DriftError, allowed, authorize
from kn.interchange.inventree.snapshots import Comparison, compare
from kn.interchange.load import load
from tests.interchange.inventree.snapshot_edits import (
    ROOT,
    TARGET,
    Json,
    edited,
    target,
    target_profile,
)

REMOVED = {"edit": "remove_field", "resource": "manufacturer_part", "field": "MPN"}
ADDED = {
    "edit": "add_field",
    "resource": "company",
    "field": {"name": "lei", "type": "string", "nullable": True},
}
ANOTHER_ROLE = {"edit": "authentication", "resource": "company", "to": "oauth2(r:view:company)"}


def _compare(*edits: Json) -> Comparison:
    comparison = compare(ROOT, edited(list(edits)), TARGET)
    assert comparison is not None
    return comparison


def test_the_reviewed_schema_allows_reads_and_writes() -> None:
    comparison = compare(ROOT, target(), TARGET)
    assert allowed(comparison) == ("read", "write")
    assert authorize(comparison, "read") == authorize(comparison, "write") == target_profile()


def test_a_compatible_drift_allows_only_reads() -> None:
    comparison = _compare(ADDED)
    assert (comparison.status, comparison.profile) == ("compatible", None)
    assert allowed(comparison) == ("read",)
    assert authorize(comparison, "read") == target_profile()
    with pytest.raises(DriftError) as error:
        authorize(comparison, "write")
    assert (error.value.code, error.value.comparison) == ("schema_drift", comparison)


@pytest.mark.parametrize("edit", [REMOVED, ANOTHER_ROLE], ids=["breaking", "needs review"])
@pytest.mark.parametrize("direction", ["read", "write"])
def test_any_other_drift_stops_with_its_report(edit: Json, direction: Any) -> None:
    comparison = _compare(edit)
    assert allowed(comparison) == ()
    with pytest.raises(DriftError) as error:
        authorize(comparison, direction)
    assert error.value.code == "schema_drift"
    assert error.value.comparison is not None and error.value.comparison.report is not None
    assert error.value.comparison.report.changes


def test_an_unreviewed_schema_allows_nothing() -> None:
    assert allowed(None) == ()
    for direction in ("read", "write"):
        with pytest.raises(DriftError) as error:
            authorize(None, direction)  # type: ignore[arg-type]
        assert (error.value.code, error.value.comparison) == ("schema_drift", None)


def test_the_loss_report_classifies_every_supply_field_once() -> None:
    contract = load(ROOT)
    report = loss_report(target_profile(), contract)
    assert [item.field_id for item in report] == [item.field_id for item in contract.fields]
    assert sum(counts(report).values()) == len(contract.fields)
    for item in report:
        assert item.classification in CLASSIFICATIONS
        assert bool(item.carriers) == (item.classification != "not_representable")
        assert item.reason is not None or item.carriers
    assert {item.field_id for item in report if item.carriers and item.reason} == {
        "parameter.native_name"
    }


def test_the_loss_report_names_carriers_and_partial_losses() -> None:
    report = {item.field_id: item for item in loss_report(target_profile(), load(ROOT))}
    role = report["organization.role"]
    assert role.carriers == ("company.is_manufacturer", "company.is_supplier")
    assert role.lost_values == ("brand_owner", "contract_manufacturer")
    assert report["physical.length"].carriers == ("manufacturer_part.parameter",)
    assert report["document.sha256"].classification == "metadata"
    assert report["variant.part"].carriers == ("supplier_part.manufacturer_part",)
    read_only = {item.field_id for item in report.values() if item.carriers and not item.written}
    assert read_only == {"price.observed_at", "stock.observed_at", "stock.quantity"}


def test_the_profile_command_reports_the_losses(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="kn.operator")
    assert main(["--json", "inventree", "profile"]) == 0
    result = json.loads(caplog.records[-1].message)
    assert (result["profile"], result["status"]) == (target_profile().profile_id, "valid")
    assert len(result["fields"]) == sum(result["counts"].values())
    assert main(["inventree", "profile", target_profile().profile_id]) == 0
    text = caplog.records[-1].message
    assert "not in the list schema: supplier_part.available, " in text
    assert "read and never written: price.observed_at, stock.observed_at, stock.quantity" in text
    assert "organization.role: no place for brand_owner, contract_manufacturer" in text
    assert "not representable: family.manufacturer, family.name: InvenTree has no" in text
    assert "held in part: parameter.native_name: A template has one name" in text


@pytest.mark.parametrize("profile_id", ["api-1", "../instances/vl-itree", ""])
def test_an_unknown_profile_is_a_configuration_error(
    profile_id: str, caplog: pytest.LogCaptureFixture
) -> None:
    assert main(["--json", "inventree", "profile", profile_id]) == 1
    error = json.loads(caplog.records[-1].message)["error"]
    assert (error["code"], error["reason"]) == ("E_INVENTREE", "configuration")
