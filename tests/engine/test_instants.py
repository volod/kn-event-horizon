"""A package that states a time outside the calendar is refused before the archive exists."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from kn.archive import Archive
from kn.archive.model import BatchKey
from kn.contracts import Contract, Field, load_contract
from kn.engine.packages import relational
from kn.engine.packages.cells import cell
from kn.engine.packages.files import PackageError, snapshot_identity
from kn.engine.packages.profile import PackageProfile
from kn.engine.packages.runner import _commit
from tests.engine.test_package_layout import FIXTURE, PACKAGE
from tests.instants import LIMITS, OUTSIDE

SOURCE = "space:fixture-gauges"
HEADERS = ["id", "label", "height", "read_at"]
READ_AT = Field("read_at", "space.fixture.gauges.read_at", "timestamp", True, False)


@pytest.fixture
def timed_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Contract:
    """The gauges dataset with a column that states when each gauge was read."""
    document = json.loads((FIXTURE.parent / "gauges-contract.json").read_bytes())
    (table,) = document["schema"]
    table["properties"].append(
        {
            "name": READ_AT.name,
            "logicalType": "timestamp",
            "required": True,
            "customProperties": [{"property": "kn.fieldId", "value": READ_AT.field_id}],
        }
    )
    review = next(
        item["value"]
        for item in table["customProperties"]
        if item["property"] == "kn.humanVerification"
    )
    review["recordFields"].append(READ_AT.field_id)
    path = tmp_path / "gauges-contract.json"
    path.write_text(json.dumps(document), encoding="ascii")
    contract = load_contract(path)
    monkeypatch.setattr(relational, "deployed_contracts", lambda: (contract,))
    return contract


def _commit_package(contract: Contract, root: Path, read_at: str) -> list[object]:
    """Prepare and archive a package of one gauge as a source run does; return its read times."""
    member, readme = PACKAGE["expected_files"]
    config = {
        "identity": {"source_id": SOURCE},
        "access": {
            "method": "bulk_file",
            "package": {**PACKAGE, "expected_files": [{**member, "headers": HEADERS}, readme]},
        },
        "parse": {
            "entry_point": "kn.domains.space.gauges:adapter",
            "schema_fingerprint": contract.digest,
        },
        "raw": {"format": "blob", "retention_days": 30, "redistribution": "forbidden"},
        "cursor": {"strategy": "snapshot_hash"},
        "approval": {"state": "enabled"},
    }
    adapter = relational.csv_adapter(contract.contract_id, lambda: "fixture")
    text = f"{';'.join(HEADERS)}\nA;first;1.20;{read_at}\n"
    files = {"readme.txt": b"", "data/gauges.csv": text.encode("ascii")}
    package = _commit(
        Archive(root),
        BatchKey(domain="space", source_id=SOURCE, run_id="run-1", batch_id="snapshot"),
        PackageProfile.from_config(config),
        adapter,
        adapter.configure(config),
        "c" * 64,
        files,
        snapshot_identity(files),
    )
    assert isinstance(package.projection, relational.CsvProjection)
    return [row["read_at"] for row in package.projection.package.rows["gauges"]]


@pytest.mark.parametrize("value", OUTSIDE)
def test_a_package_outside_the_calendar_is_refused_before_the_archive(
    timed_contract: Contract, tmp_path: Path, value: str
) -> None:
    root = tmp_path / "archive"
    with pytest.raises(PackageError, match="dataset_rows"):
        _commit_package(timed_contract, root, value)
    assert not root.exists()


@pytest.mark.parametrize("value", LIMITS)
def test_a_package_keeps_the_first_and_last_instants_as_stated(
    timed_contract: Contract, tmp_path: Path, value: str
) -> None:
    root = tmp_path / "archive"
    (read_at,) = _commit_package(timed_contract, root, value)
    assert isinstance(read_at, datetime)
    assert read_at.isoformat() == value.replace("Z", "+00:00")
    assert Archive(root).verify()["captures"] == 1


@pytest.mark.parametrize("value", OUTSIDE)
def test_a_cell_names_the_calendar_and_not_the_offset(value: str) -> None:
    with pytest.raises(ValueError, match="outside the calendar"):
        cell(READ_AT, value)
    with pytest.raises(ValueError, match="explicit UTC offset"):
        cell(READ_AT, value[:19])
