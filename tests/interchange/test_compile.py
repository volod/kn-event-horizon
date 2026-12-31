"""The interchange contract compiles to JSON Schema."""

from pathlib import Path

import pytest

from kn.contracts.diagnostics import ContractError
from kn.interchange import compile_contract, load
from kn.interchange.schema import DRAFT

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "contracts" / "interchange" / "0.1.0" / "contract.odcs.json"
GENERATED = ROOT / "generated" / "interchange" / "0.1.0"


def test_committed_output_matches_a_fresh_compile() -> None:
    compile_contract(ROOT, check=True)


def test_compile_is_deterministic_and_replaces_stale_files(tmp_path: Path) -> None:
    left = compile_contract(ROOT, output=tmp_path / "left")
    right = compile_contract(ROOT, output=tmp_path / "right")
    assert _files(left) == _files(right)
    extra = left / "jsonschema" / "extra.json"
    extra.write_text("{}\n", encoding="ascii")
    with pytest.raises(ContractError, match="drift"):
        compile_contract(ROOT, check=True, output=left)
    compile_contract(ROOT, output=left)
    assert not extra.exists()
    assert _files(left) == _files(right)


def test_output_is_json_schema_without_ddl() -> None:
    contract = load(ROOT)
    assert not list(GENERATED.rglob("*.sql"))
    schema = GENERATED / "jsonschema" / "object_record.json"
    text = schema.read_text(encoding="ascii")
    assert f'"$schema": "{DRAFT}"' in text
    assert contract.digest in text
    assert "CREATE TABLE" not in text


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }
