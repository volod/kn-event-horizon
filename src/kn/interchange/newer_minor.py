"""A package of a newer minor version, read as one of the present version.

A newer minor can add fields and classes. This version does not know them, so it reports their names
and checks the rest by its own rules.
"""

import re
from dataclasses import dataclass
from typing import Any

from kn.contracts.diagnostics import ContractError
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.evolution.model import parse_version
from kn.interchange.model import InterchangeContract
from kn.interchange.packages import count_problems

# The form of a field or class ID. A name of another form is refused and never shown.
_NAME = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+")

type Document = dict[str, Any]


@dataclass(frozen=True)
class PresentForm:
    """The documents without what the newer minor added, and the names of that."""

    manifest: Document
    loss_report: Document
    records: tuple[Document, ...]
    extensions: tuple[str, ...]


def is_newer_minor(version: object, contract: InterchangeContract) -> bool:
    """Whether the version follows the present one within its major. The present one is False.

    An older version and a newer major are refused. The hint never repeats the version.
    """
    present = parse_version(contract.version)
    try:
        found = parse_version(str(version))
    except ContractError as error:
        raise InterchangeError([problem(("contract_version",), error.rule, error.hint)]) from None
    hint = None
    if found.major > present.major:
        hint = "refuse a newer major version"
    elif found < present:
        hint = "refuse an older version"
    if hint is not None:
        raise InterchangeError([problem(("contract_version",), "version", hint)])
    return found != present


def present_form(
    manifest: Document,
    loss_report: Document,
    records: tuple[Document, ...],
    contract: InterchangeContract,
) -> PresentForm:
    if found := count_problems(manifest):
        raise InterchangeError(found)
    version = {"contract_version": contract.version}
    known = [item for item in records if not _new_class(item, contract)]
    names = {f"class:{item['class']}" for item in records if _new_class(item, contract)}
    names |= {field["field_id"] for item in known for field in _new_fields(item, contract)}
    return PresentForm(
        {**_present_manifest(manifest, contract), **version},
        {**_present_loss(loss_report, contract), **version},
        tuple({**_present_record(item, contract), **version} for item in known),
        tuple(sorted(names)),
    )


def _new_fields(record: Document, contract: InterchangeContract) -> list[Document]:
    fields = record.get("fields")
    return [i for i in fields if _new_field(i, contract)] if isinstance(fields, list) else []


def _present_record(record: Document, contract: InterchangeContract) -> Document:
    if not (new := _new_fields(record, contract)):
        return record
    return {**record, "fields": [item for item in record["fields"] if item not in new]}


def _present_loss(loss_report: Document, contract: InterchangeContract) -> Document:
    items = loss_report.get("items")
    if not isinstance(items, list):
        return loss_report
    return {**loss_report, "items": [item for item in items if not _new(item, contract)]}


def _present_manifest(manifest: Document, contract: InterchangeContract) -> Document:
    """The manifest without the files, classes and filters that the newer minor added."""
    files = [item for item in manifest["files"] if not _new_class(item, contract)]
    counts = {"files": len(files), "records": sum(item["count"] for item in files)}
    result = {**manifest, "contract_digest": contract.digest, "files": files, "counts": counts}
    if isinstance(scope := manifest.get("scope"), dict):
        result["scope"] = _present_scope(scope, contract)
    return result


def _present_scope(scope: Document, contract: InterchangeContract) -> Document:
    """The scope without what is new. A part of another type stays, and the schema refuses it."""
    result = dict(scope)
    if isinstance(classes := scope.get("classes"), list):
        result["classes"] = [item for item in classes if not _new_class({"class": item}, contract)]
    if isinstance(filters := scope.get("filters"), list):
        result["filters"] = [item for item in filters if not _new_field(item, contract)]
    return result


def _new(item: object, contract: InterchangeContract) -> bool:
    return _new_class(item, contract) or _new_field(item, contract)


def _new_class(item: object, contract: InterchangeContract) -> bool:
    return _is_new(item, "class", contract.classes_by_id)


def _new_field(item: object, contract: InterchangeContract) -> bool:
    return _is_new(item, "field_id", contract.fields_by_id)


def _is_new(item: object, name: str, known: object) -> bool:
    """Whether the item names a well-formed ID that this version lacks. Others fail later checks."""
    value = item.get(name) if isinstance(item, dict) else None
    if not isinstance(value, str) or _NAME.fullmatch(value) is None:
        return False
    assert isinstance(known, dict)
    return value not in known
