"""Validation reads a package of a newer minor version, and refuses every other version."""

import hashlib
import json
from typing import Any

import pytest

from kn.cli import main
from kn.contracts.exports import artifact_json
from kn.contracts.model import canonical
from kn.interchange.errors import InterchangeError
from kn.interchange.export.package import verify_bytes
from kn.interchange.load import load
from kn.interchange.package_files import LOSS_NAME, MANIFEST_NAME, read_members, zip_members
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import ORG, held
from tests.interchange.test_package_records import _part, _sealed

CONTRACT = load(discover_project_root())
MINOR = "0.2.0"
FUTURE_FIELD = {"change": "added", "field_id": "part.future_code", "value": "later"}
FUTURE_CLASS = "core.future_class"
FUTURE_OBJECT = {
    "class": FUTURE_CLASS,
    "classes": [held(FUTURE_CLASS)],
    "kn_id": ORG,
    "lifecycle": {"state": "active"},
}


def _package(
    *fields: dict[str, Any],
    version: str = MINOR,
    future: tuple[dict[str, Any], ...] = (),
    **changes: Any,
) -> bytes:
    """A part with further fields, and records of a class of its own file, at this version."""
    part = _part(CONTRACT)
    members = read_members(_sealed(part))
    manifest = json.loads(members[MANIFEST_NAME])
    part |= {"contract_version": version, "fields": [*part["fields"], *fields]}
    (name,) = members.keys() - {MANIFEST_NAME, LOSS_NAME}
    members[name] = (canonical(part) + "\n").encode("ascii")
    if future:
        added = f"classes/{FUTURE_CLASS}.jsonl"
        members[added] = "".join(canonical(item) + "\n" for item in future).encode("ascii")
        entry = {**manifest["files"][0], "class": FUTURE_CLASS, "count": len(future), "path": added}
        manifest["files"].insert(0, entry)
        manifest["scope"]["classes"].insert(0, FUTURE_CLASS)
        manifest["counts"] = {"files": 2, "records": 1 + len(future)}
    for entry in manifest["files"]:
        entry["sha256"] = hashlib.sha256(members[entry["path"]]).hexdigest()
    loss = {"count": 1, "kind": "unrepresentable", "reason": "fixture"}
    items = [loss | {"field_id": FUTURE_FIELD["field_id"]}, loss | {"class": FUTURE_CLASS}]
    report = {"contract_version": version, "items": items}
    members[LOSS_NAME] = artifact_json(report).encode("ascii")
    manifest |= {
        "contract_digest": "a" * 64,
        "contract_version": version,
        "loss_report_sha256": hashlib.sha256(members[LOSS_NAME]).hexdigest(),
        **changes,
    }
    members[MANIFEST_NAME] = artifact_json(manifest).encode("ascii")
    return zip_members(members)


def test_the_fields_and_classes_of_a_newer_minor_are_reported() -> None:
    assert verify_bytes(_package(), CONTRACT)["extensions"] == []
    report = verify_bytes(_package(FUTURE_FIELD, FUTURE_FIELD, future=(FUTURE_OBJECT,)), CONTRACT)
    assert report == {
        "contract_version": MINOR,
        "extensions": [f"class:{FUTURE_CLASS}", "part.future_code"],
        "files": 2,
        "records": 2,
    }


def test_the_command_names_them(tmp_path: Any, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "package.zip"
    path.write_bytes(_package(FUTURE_FIELD))
    caplog.set_level("INFO", logger="kn.operator")
    assert main(["interchange", "validate", str(path)]) == 0
    assert caplog.messages[-1].splitlines() == [
        "Interchange package 0.2.0: 1 records, 1 files.",
        "Not known to this version: part.future_code.",
    ]


@pytest.mark.parametrize(
    ("version", "hint"),
    [
        ("1.0.0", "refuse a newer major version"),
        ("0.0.9", "refuse an older version"),
        ("later", "use a semantic version"),
    ],
)
def test_every_other_version_is_refused(version: str, hint: str) -> None:
    with pytest.raises(InterchangeError) as refused:
        verify_bytes(_package(version=version), CONTRACT)
    assert (refused.value.rule, refused.value.hint) == ("version", hint)
    assert version not in str(refused.value)


@pytest.mark.parametrize(
    ("fields", "changes", "hint"),
    [
        ([{"change": "added", "value": "later"}], {}, "include"),
        ([FUTURE_FIELD | {"field_id": "Part\nCode"}], {}, "use a permitted value"),
        ([], {"counts": {"files": 1, "records": 7}}, "count the records in the files"),
        ([], {"kind": "partial"}, "use a permitted value"),
    ],
)
def test_a_newer_minor_gets_the_other_checks(
    fields: list[dict[str, Any]], changes: dict[str, Any], hint: str
) -> None:
    with pytest.raises(InterchangeError) as refused:
        verify_bytes(_package(*fields, **changes), CONTRACT)
    assert any(item.hint.startswith(hint) for item in refused.value.diagnostics)


def test_an_object_of_an_unknown_class_is_listed_once() -> None:
    with pytest.raises(InterchangeError, match="list each object once for each class"):
        verify_bytes(_package(future=(FUTURE_OBJECT, FUTURE_OBJECT)), CONTRACT)


def test_the_present_version_knows_no_other_field_or_class() -> None:
    present = {"version": CONTRACT.version, "contract_digest": CONTRACT.digest}
    with pytest.raises(InterchangeError):
        verify_bytes(_package(FUTURE_FIELD, **present), CONTRACT)
    with pytest.raises(InterchangeError):
        verify_bytes(_package(future=(FUTURE_OBJECT,), **present), CONTRACT)
