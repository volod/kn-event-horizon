"""Load an upgrade chain and apply its renames."""

import logging
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.evolution.model import UpgradeChain, UpgradeStep, parse_version

_LOG = logging.getLogger(__name__)


def load_chain(path: Path) -> UpgradeChain:
    """Load `chain.json`. Each version starts at most one step, each step moves forward, and
    every step reaches the current version, so no committed step silently supports nothing."""
    try:
        chain = UpgradeChain.model_validate(read_document(path))
    except ValidationError:
        raise ContractError((), "upgrade", "use an upgrade chain") from None
    parse_version(chain.current)
    sources: set[str] = set()
    targets: set[str] = set()
    for step in chain.steps:
        _check_step(step, sources, targets)
    for step in chain.steps:
        _check_reaches(chain, step)
    return chain


def upgrade_document(document: dict[str, Any], chain: UpgradeChain) -> dict[str, Any]:
    """Chain steps until the package version is `chain.current`. The input is not mutated."""
    updated = document
    version = _package_version(document)
    taken = 0
    while version != chain.current:
        step = _step_from(chain, version)
        if step is None or taken >= len(chain.steps):
            raise _unsupported()
        updated = _apply(updated, step)
        version = step.to_version
        taken += 1
        _LOG.info("applied interchange upgrade step %s to %s", step.from_version, step.to_version)
    return updated


def map_back(field_id: str, target: str, chain: UpgradeChain) -> str | None:
    """The field ID at `target`, walking renames backwards from the current version."""
    if not supported(chain, target):
        return None
    cursor = field_id
    version = chain.current
    taken = 0
    while version != target:
        step = _step_to(chain, version)
        if step is None or taken >= len(chain.steps):
            return None
        reverse = {item.target: item.source for item in step.renames}
        cursor = reverse.get(cursor, cursor)
        version = step.from_version
        taken += 1
    return cursor


def supported(chain: UpgradeChain, version: str) -> bool:
    """True for the current version and every version a step upgrades toward it."""
    if version == chain.current:
        return True
    found: set[str] = set()
    cursor = chain.current
    for _step in chain.steps:
        step = _step_to(chain, cursor)
        if step is None:
            break
        found.add(step.from_version)
        cursor = step.from_version
    return version in found


def _check_step(step: UpgradeStep, sources: set[str], targets: set[str]) -> None:
    parse_version(step.from_version)
    parse_version(step.to_version)
    if step.from_version in sources or step.to_version in targets:
        raise ContractError(("steps",), "upgrade", "use one step between each version pair")
    if parse_version(step.to_version) <= parse_version(step.from_version):
        raise ContractError(("steps",), "upgrade", "advance the contract version")
    renamed_from = [item.source for item in step.renames]
    renamed_to = [item.target for item in step.renames]
    if len(set(renamed_from)) != len(renamed_from) or len(set(renamed_to)) != len(renamed_to):
        raise ContractError(("steps",), "upgrade", "rename each field once")
    sources.add(step.from_version)
    targets.add(step.to_version)


def _check_reaches(chain: UpgradeChain, step: UpgradeStep) -> None:
    cursor: UpgradeStep | None = step
    for _ in chain.steps:
        if cursor is None:
            break
        if cursor.to_version == chain.current:
            return
        cursor = _step_from(chain, cursor.to_version)
    raise ContractError(("steps",), "upgrade", "connect each step to the current version")


def _apply(document: dict[str, Any], step: UpgradeStep) -> dict[str, Any]:
    mapping = {item.source: item.target for item in step.renames}
    records = [_rename_record(record, mapping) for record in document["records"]]
    return {**document, "contract_version": step.to_version, "records": records}


def _rename_record(record: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    fields = []
    for field in record["fields"]:
        updated = dict(field)
        updated["field_id"] = mapping.get(str(field["field_id"]), str(field["field_id"]))
        fields.append(updated)
    return {**record, "fields": fields}


def _step_from(chain: UpgradeChain, version: str) -> UpgradeStep | None:
    for step in chain.steps:
        if step.from_version == version:
            return step
    return None


def _step_to(chain: UpgradeChain, version: str) -> UpgradeStep | None:
    for step in chain.steps:
        if step.to_version == version:
            return step
    return None


def _package_version(document: dict[str, Any]) -> str:
    value = document.get("contract_version")
    if not isinstance(value, str):
        raise ContractError(("contract_version",), "version", "use a semantic version")
    parse_version(value)
    return value


def _unsupported() -> InterchangeError:
    return InterchangeError(
        [problem(("contract_version",), "version", "no upgrade step reaches the current version")]
    )
