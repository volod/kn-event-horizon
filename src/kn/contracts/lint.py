"""Validate ODCS and all registered KN families independently of compiler support."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from kn.contracts.diagnostics import ContractError, Location, schema_error
from kn.contracts.document import read_document
from kn.contracts.key_roles import check_key_roles
from kn.contracts.schemas import PinnedValidators, pinned_validators

SEMVER = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
# Documents that passed lint, by schema validators and canonical content digest. Lint depends on
# nothing else, so an unchanged document is not validated again. A rejection is never recorded.
MAX_ACCEPTED = 1024
_accepted: set[tuple[PinnedValidators, str]] = set()


def _scope(path: Location) -> str:
    if not path:
        return "contract"
    if len(path) == 2 and path[0] == "schema":
        return "table"
    if len(path) >= 4 and path[-2] == "properties" and path[0] == "schema":
        return "field"
    return "other"


def _extensions(items: list[dict[str, Any]], path: Location, validators: PinnedValidators) -> None:
    seen: set[str] = set()
    registry = validators.registry
    for index, item in enumerate(items):
        location = (*path, "customProperties", index)
        name = item["property"]
        schema = registry["properties"].get(name)
        if schema is None:
            raise ContractError((*location, "property"), "extension", "use a registered kn.* name")
        if name in seen:
            raise ContractError((*location, "property"), "duplicate", "declare each extension once")
        seen.add(name)
        if _scope(path) not in schema["x-kn-scopes"]:
            scopes = ", ".join(schema["x-kn-scopes"])
            raise ContractError(location, "scope", f"place {name} on: {scopes}")
        errors = validators.extensions.iter_errors({name: item["value"]})
        if error := next(errors, None):
            # Replace the registry's property name with the actual ODCS value location.
            error.path.popleft()
            raise schema_error(error, (*location, "value"))


def _walk(node: Any, path: Location, validators: PinnedValidators) -> None:
    if isinstance(node, list):
        for index, child in enumerate(node):
            _walk(child, (*path, index), validators)
    elif isinstance(node, dict):
        if "customProperties" in node:
            _extensions(node["customProperties"], path, validators)
        for key, child in node.items():
            if key != "customProperties":
                _walk(child, (*path, key), validators)


def lint_contract(path: Path) -> dict[str, Any]:
    """Return validated source metadata; lint does not claim it can be compiled."""
    validators = pinned_validators()
    data = read_document(path)
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False)
    key = (validators, hashlib.sha256(canonical.encode("ascii")).hexdigest())
    if key not in _accepted:
        _check(data, validators)
        if len(_accepted) >= MAX_ACCEPTED:
            _accepted.clear()
        _accepted.add(key)
    return data


def _check(data: dict[str, Any], validators: PinnedValidators) -> None:
    if error := next(validators.odcs.iter_errors(data), None):
        raise schema_error(error)
    if data["apiVersion"] != "v3.1.0":
        raise ContractError(("apiVersion",), "version", "use pinned ODCS v3.1.0")
    if not SEMVER.fullmatch(data["version"]):
        raise ContractError(("version",), "version", "use a major.minor.patch contract version")
    _walk(data, (), validators)
    check_key_roles(data)
