"""The database commands name contract drift instead of blaming the input."""

import json
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa

from kn import cli
from kn.db import governance


@pytest.mark.parametrize(
    ("has_marker", "rule"), [(False, "contractBaseline"), (True, "contractDigest")]
)
def test_a_stale_database_reports_the_contract_rule_and_the_rebuild(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    has_marker: bool,
    rule: str,
) -> None:
    connection = MagicMock()
    connection.execute.return_value.mappings.return_value = []
    inspector = MagicMock()
    inspector.has_table.return_value = has_marker
    monkeypatch.setattr(sa, "inspect", lambda _: inspector)
    monkeypatch.setattr(
        cli, "database_operation", lambda _: governance.verify_contracts(connection)
    )
    assert cli.main(["--json", "db", "verify"]) == 1
    error = json.loads(caplog.messages[-1])["error"]
    assert (error["code"], error.get("rule")) == ("E_CONTRACT", rule)
    assert "rebuild" in error["hint"]
