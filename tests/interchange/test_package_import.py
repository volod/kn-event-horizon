"""Package import refuses a forbidden licence and upgrades an older package before use."""

import hashlib
from pathlib import Path

import pytest

from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.evidence.ranking import RankTable
from kn.interchange.errors import InterchangeError
from kn.interchange.evolution.chain import load_chain
from kn.interchange.evolution.model import UpgradeChain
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
from tests.interchange.builders import FETCHED, ORG, PART, attribute, not_stated, stated
from tests.interchange.supply_package import PRODUCER, supply_package
from tests.supply.fixtures import PART as SUPPLY_PART

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "interchange" / "evolution"
_DIGEST = "a" * 64


def test_interchange_package_source_ranks_as_first_party() -> None:
    assert PACKAGE_SOURCE_ID == "interchange:package"
    assert RankTable().rank(PACKAGE_SOURCE_ID, "part.mpn") == "first_party"


def test_export_reads_claim_key_and_version_from_the_locator() -> None:
    claim_key = "a" * 64
    evidence = {
        "fetched_at": FETCHED,
        "locator": f"claim:{claim_key}/fixture-1/permitted",
        "origin_uri": "urn:kn:supply:manufacturer_parts",
        "rights": "owner_private",
    }
    claim = {"claim_key": "b" * 64, "source_version_id": "version-event"}
    found = _provenance(claim, evidence)
    assert found["claim_key"] == claim_key
    assert found["record_version"] == "fixture-1"
    assert found["licence"] == "owner_private"


def test_not_stated_field_is_omitted_from_the_plan() -> None:
    contract = load(discover_project_root())
    opened = open_package(_sealed(_part(contract)), contract, _chain())
    planned = plan_import(
        opened,
        contract,
        load_profiles(),
        package_producer=PRODUCER,
        same_producer=True,
        record_id=_DIGEST,
        fetch_id=_DIGEST,
        inactive=frozenset(),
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


def test_newer_major_is_refused() -> None:
    payload = _legacy(_part(load(discover_project_root())), "1.0.0")
    with pytest.raises(InterchangeError, match="refuse a newer major version"):
        open_package(payload, load(discover_project_root()), _chain())


def test_older_package_renames_part_mpn_code() -> None:
    contract = load(discover_project_root())
    record = _part(contract)
    record["contract_version"] = "0.0.1"
    record["fields"][0]["field_id"] = "part.mpn_code"
    opened = open_package(_legacy(record, "0.0.1"), contract, load_chain(_FIXTURES / "chain.json"))
    field_ids = [field["field_id"] for field in opened.records[0]["fields"]]
    assert "part.mpn" in field_ids
    assert "part.mpn_code" not in field_ids
    assert opened.records[0]["contract_version"] == CONTRACT_VERSION


def test_newer_minor_extension_is_reported_and_not_kept() -> None:
    contract = load(discover_project_root())
    record = _part(contract)
    record["fields"].append({"change": "added", "field_id": "part.future_code", "value": "later"})
    opened = open_package(_legacy(record, "0.2.0"), contract, _chain())
    assert opened.extensions == ("part.future_code",)
    field_ids = [field["field_id"] for field in opened.records[0]["fields"]]
    assert "part.future_code" not in field_ids


def test_newer_minor_record_of_an_unknown_class_is_reported_and_not_kept() -> None:
    contract = load(discover_project_root())
    future = {"class": "core.future_class", "fields": [], "kn_id": ORG}
    payload = _legacy(_part(contract), "0.2.0", extra=future)
    opened = open_package(payload, contract, _chain())
    assert [record["class"] for record in opened.records] == ["core.manufacturer_part"]
    assert opened.extensions == ("class:core.future_class",)
    with pytest.raises(InterchangeError, match="use a known class"):
        current = _legacy(_part(contract), CONTRACT_VERSION, extra=future, digest=contract.digest)
        open_package(current, contract, _chain())


def test_supply_fixture_package_opens() -> None:
    contract = load(discover_project_root())
    built = supply_package(contract)
    tables = {table.name for table in supply_contract().tables}
    assert built.tables == tables
    assert built.accepted == built.cells
    assert built.cells > 0
    try:
        opened = open_package(_sealed(*built.records), contract, _chain())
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


def _legacy(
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


def _chain() -> UpgradeChain:
    root = discover_project_root()
    return load_chain(root / "contracts" / "interchange" / "upgrades" / "chain.json")


def _archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
