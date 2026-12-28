"""Semantic checks for package manifests and loss reports."""

import re
from typing import Any

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.errors import problem
from kn.interchange.model import CONTRACT_VERSION, EXCLUSION_REASONS, InterchangeContract
from kn.interchange.values import instant_problems
from kn.keys.forms import KN_ID_PATTERN

_KN_ID = re.compile(KN_ID_PATTERN)


def manifest_problems(
    document: dict[str, Any], contract: InterchangeContract
) -> list[ContractError]:
    found = _version(document)
    if document.get("contract_digest") != contract.digest:
        found.append(problem(("contract_digest",), "version", "use the digest of this contract"))
    found.extend(_watermark(document))
    found.extend(_scope(document, contract))
    found.extend(_files(document, contract))
    found.extend(count_problems(document))
    found.extend(_excluded(document))
    found.extend(instant_problems(document.get("as_of"), ("as_of",)))
    return found


def loss_problems(document: dict[str, Any], contract: InterchangeContract) -> list[ContractError]:
    found = _version(document)
    items = document.get("items")
    if not isinstance(items, list):
        return [*found, problem(("items",), "loss", "list loss items")]
    for index, item in enumerate(items):
        found.extend(_loss_item(item, index, contract))
    return found


def _version(document: dict[str, Any]) -> list[ContractError]:
    if document.get("contract_version") == CONTRACT_VERSION:
        return []
    return [problem(("contract_version",), "version", "use interchange contract 0.1.0")]


def _watermark(document: dict[str, Any]) -> list[ContractError]:
    kind = document.get("kind")
    watermark = document.get("watermark")
    if kind == "full" and "watermark" in document and watermark is None:
        return []
    if kind == "delta" and isinstance(watermark, str) and watermark.strip():
        return []
    hint = (
        "set watermark to null on a full package"
        if kind == "full"
        else "name the watermark a delta starts from"
    )
    return [problem(("watermark",), "manifest", hint)]


def _scope(document: dict[str, Any], contract: InterchangeContract) -> list[ContractError]:
    scope = document.get("scope")
    if not isinstance(scope, dict):
        return [problem(("scope",), "manifest", "declare the package scope")]
    found: list[ContractError] = []
    classes = scope.get("classes")
    if not isinstance(classes, list):
        return [problem(("scope", "classes"), "manifest", "list the classes in scope")]
    for index, class_id in enumerate(classes):
        if class_id not in contract.classes_by_id:
            found.append(problem(("scope", "classes", index), "reference", "use a known class"))
    for index, item in enumerate(scope.get("filters") or ()):
        if isinstance(item, dict) and item.get("field_id") not in contract.fields_by_id:
            found.append(
                problem(("scope", "filters", index, "field_id"), "reference", "use a field ID")
            )
    return found


def _files(document: dict[str, Any], contract: InterchangeContract) -> list[ContractError]:
    files = document.get("files")
    if not isinstance(files, list):
        return [problem(("files",), "manifest", "list package files")]
    found: list[ContractError] = []
    paths = [item.get("path") if isinstance(item, dict) else None for item in files]
    names = [path for path in paths if isinstance(path, str)]
    if paths != sorted(names) or len(paths) != len(set(names)):
        found.append(problem(("files",), "manifest", "list each file path once, in order"))
    scope_value = document.get("scope")
    scope = scope_value if isinstance(scope_value, dict) else {}
    allowed = set(scope.get("classes") or ())
    for index, item in enumerate(files):
        found.extend(_file(item, index, allowed, contract))
    return found


def _file(
    item: object, index: int, allowed: set[object], contract: InterchangeContract
) -> list[ContractError]:
    path: Location = ("files", index)
    if not isinstance(item, dict):
        return [problem(path, "manifest", "use a file entry")]
    found: list[ContractError] = []
    name = item.get("path")
    if not isinstance(name, str) or not _safe_path(name):
        found.append(problem((*path, "path"), "manifest", "use a relative path without traversal"))
    class_id = item.get("class")
    if "class" in item and class_id not in contract.classes_by_id:
        found.append(problem((*path, "class"), "reference", "use a known class"))
    elif "class" in item and class_id not in allowed:
        found.append(problem((*path, "class"), "reference", "export a class that is in scope"))
    return found


def _safe_path(path: str) -> bool:
    parts = path.split("/")
    return bool(parts) and ".." not in parts and not path.startswith("/") and "//" not in path


def count_problems(document: dict[str, Any]) -> list[ContractError]:
    counts = document.get("counts")
    files = document.get("files")
    if not isinstance(counts, dict) or not isinstance(files, list):
        return []
    found: list[ContractError] = []
    if counts.get("files") != len(files):
        found.append(problem(("counts", "files"), "manifest", "count the package files"))
    total = sum(item.get("count", 0) for item in files if isinstance(item, dict))
    if counts.get("records") != total:
        found.append(problem(("counts", "records"), "manifest", "count the records in the files"))
    return found


def _excluded(document: dict[str, Any]) -> list[ContractError]:
    items = document.get("excluded_counts")
    if not isinstance(items, list):
        return [problem(("excluded_counts",), "manifest", "count excluded records")]
    reasons = [
        reason
        for item in items
        if isinstance(item, dict) and isinstance(reason := item.get("reason"), str)
    ]
    if sorted(reasons) != sorted(EXCLUSION_REASONS) or len(reasons) != len(EXCLUSION_REASONS):
        return [
            problem(
                ("excluded_counts",),
                "manifest",
                "count rights, unrepresentable and verification exclusions once each",
            )
        ]
    return []


def _loss_item(item: object, index: int, contract: InterchangeContract) -> list[ContractError]:
    path: Location = ("items", index)
    if not isinstance(item, dict):
        return [problem(path, "loss", "use a loss item")]
    found: list[ContractError] = []
    if "field_id" in item and item.get("field_id") not in contract.fields_by_id:
        found.append(problem((*path, "field_id"), "reference", "use a field ID"))
    if "class" in item and item.get("class") not in contract.classes_by_id:
        found.append(problem((*path, "class"), "reference", "use a known class"))
    kn_id = item.get("kn_id")
    if "kn_id" in item and (not isinstance(kn_id, str) or _KN_ID.fullmatch(kn_id) is None):
        found.append(problem((*path, "kn_id"), "reference", "use a canonical kn: UUIDv7"))
    reason = item.get("reason")
    if not isinstance(reason, str) or not reason.strip() or "\x00" in reason:
        found.append(problem((*path, "reason"), "loss", "name the loss"))
    return found
