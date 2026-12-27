"""Package import refuses a forbidden licence and another contract version before use."""

import hashlib
import json
from bisect import bisect_left
from datetime import datetime
from pathlib import Path

import pytest

from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.evidence.model import Evidence
from kn.evidence.ranking import RankTable
from kn.interchange.claim_reference import locator
from kn.interchange.errors import InterchangeError
from kn.interchange.export.query import _provenance
from kn.interchange.import_identity import load_profiles
from kn.interchange.import_load import plan_import
from kn.interchange.import_model import PACKAGE_SOURCE_ID
from kn.interchange.import_read import open_package, seal_package
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.interchange.model import CONTRACT_VERSION, EXCLUSION_REASONS, InterchangeContract
from kn.interchange.package_files import LOSS_NAME, MANIFEST_NAME, zip_members
from kn.quality.project_root import discover_project_root
from kn.supply.contract import supply_contract
from tests.interchange.builders import (
    FETCHED,
    ORG,
    PART,
    attribute,
    examples,
    not_stated,
    stated,
)
from tests.interchange.supply_package import PRODUCER, supply_package
from tests.sample_keys import archive_id, sample_key
from tests.supply.fixtures import PART as SUPPLY_PART

_DIGEST = "a" * 64


def test_interchange_package_source_ranks_as_first_party() -> None:
    assert PACKAGE_SOURCE_ID == "interchange:package"
    assert RankTable().rank(PACKAGE_SOURCE_ID, "part.mpn") == "first_party"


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


def test_not_stated_field_is_omitted_from_the_plan() -> None:
    contract = load(discover_project_root())
    opened = open_package(_sealed(_part(contract)), contract)
    planned = plan_import(
        opened,
        contract,
        load_profiles(),
        package_producer=PRODUCER,
        same_producer=True,
        record_id=archive_id("record"),
        fetch_id=archive_id("fetch"),
        inactive=frozenset(),
        known=lambda *_: False,
        waits=lambda *_: False,
    )
    deliveries = [row for _profile, rows in planned.objects for row in rows]
    assert len(deliveries) == 1
    assert deliveries[0].delivery.statements[0].field_id == "part.mpn"


def test_forbidden_package_is_refused_before_the_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _archive(tmp_path, monkeypatch)
    path = tmp_path / "forbidden.zip"
    path.write_bytes(_sealed(_part(load(discover_project_root())), rights="forbidden"))
    with pytest.raises(InterchangeError, match="refuse a forbidden licence"):
        import_package(path, tmp_path / "data")
    assert not (tmp_path / "archive").exists()


def test_forbidden_field_licence_is_refused_before_the_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _archive(tmp_path, monkeypatch)
    contract = load(discover_project_root())
    record = _part(contract)
    record["fields"][0]["provenance"]["licence"] = "forbidden"
    path = tmp_path / "field.zip"
    path.write_bytes(_sealed(record))
    with pytest.raises(InterchangeError, match="refuse a forbidden licence"):
        import_package(path, tmp_path / "data")
    assert not (tmp_path / "archive").exists()


@pytest.mark.parametrize(
    ("version", "hint"),
    [("1.0.0", "refuse a newer major version"), ("0.0.1", "refuse an older version")],
)
def test_another_major_or_older_version_is_refused(version: str, hint: str) -> None:
    contract = load(discover_project_root())
    with pytest.raises(InterchangeError) as error:
        open_package(_at_version(_part(contract), version), contract)
    assert (error.value.rule, error.value.hint) == ("version", hint)
    assert version not in str(error.value)


def test_a_malformed_field_of_a_newer_minor_is_refused() -> None:
    contract = load(discover_project_root())
    record = _part(contract)
    record["fields"].append({"change": "added", "value": "later"})
    with pytest.raises(InterchangeError):
        open_package(_at_version(record, "0.2.0"), contract)


def test_newer_minor_extension_is_reported_and_not_kept() -> None:
    contract = load(discover_project_root())
    record = _part(contract)
    record["fields"].append({"change": "added", "field_id": "part.future_code", "value": "later"})
    opened = open_package(_at_version(record, "0.2.0"), contract)
    assert opened.extensions == ("part.future_code",)
    field_ids = [field["field_id"] for field in opened.records[0]["fields"]]
    assert "part.future_code" not in field_ids


def test_newer_minor_record_of_an_unknown_class_is_reported_and_not_kept() -> None:
    contract = load(discover_project_root())
    future = {"class": "core.future_class", "fields": [], "kn_id": ORG}
    payload = _at_version(_part(contract), "0.2.0", extra=future)
    opened = open_package(payload, contract)
    assert [record["class"] for record in opened.records] == ["core.manufacturer_part"]
    assert opened.extensions == ("class:core.future_class",)
    with pytest.raises(InterchangeError, match="use a known class"):
        current = _at_version(
            _part(contract), CONTRACT_VERSION, extra=future, digest=contract.digest
        )
        open_package(current, contract)


def test_supply_fixture_package_opens() -> None:
    contract = load(discover_project_root())
    built = supply_package(contract)
    tables = {table.name for table in supply_contract().tables}
    assert built.tables == tables
    assert built.accepted == built.cells
    assert built.cells > 0
    try:
        opened = open_package(_sealed(*built.records), contract)
    except InterchangeError as error:
        hints = [f"{item.path}: {item.hint}" for item in error.diagnostics[:8]]
        raise AssertionError("; ".join(hints)) from error
    part = next(record for record in opened.records if record.get("kn_id") == SUPPLY_PART)
    reasons = {field.get("missing_reason") for field in part["fields"]}
    assert "not_disclosed" in reasons
    assert any(field["field_id"] == "part.description_short" for field in part["fields"])


def _part(contract: InterchangeContract) -> dict[str, object]:
    return {
        "class": "core.manufacturer_part",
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


def _at_version(
    record: dict[str, object],
    version: str,
    *,
    extra: dict[str, object] | None = None,
    digest: str = _DIGEST,
) -> bytes:
    body = dict(record)
    lines = [body] if extra is None else [body, extra]
    line = "".join(canonical(item) + "\n" for item in lines).encode("ascii")
    path = "classes/core.manufacturer_part.jsonl"
    loss = artifact_json({"contract_version": version, "items": []}).encode("ascii")
    manifest = {
        "as_of": FETCHED,
        "contract_digest": digest,
        "contract_version": version,
        "counts": {"files": 1, "records": len(lines)},
        "excluded_counts": [{"count": 0, "reason": reason} for reason in EXCLUSION_REASONS],
        "files": [
            {
                "class": "core.manufacturer_part",
                "count": len(lines),
                "media_type": "application/x-ndjson",
                "path": path,
                "sha256": hashlib.sha256(line).hexdigest(),
            }
        ],
        "generator_digest": _DIGEST,
        "kind": "full",
        "loss_report_sha256": hashlib.sha256(loss).hexdigest(),
        "producer_instance_id": PRODUCER,
        "rights": {"basis": "snapshot", "holder": "owner", "profile": "permitted"},
        "scope": {"classes": ["core.manufacturer_part"], "filters": []},
        "watermark": None,
    }
    return zip_members(
        {path: line, LOSS_NAME: loss, MANIFEST_NAME: artifact_json(manifest).encode("ascii")}
    )


def _archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))


def _provenance_with(**changes: str) -> dict[str, object]:
    record = examples(load(discover_project_root()))["object-manufacturer-part.json"][1]
    record = json.loads(json.dumps(record))
    for field in record["fields"]:
        if "provenance" in field:
            field["provenance"].update(changes)
    return record


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        ({"fetched_at": "1969-12-31T23:59:59Z"}, "key.day"),
        ({"fetched_at": "2149-06-07T00:00:00Z"}, "key.day"),
        ({"origin_uri": "https://example.com/" + "a" * 70_000}, "key.size"),
    ],
)
def test_a_provenance_that_derives_no_key_is_refused_before_anything_is_stored(
    changes: dict[str, str], rule: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An archived package that has no evidence key would stop every later rebuild."""
    archive = tmp_path / "archive"
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(archive))
    path = tmp_path / "package.zip"
    path.write_bytes(_sealed(_provenance_with(**changes)))
    with pytest.raises(InterchangeError) as refused:
        import_package(path, tmp_path / "data")
    assert {item.rule for item in refused.value.diagnostics} == {rule}
    assert not archive.exists() and not (tmp_path / "data").exists()


@pytest.mark.parametrize("at", ["1970-01-01T00:00:00Z", "2149-06-06T23:59:59Z"])
def test_the_first_and_last_day_of_a_key_are_accepted(at: str) -> None:
    contract = load(discover_project_root())
    assert open_package(_sealed(_provenance_with(fetched_at=at)), contract).records


@pytest.mark.parametrize("letter", ["a", "\u0444"])
def test_the_longest_accepted_provenance_has_an_evidence_key(letter: str) -> None:
    contract = load(discover_project_root())
    prefix = "https://example.com/"
    width = len(json.dumps(letter)) - 2

    def accepted(count: int) -> bool:
        payload = _sealed(_provenance_with(origin_uri=prefix + letter * count))
        try:
            return bool(open_package(payload, contract).records)
        except InterchangeError:
            return False

    count = bisect_left(range(66_000 // width), True, key=lambda count: not accepted(count)) - 1
    assert count * width > 60_000
    (record,) = open_package(
        _sealed(_provenance_with(origin_uri=prefix + letter * count)), contract
    ).records
    stated = record["fields"][0]["provenance"]
    longest = Evidence(
        source_id=PACKAGE_SOURCE_ID,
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
