"""Package export and validation commands."""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path

import pytest

from kn.cli import main
from kn.evidence.ranking import Audience
from kn.interchange.export import build_package
from kn.interchange.export.model import Snapshot
from kn.interchange.load import load
from tests.interchange.test_package_export import _AUDIENCE, _snapshot

_ROOT = Path(__file__).parents[2]


def test_validate_reports_a_package(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "package.zip"
    path.write_bytes(_payload())
    caplog.set_level(logging.INFO, logger="kn.operator")
    assert main(["--json", "interchange", "validate", str(path)]) == 0
    reported = json.loads(caplog.records[-1].message)
    assert reported["status"] == "valid"
    assert reported["records"] == 4
    assert main(["interchange", "validate", str(path)]) == 0
    assert caplog.records[-1].message.startswith("Interchange package 0.1.0:")


def test_validate_rejects_a_truncated_package(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "package.zip"
    path.write_bytes(_payload()[:-1])
    caplog.set_level(logging.INFO, logger="kn.operator")
    assert main(["interchange", "validate", str(path)]) == 1


def test_export_publishes_from_a_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr("kn.interchange.export.command.engine_from_env", _engine)
    monkeypatch.setattr("kn.interchange.export.command.read_snapshot", _same_snapshot)
    caplog.set_level(logging.INFO, logger="kn.operator")
    code = main(
        [
            "--json",
            "interchange",
            "export",
            "--data-dir",
            str(tmp_path),
            "--producer",
            "fixture",
            "--audience",
            "shared",
            "--permit",
            "CC0-1.0",
        ]
    )
    assert code == 0
    reported = json.loads(caplog.records[-1].message)
    published = Path(str(reported["path"]))
    assert published.is_file()
    assert published.read_bytes() == _payload()


@pytest.mark.parametrize(
    "arguments", [["import", "package.zip"], ["export", "--since", "2026-03-01T00:00:00Z"]]
)
def test_kn_has_no_package_import_and_no_delta(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as refused:
        main(["interchange", *arguments])
    assert refused.value.code == 2
    assert capsys.readouterr().err.startswith("E_ARGUMENTS: invalid arguments for kn")


def _same_snapshot(_connection: object, _audience: Audience) -> Snapshot:
    return _snapshot()


def _payload() -> bytes:
    contract = load(_ROOT)
    return build_package(_snapshot(), contract, _AUDIENCE, producer_instance_id="fixture")


def _engine() -> object:
    return _Engine()


class _Engine:
    def connect(self) -> object:
        return nullcontext(_Connection())

    def dispose(self) -> None:
        return None


class _Connection:
    invalidated = False

    def execute(self, _statement: object) -> None:
        return None

    def execution_options(self, **_kwargs: object) -> "_Connection":
        return self

    @contextmanager
    def begin(self) -> Iterator[None]:
        yield
