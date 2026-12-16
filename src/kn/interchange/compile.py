"""Write the interchange JSON Schema bundle, or check its committed bytes."""

import hashlib
import logging
from pathlib import Path

from kn.contracts.diagnostics import ContractError
from kn.contracts.exports import artifact_json
from kn.interchange.load import load
from kn.interchange.model import GENERATED_ROOT, InterchangeContract
from kn.interchange.schema import compile_schemas

logger = logging.getLogger(__name__)


def compile_contract(root: Path, *, check: bool = False, output: Path | None = None) -> Path:
    """Compile `0.1.0` under `generated/interchange/`, or fail when those bytes differ."""
    contract = load(root)
    destination = output if output is not None else root.joinpath(*GENERATED_ROOT)
    content = _artifacts(contract)
    _refuse_symlinks(destination, content)
    if check:
        _check(destination, content)
    else:
        _write(destination, content)
    logger.info("compiled interchange contract %s %s", contract.contract_id, contract.version)
    return destination


def _artifacts(contract: InterchangeContract) -> dict[str, bytes]:
    files = {
        "contract.json": artifact_json(contract.document),
        "fields.json": artifact_json(contract.fields_document),
        "classes.json": artifact_json(contract.classes_document),
    }
    for name, schema in sorted(compile_schemas(contract).items()):
        files[f"jsonschema/{name}.json"] = artifact_json(schema)
    encoded = {name: text.encode("ascii") for name, text in files.items()}
    manifest = {
        "artifacts": {name: hashlib.sha256(value).hexdigest() for name, value in encoded.items()},
        "contract_digest": contract.digest,
        "contract_id": contract.contract_id,
        "contract_version": contract.version,
    }
    encoded["manifest.json"] = artifact_json(manifest).encode("ascii")
    return encoded


def _refuse_symlinks(output: Path, content: dict[str, bytes]) -> None:
    paths = [output, *output.parents, *(output / name for name in content)]
    if any(path.is_symlink() for path in paths):
        raise ContractError((), "symlink", "use an artifact directory without symlinks")


def _check(output: Path, content: dict[str, bytes]) -> None:
    if not output.is_dir():
        raise ContractError((), "drift", "regenerate missing, extra, or symlinked artifacts")
    actual = {
        path.relative_to(output).as_posix(): path for path in output.rglob("*") if not path.is_dir()
    }
    if set(actual) != set(content) or any(path.is_symlink() for path in actual.values()):
        raise ContractError((), "drift", "regenerate missing, extra, or symlinked artifacts")
    if any(actual[name].read_bytes() != value for name, value in content.items()):
        raise ContractError((), "drift", "regenerate changed artifacts")


def _write(output: Path, content: dict[str, bytes]) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for path in output.rglob("*"):
        if path.is_symlink():
            raise ContractError((), "symlink", "use an artifact directory without symlinks")
    for path in [item for item in output.rglob("*") if item.is_file()]:
        if path.relative_to(output).as_posix() not in content:
            path.unlink()
    for name, value in content.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
