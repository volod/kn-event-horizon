"""The records of a package that verification accepts, and what their provenance can hold."""

import json
from bisect import bisect_left
from datetime import datetime

import pytest

from kn.evidence.model import Evidence
from kn.interchange.claim_reference import locator
from kn.interchange.errors import InterchangeError
from kn.interchange.export.package import verify_bytes
from kn.interchange.export.query import _provenance
from kn.interchange.load import load
from kn.interchange.model import CONTRACT_VERSION, InterchangeContract
from kn.quality.project_root import discover_project_root
from kn.supply.contract import supply_contract
from tests.interchange.builders import (
    FETCHED,
    ORG,
    PART,
    attribute,
    examples,
    held,
    not_stated,
    stated,
)
from tests.interchange.sealing import read_records, seal_package
from tests.interchange.supply_package import PRODUCER, supply_package
from tests.sample_keys import archive_id, sample_key
from tests.supply.fixtures import PART as SUPPLY_PART


def _part(contract: InterchangeContract) -> dict[str, object]:
    return {
        "class": "core.manufacturer_part",
        "classes": [held("core.manufacturer_part")],
        "contract_version": CONTRACT_VERSION,
        "fields": [
            stated("part.mpn", "added", value="LM358DR"),
            not_stated("physical.height"),
        ],
        "identifiers": [],
        "identity_attributes": [
            attribute(contract, "core.manufacturer_part", "part.manufacturer", ORG),
            attribute(contract, "core.manufacturer_part", "part.mpn", "LM358DR"),
        ],
        "kn_id": PART,
        "lifecycle": {"redirects": [], "state": "active"},
    }


def _sealed(*records: dict[str, object], rights: str = "permitted") -> bytes:
    return seal_package(
        records, load(discover_project_root()), producer=PRODUCER, as_of=FETCHED, rights=rights
    )


def _provenance_with(**changes: str) -> dict[str, object]:
    record = examples(load(discover_project_root()))["object-manufacturer-part.json"][1]
    record = json.loads(json.dumps(record))
    for field in record["fields"]:
        if "provenance" in field:
            field["provenance"].update(changes)
    return record


def test_export_reads_claim_key_and_version_from_the_locator() -> None:
    claim_key = sample_key("claim")
    evidence = {
        "fetched_at": FETCHED,
        "locator": f"claim:other/{claim_key}/fixture-1/permitted",
        "origin_uri": "urn:kn:supply:manufacturer_parts",
        "rights": "owner_private",
    }
    claim = {"claim_key": sample_key("claim", "own"), "source_version_id": "version-event"}
    found = _provenance(claim, evidence)
    assert found["claim_key"] == claim_key
    assert found["producer_instance_id"] == "other"
    assert found["record_version"] == "fixture-1"
    assert found["licence"] == "owner_private"


def test_a_package_carries_every_column_of_the_supply_fixtures() -> None:
    contract = load(discover_project_root())
    built = supply_package(contract)
    tables = {table.name for table in supply_contract().tables}
    assert built.tables == tables
    assert built.accepted == built.cells
    assert built.cells > 0
    try:
        opened = read_records(_sealed(*built.records), contract)
    except InterchangeError as error:
        hints = [f"{item.path}: {item.hint}" for item in error.diagnostics[:8]]
        raise AssertionError("; ".join(hints)) from error
    part = next(record for record in opened if record.get("kn_id") == SUPPLY_PART)
    reasons = {field.get("missing_reason") for field in part["fields"]}
    assert "not_disclosed" in reasons
    assert any(field["field_id"] == "part.description_short" for field in part["fields"])


@pytest.mark.parametrize("at", ["1970-01-01T00:00:00Z", "2149-06-06T23:59:59Z"])
def test_the_first_and_last_day_of_a_key_are_accepted(at: str) -> None:
    contract = load(discover_project_root())
    assert read_records(_sealed(_provenance_with(fetched_at=at)), contract)


@pytest.mark.parametrize("letter", ["a", "\u0444"])
def test_the_longest_accepted_provenance_has_an_evidence_key(letter: str) -> None:
    contract = load(discover_project_root())
    prefix = "https://example.com/"
    width = len(json.dumps(letter)) - 2

    def accepted(count: int) -> bool:
        payload = _sealed(_provenance_with(origin_uri=prefix + letter * count))
        try:
            return bool(read_records(payload, contract))
        except InterchangeError:
            return False

    count = bisect_left(range(66_000 // width), True, key=lambda count: not accepted(count)) - 1
    assert count * width > 60_000
    (record,) = read_records(
        _sealed(_provenance_with(origin_uri=prefix + letter * count)), contract
    )
    stated = record["fields"][0]["provenance"]
    longest = Evidence(
        source_id="fixture:package",
        fetch_id=archive_id("fetch"),
        archive_record_id=archive_id("record"),
        origin_uri=stated["origin_uri"],
        fetched_at=datetime.fromisoformat(stated["fetched_at"]),
        locator_kind="json_pointer",
        locator=locator(stated),
        rights="owner_private",
        code_digest="a" * 64,
        contract_digest="a" * 64,
        recorded_at=datetime.fromisoformat(stated["fetched_at"]),
    )
    assert longest.key.startswith("evidence-")


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        ({"fetched_at": "1969-12-31T23:59:59Z"}, "key.day"),
        ({"fetched_at": "2149-06-07T00:00:00Z"}, "key.day"),
        ({"origin_uri": "https://example.com/" + "a" * 70_000}, "key.size"),
    ],
)
def test_a_provenance_that_derives_no_key_is_refused(changes: dict[str, str], rule: str) -> None:
    with pytest.raises(InterchangeError) as refused:
        verify_bytes(_sealed(_provenance_with(**changes)), load(discover_project_root()))
    assert {item.rule for item in refused.value.diagnostics} == {rule}
