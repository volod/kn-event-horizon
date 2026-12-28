"""An import keeps the reference of a claim that another producer made."""

from typing import Any

from kn.identity.profiles import load_profiles
from kn.interchange.export.query import _provenance
from kn.interchange.import_load import plan_import
from kn.interchange.import_read import open_package
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import FETCHED, examples
from tests.interchange.test_foreign_claims import REFERENCE
from tests.interchange.test_package_records import _sealed
from tests.sample_keys import archive_id, sample_key


def _imported(field: dict[str, Any]) -> dict[str, str]:
    """What an export states for the evidence that an import of `field` writes."""
    contract = load(discover_project_root())
    record = examples(contract)["object-manufacturer-part.json"][1]
    fields = [item if item["field_id"] != field["field_id"] else field for item in record["fields"]]
    planned = plan_import(
        open_package(_sealed({**record, "fields": fields}), contract),
        contract,
        load_profiles(discover_project_root()),
        package_producer="third-instance",
        same_producer=False,
        record_id=archive_id("record"),
        fetch_id=archive_id("fetch"),
        inactive=frozenset(),
        known=lambda *_: False,
        waits=lambda *_: False,
    )
    (found,) = (
        row.delivery
        for _, rows in planned.objects
        for row in rows
        if row.delivery.statements[0].field_id == field["field_id"]
    )
    evidence = {
        "fetched_at": FETCHED,
        "locator": found.statements[0].locator,
        "origin_uri": found.origin_uri,
        "rights": found.rights,
    }
    own = {"claim_key": sample_key("claim", "local"), "source_version_id": "a" * 64}
    return _provenance(own, evidence)


def _field(**provenance: str) -> dict[str, Any]:
    record = examples(load(discover_project_root()))["object-manufacturer-part.json"][1]
    field = next(item for item in record["fields"] if item["field_id"] == "part.package_code")
    return {**field, "provenance": {**field["provenance"], **provenance}}


def test_an_import_and_an_export_state_the_reference_of_the_first_producer() -> None:
    stated = {
        "producer_instance_id": "other-instance",
        "claim_key": sample_key("claim", "foreign"),
        "record_version": "7",
    }
    # The package comes from a third instance, which passes the claim on.
    exported = _imported(_field(**stated))
    assert {name: exported[name] for name in REFERENCE} == stated
