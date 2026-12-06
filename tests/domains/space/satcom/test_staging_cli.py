"""The SATCOM CLI imports configured local ZIPs and verified staged bytes."""

import json
import logging
from pathlib import Path
from zipfile import ZipFile

import pytest

from kn import cli
from kn.contracts.model import Contract
from kn.domains.space.satcom import operations
from kn.domains.space.satcom.package import Package


def test_configured_zip_import_can_read_directly_or_use_verified_stage(
    tmp_path: Path,
    source_package: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    archive = tmp_path / "input.zip"
    with ZipFile(archive, "w") as zipped:
        for path in sorted(source_package.rglob("*")):
            if path.is_file():
                zipped.write(path, path.relative_to(source_package).as_posix())
    (tmp_path / ".env").write_text(
        "KN_SATCOM_SOURCE=input.zip\nKN_RAW_ARCHIVE_DIR=raw\nDATA_DIR=runtime\n",
        encoding="ascii",
    )
    for setting in ("KN_SATCOM_SOURCE", "KN_RAW_ARCHIVE_DIR", "DATA_DIR"):
        monkeypatch.delenv(setting, raising=False)
    monkeypatch.setattr(operations, "discover_project_root", lambda: tmp_path)
    caplog.set_level(logging.INFO, logger="kn.operator")

    def load(package: Package, contract: Contract, data_dir: Path) -> dict[str, object]:
        assert data_dir == tmp_path / "runtime"
        assert package.files["source-note.txt"] == (source_package / "source-note.txt").read_bytes()
        return {"status": "already_imported", "import_id": package.import_id}

    monkeypatch.setattr(operations, "_load", load)
    args = ["--json", "space", "satcom"]
    assert cli.main([*args, "import"]) == 0
    direct = json.loads(caplog.records[-1].message)
    assert cli.main([*args, "import", "--staged"]) == 1
    assert json.loads(caplog.records[-1].message)["error"]["reason"] == "stage_missing"
    assert cli.main([*args, "fetch"]) == 0
    result = json.loads(caplog.records[-1].message)
    assert result["status"] == "success"
    assert result["import_id"] == direct["import_id"]
    archive.unlink()
    assert cli.main([*args, "import", "--staged"]) == 0
    assert json.loads(caplog.records[-1].message) == {
        "status": "already_imported",
        "import_id": result["import_id"],
    }
