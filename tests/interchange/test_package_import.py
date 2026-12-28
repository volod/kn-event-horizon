"""Package import refuses a forbidden licence and another contract version before use."""

import hashlib
from pathlib import Path

import pytest

from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.evidence.ranking import RankTable
from kn.identity.profiles import load_profiles
from kn.interchange.errors import InterchangeError
from kn.interchange.import_load import plan_import
from kn.interchange.import_read import open_package
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.interchange.model import CONTRACT_VERSION, EXCLUSION_REASONS
from kn.interchange.package_files import LOSS_NAME, MANIFEST_NAME, zip_members
from kn.interchange.package_records import PACKAGE_SOURCE_ID
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import (
    FETCHED,
    ORG,
)
from tests.interchange.supply_package import PRODUCER
from tests.interchange.test_package_records import _part, _provenance_with, _sealed
from tests.sample_keys import archive_id

_DIGEST = "a" * 64


def test_interchange_package_source_ranks_as_first_party() -> None:
    assert PACKAGE_SOURCE_ID == "interchange:package"
    assert RankTable().rank(PACKAGE_SOURCE_ID, "part.mpn") == "first_party"


def test_not_stated_field_is_omitted_from_the_plan() -> None:
    contract = load(discover_project_root())
    opened = open_package(_sealed(_part(contract)), contract)
    planned = plan_import(
        opened,
        contract,
        load_profiles(discover_project_root()),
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
