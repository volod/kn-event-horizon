"""`kn interchange diff` text, JSON, and the undersized-bump exit."""

import json
import logging
from pathlib import Path

import pytest

from kn.cli import main
from kn.contracts.model import canonical
from kn.i18n import Translator
from kn.interchange.evolution.facts_model import AdapterProfile, SchemaSnapshot
from kn.interchange.evolution.model import ContractView, FieldView

_TEXT = Translator().text(
    "cli.interchange_diff",
    from_version="0.1.0",
    to_version="0.1.1",
    classification="breaking",
    required_bump="minor",
    actual_bump="patch",
)


def test_check_fails_an_undersized_bump(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    before, after = _pair(tmp_path)
    caplog.set_level(logging.INFO, logger="kn.operator")
    assert main(["interchange", "diff", str(before), str(after), "--check"]) == 1
    assert caplog.records[-1].message == _TEXT
    assert main(["--json", "interchange", "diff", str(before), str(after), "--check"]) == 1
    payload = json.loads(caplog.records[-1].message)
    assert payload["status"] == "undersized"
    assert payload["bump_ok"] is False
    assert payload["changes"][0]["change"] == "removal"


def test_json_schema_diff_reports_the_profile_class(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    before = tmp_path / "before.json"
    after = tmp_path / "after.json"
    profile = tmp_path / "profile.json"
    _write(before, _snapshot("name"))
    _write(after, _snapshot("title"))
    _write(profile, AdapterProfile.model_validate({"operations": [_mapped()]}))
    caplog.set_level(logging.INFO, logger="kn.operator")
    arguments = [
        "interchange",
        "diff",
        str(before),
        str(after),
        "--external",
        "--profile",
        str(profile),
    ]
    assert main(["--json", *arguments]) == 0
    payload = json.loads(caplog.records[-1].message)
    assert payload["classification"] == "breaking"
    assert payload["changes"][0]["change"] == "field_renamed"
    assert main(arguments) == 0
    assert caplog.records[-1].message == Translator().text(
        "cli.interchange_external",
        from_version=payload["from_version"],
        to_version=payload["to_version"],
        classification=payload["classification"],
    )


def _pair(tmp_path: Path) -> tuple[Path, Path]:
    before = tmp_path / "before.json"
    after = tmp_path / "after.json"
    _write(before, ContractView(version="0.1.0", fields={"part.note": _field()}))
    _write(after, ContractView(version="0.1.1", fields={}))
    return before, after


def _field() -> FieldView:
    return FieldView(value_kind="text", logical_type="string")


def _snapshot(wire_name: str) -> SchemaSnapshot:
    return SchemaSnapshot.model_validate(
        {
            "api_version": "570",
            "resources": [
                {
                    "resource": "part",
                    "operations": [
                        {
                            "operation": "list",
                            "method": "GET",
                            "path": "/api/part/",
                            "fields": [{"id": "name", "name": wire_name, "type": "string"}],
                        }
                    ],
                }
            ],
        }
    )


def _mapped() -> dict[str, object]:
    return {"resource": "part", "operation": "list", "fields": ["name"]}


def _write(path: Path, model: ContractView | SchemaSnapshot | AdapterProfile) -> None:
    path.write_text(canonical(model.model_dump(mode="json")), encoding="ascii")
