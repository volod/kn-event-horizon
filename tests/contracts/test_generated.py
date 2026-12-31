"""The committed output is what the compiler writes."""

from pathlib import Path

from kn.contracts.compiler import compile_registry
from kn.contracts.registry import registered_contracts

ROOT = Path(__file__).resolve().parents[2]


def test_committed_generated_output_matches_a_fresh_compile() -> None:
    compile_registry(registered_contracts(), ROOT / "generated" / "contracts", check=True)
