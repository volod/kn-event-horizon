"""The registered exchange ledger matches its readable source and stays model-only."""

import ast
from pathlib import Path

import sqlalchemy as sa

from kn.interchange.ledger.contract import SOURCE_PATH, ledger_contract, ledger_tables
from kn.interchange.ledger.document import document, render

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "kn" / "interchange" / "ledger"
BANNED_ROOTS = {"httpx", "urllib", "requests", "http", "socket"}
BANNED_MODULES = ("kn.identity.lineage", "kn.cli")
VERSIONS = ("base", "kn", "counterpart")


def test_registered_source_matches_the_readable_document() -> None:
    text = render()
    assert (ROOT.joinpath(*SOURCE_PATH)).read_text(encoding="ascii") == text
    registered = ROOT / "src" / "kn" / "contracts" / "resources" / "interchange" / "1.0.0.json"
    assert registered.read_text(encoding="ascii") == text


def test_compiled_model_keeps_versions_idempotency_and_active_indexes() -> None:
    contract = ledger_contract()
    tables = ledger_tables()
    assert contract.contract_id == "kn.core.interchange"
    assert contract.schema == "interchange"
    assert [table.name for table in contract.tables] == [
        "bindings",
        "field_owners",
        "field_sync",
        "plans",
        "plan_operations",
        "approvals",
        "conflicts",
        "receipts",
    ]
    for name in ("field_sync", "receipts"):
        for prefix in VERSIONS:
            for suffix in ("version", "hash", "value"):
                assert f"{prefix}_{suffix}" in tables[name].c
    for name in ("plans", "plan_operations", "receipts"):
        assert "idempotency_key" in tables[name].c
    indexes = {index.name: index for index in tables["bindings"].indexes}
    assert {"bindings_active_object_idx", "bindings_active_subject_idx"} <= set(indexes)
    _subject_series(indexes["bindings_active_subject_idx"], tables["bindings"])
    for name in ("bindings", "field_owners", "conflicts", "receipts"):
        assert {"resource", "class_id"} <= set(tables[name].c.keys()), name
    assert [column.name for column in tables["field_owners"].primary_key] == [
        "counterpart_id",
        "resource",
        "field_id",
    ]
    assert "receipts_key_idx" in {index.name for index in tables["receipts"].indexes}
    for table in document()["schema"]:
        properties = {item["property"]: item["value"] for item in table["customProperties"]}
        assert properties["kn.humanVerification"]["strategy"] == "external"


def _subject_series(index: sa.Index, table: sa.Table) -> None:
    assert [column.name for column in index.columns] == [
        "kn_id",
        "counterpart_id",
        "resource",
        "series",
    ]
    assert "series" in table.c


def test_replay_imports_neither_a_counterpart_nor_lineage() -> None:
    init = (ROOT / "src" / "kn" / "interchange" / "__init__.py").read_text(encoding="utf-8")
    assert "ledger" not in init
    for path in sorted(PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for name in _imported(tree):
            assert name.split(".")[0] not in BANNED_ROOTS, path.name
            assert not name.startswith(BANNED_MODULES), path.name


def _imported(tree: ast.AST) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names
