"""Verification reads every package member and refuses an unverifiable package."""

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from kn.contracts.exports import artifact_json
from kn.interchange import package_files
from kn.interchange.errors import InterchangeError
from kn.interchange.export.package import verify_bytes, verify_package
from kn.interchange.load import load
from kn.interchange.model import InterchangeContract
from kn.interchange.package_files import LOSS_NAME, MANIFEST_NAME, read_members, zip_members
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import FETCHED, ORG, PART, attribute, stated
from tests.interchange.sealing import seal_package
from tests.interchange.supply_package import PRODUCER

_CLASS_FILE = "classes/core.manufacturer_part.jsonl"


def test_a_class_file_missing_from_the_manifest_is_refused() -> None:
    contract = _contract()
    members = read_members(_sealed(contract))
    manifest = _manifest(members)
    manifest["files"] = []
    manifest["counts"] = {"files": 0, "records": 0}
    manifest["scope"] = {"classes": [], "filters": []}
    payload = _rezip(members, manifest)
    with pytest.raises(InterchangeError, match="list each package file once"):
        verify_bytes(payload, contract)


def test_an_extra_member_is_refused() -> None:
    contract = _contract()
    members = read_members(_sealed(contract))
    members["notes.txt"] = b"not a package file\n"
    payload = zip_members(members)
    with pytest.raises(InterchangeError, match="list each package file once"):
        verify_bytes(payload, contract)


def test_a_file_count_that_disagrees_with_its_lines_is_refused() -> None:
    contract = _contract()
    members = read_members(_sealed(contract))
    manifest = _manifest(members)
    manifest["files"][0]["count"] = 2
    manifest["counts"]["records"] = 2
    payload = _rezip(members, manifest)
    with pytest.raises(InterchangeError, match="count the records"):
        verify_bytes(payload, contract)


def test_a_corrupt_member_is_a_package_diagnostic(tmp_path: Path) -> None:
    contract = _contract()
    payload = bytearray(_sealed(contract))
    offset = bytes(payload).index(b'"class":"core.manufacturer_part"')
    payload[offset + 2] ^= 0x01
    with pytest.raises(InterchangeError, match="refuse an incomplete package"):
        verify_bytes(bytes(payload), contract)
    path = tmp_path / "corrupt.zip"
    path.write_bytes(bytes(payload))
    with pytest.raises(InterchangeError):
        verify_package(path, contract)


def test_a_record_line_that_is_not_utf8_is_a_package_diagnostic() -> None:
    contract = _contract()
    members = read_members(_sealed(contract))
    members[_CLASS_FILE] = b'{"class": "\xff"}\n'
    manifest = _manifest(members)
    manifest["files"][0]["sha256"] = hashlib.sha256(members[_CLASS_FILE]).hexdigest()
    payload = _rezip(members, manifest)
    with pytest.raises(InterchangeError, match="use UTF-8 JSON"):
        verify_bytes(payload, contract)


def test_a_member_larger_than_the_limit_is_refused_before_it_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract = _contract()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST_NAME, b"{}")
        archive.writestr(_CLASS_FILE, b"0" * 4096)
    monkeypatch.setattr(package_files, "MAX_UNPACKED_BYTES", 1024)
    with pytest.raises(InterchangeError, match="refuse an oversized package"):
        verify_bytes(buffer.getvalue(), contract)


def _sealed(contract: InterchangeContract) -> bytes:
    record = {
        "class": "core.manufacturer_part",
        "contract_version": contract.version,
        "fields": [stated("part.mpn", "added", value="LM358DR")],
        "identifiers": [],
        "identity_attributes": [
            attribute(contract, "core.manufacturer_part", "part.manufacturer", ORG),
            attribute(contract, "core.manufacturer_part", "part.mpn", "LM358DR"),
        ],
        "kn_id": PART,
        "lifecycle": {"redirects": [], "state": "active"},
    }
    return seal_package((record,), contract, producer=PRODUCER, as_of=FETCHED)


def _manifest(members: dict[str, bytes]) -> dict[str, Any]:
    parsed = json.loads(members[MANIFEST_NAME])
    assert isinstance(parsed, dict)
    return parsed


def _rezip(members: dict[str, bytes], manifest: dict[str, Any]) -> bytes:
    updated = dict(members)
    loss = updated[LOSS_NAME]
    manifest["loss_report_sha256"] = hashlib.sha256(loss).hexdigest()
    updated[MANIFEST_NAME] = artifact_json(manifest).encode("ascii")
    return zip_members(updated)


def _contract() -> InterchangeContract:
    return load(discover_project_root())


def test_a_record_line_with_a_duplicate_key_is_refused() -> None:
    contract = _contract()
    members = read_members(_sealed(contract))
    line = members[_CLASS_FILE].rstrip(b"\n")
    members[_CLASS_FILE] = line[:-1] + b',"kn_id":"' + ORG.encode("ascii") + b'"}\n'
    manifest = _manifest(members)
    manifest["files"][0]["sha256"] = hashlib.sha256(members[_CLASS_FILE]).hexdigest()
    payload = _rezip(members, manifest)
    with pytest.raises(InterchangeError, match="remove duplicate mapping keys"):
        verify_bytes(payload, contract)


def test_an_object_listed_twice_is_refused() -> None:
    contract = _contract()
    members = read_members(_sealed(contract))
    line = members[_CLASS_FILE]
    members[_CLASS_FILE] = line + line.replace(b"LM358DR", b"LM358DT", 1)
    manifest = _manifest(members)
    manifest["files"][0]["sha256"] = hashlib.sha256(members[_CLASS_FILE]).hexdigest()
    manifest["files"][0]["count"] = 2
    manifest["counts"]["records"] = 2
    payload = _rezip(members, manifest)
    with pytest.raises(InterchangeError, match="list each object once for each class"):
        verify_bytes(payload, contract)


@pytest.mark.parametrize("name", ["contract_version", "contract_digest"])
def test_a_package_of_another_contract_is_refused(name: str) -> None:
    contract = _contract()
    members = read_members(_sealed(contract))
    manifest = _manifest(members)
    manifest[name] = "0.0.1" if name == "contract_version" else "f" * 64
    with pytest.raises(InterchangeError) as refused:
        verify_bytes(_rezip(members, manifest), contract)
    assert refused.value.rule == "version"
