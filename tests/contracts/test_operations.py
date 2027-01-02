"""Normal CLI paths and secret-safe failures with local database projections."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from jsonschema import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from kn import cli
from kn.contracts import load_contract
from kn.contracts.sqlalchemy import metadata
from kn.domains.space.satcom import SATCOM_CONTRACT
from kn.domains.space.satcom import operations as satcom_operations

# The default generated/ output is exercised in an isolated working directory.


def test_import_command_archives_and_is_idempotent(
    source_package: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = sa.create_engine("sqlite://")
    contract = load_contract(SATCOM_CONTRACT)
    metadata(contract, "").create_all(engine)
    monkeypatch.setattr(satcom_operations, "engine_from_env", lambda role="reader": engine)
    monkeypatch.setattr(satcom_operations, "verify_contracts", lambda *a: None)
    # PostgreSQL review coordination is exercised by the committed CLI integration test.
    monkeypatch.setattr(satcom_operations.review_store, "lock", lambda _connection: None)
    monkeypatch.setattr(satcom_operations.review_store, "replay", lambda *_args, **_kwargs: ())
    real_import = satcom_operations.import_package
    monkeypatch.setattr(
        satcom_operations, "import_package", lambda c, p, m: real_import(c, p, m, "")
    )
    # Keep the in-memory database alive across command invocations.
    monkeypatch.setattr(engine, "dispose", lambda: None)
    arguments = [
        "space",
        "satcom",
        "import",
        str(source_package),
        "--data-dir",
        str(tmp_path / "data"),
    ]
    assert cli.main(arguments) == 0
    assert cli.main(arguments) == 0
    assert len(list((tmp_path / "data" / "satcom-import").glob("*/manifest.json"))) == 1


@pytest.mark.parametrize(
    "error",
    [SQLAlchemyError("private-password"), ValidationError("bad contract"), ValueError("bad input")],
)
def test_command_failures_are_actionable_and_secret_safe(
    error: Exception, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def fail(*args: object) -> None:
        raise error

    monkeypatch.setattr(cli, "database_operation", fail)
    assert cli.main(["db", "verify"]) == 1
    assert "private-password" not in caplog.text
