"""A fixture `kn --json interchange export` writes one JSON document to stderr in a real process."""

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from kn import cli
from tests.e2e.support import run_cli
from tests.interchange.test_package_cli import _engine, _payload, _same_snapshot

# A real interpreter whose export reads the fixture snapshot instead of a database.
FIXTURE_PROGRAM = (
    "-c",
    "import sys; from tests.interchange.test_export_stream import fixture_main; "
    "sys.exit(fixture_main(sys.argv[1:]))",
)


def fixture_main(arguments: Sequence[str]) -> int:
    patch = pytest.MonkeyPatch()
    patch.setattr("kn.interchange.export.command.engine_from_env", _engine)
    patch.setattr("kn.interchange.export.command.read_snapshot", _same_snapshot)
    return cli.main(list(arguments))


def _export(data_dir: Path) -> list[str]:
    options = ["--data-dir", str(data_dir), "--producer", "fixture"]
    rights = ["--audience", "shared", "--permit", "CC0-1.0"]
    return ["--json", "interchange", "export", *options, *rights]


def test_a_json_interchange_export_writes_one_document(tmp_path: Path) -> None:
    outcome = run_cli(_export(tmp_path / "data"), program=FIXTURE_PROGRAM)
    assert outcome["exit_code"] == 0, outcome
    assert outcome["stdout"] == ""
    result = json.loads(str(outcome["stderr"]))
    assert Path(str(result["path"])).read_bytes() == _payload()
