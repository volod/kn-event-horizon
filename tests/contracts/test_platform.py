"""Network-free governance generation and refusal diagnostics; live behavior has integration gates."""

from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from kn.contracts.registry import registered_contracts
from kn.contracts.sqlalchemy import Geometry, deployment_metadata
from kn.db import governance, verification
from kn.keys.registry import KN_REGISTRY_SHA256


def connection() -> MagicMock:
    result = MagicMock()
    result.dialect = postgresql.dialect()
    return result


def test_verification_refuses_wrong_revision_and_unsafe_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = connection()
    context = MagicMock()
    monkeypatch.setattr("alembic.migration.MigrationContext.configure", lambda *a, **k: context)
    context.get_current_revision.return_value = "old"
    with pytest.raises(ValueError, match="revision"):
        governance.verify(conn)
    context.get_current_revision.return_value = "0002_identity_checkpoint"
    monkeypatch.setattr(governance, "verify_contracts", MagicMock())
    with pytest.raises(ValueError, match="unsafe"):
        governance.verify(conn)


def test_contract_verification_refuses_missing_marker_and_digest_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kn.contracts.model import canonical
    from kn.contracts.registry import registered_contracts

    conn = connection()
    inspector = MagicMock()
    monkeypatch.setattr(sa, "inspect", lambda _: inspector)
    inspector.has_table.return_value = False
    with pytest.raises(ValueError, match="baseline"):
        governance.verify_contracts(conn)
    inspector.has_table.return_value = True
    contracts = registered_contracts()
    rows = [
        {
            "contract_id": item.contract_id,
            "version": item.version,
            "digest": item.digest,
            "key_registry_digest": KN_REGISTRY_SHA256,
            "storage_schema": item.schema,
            "managed_tables_json": canonical([table.name for table in item.tables]),
        }
        for item in contracts
    ]
    for installed in (
        [],
        rows[:1],
        *[
            [rows[0], {**rows[1], field: value}, *rows[2:]]
            for field, value in (
                ("digest", "old"),
                ("key_registry_digest", "0" * 64),
                ("storage_schema", "identity"),
                ("managed_tables_json", "[]"),
            )
        ],
    ):
        conn.execute.return_value.mappings.return_value = installed
        with pytest.raises(ValueError, match="digest drift"):
            governance.verify_contracts(conn)
    conn.execute.return_value.mappings.return_value = rows
    structure, tables = MagicMock(), MagicMock()
    monkeypatch.setattr(governance, "verify_structure", structure)
    monkeypatch.setattr(governance, "verify_registered_tables", tables)
    governance.verify_contracts(conn)
    structure.assert_called_once_with(conn, contracts)
    tables.assert_called_once_with(conn, contracts)


def _geometry_specs() -> list[str]:
    return [
        column.type.get_col_spec()
        for table in deployment_metadata(registered_contracts()).tables.values()
        for column in table.columns
        if isinstance(column.type, Geometry)
    ]


def test_structural_drift_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    context = MagicMock()
    monkeypatch.setattr(verification.MigrationContext, "configure", lambda *a, **k: context)
    diff = MagicMock(return_value=[("remove_table", "evidence_claims")])
    monkeypatch.setattr(verification, "compare_metadata", diff)
    with pytest.raises(ValueError, match="structure"):
        verification.verify_structure(connection())
    diff.return_value = []
    matched = connection()
    matched.scalar.side_effect = _geometry_specs()
    verification.verify_structure(matched)
    drifted = connection()
    drifted.scalar.side_effect = ["geometry(Geometry,4326)", *_geometry_specs()[1:]]
    with pytest.raises(ValueError, match="structure"):
        verification.verify_structure(drifted)


def test_verification_refuses_missing_grants_without_creating_probes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kn.db import privileges

    conn = connection()
    monkeypatch.setattr(privileges, "_roles", lambda _: None)
    with pytest.raises(ValueError, match="privilege mismatch"):
        verification.verify_privileges(conn)
    assert all(isinstance(call.args[0], sa.Select) for call in conn.execute.call_args_list)
