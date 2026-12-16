"""Read a package through the upgrade chain, and export an older supported version."""

import logging
from typing import Any

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import parse_json
from kn.contracts.model import canonical
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.evolution.chain import map_back, supported, upgrade_document
from kn.interchange.evolution.model import ContractView, UpgradeChain, parse_version
from kn.interchange.model import InterchangeContract
from kn.interchange.validate import validate

_LOG = logging.getLogger(__name__)
_LOSS_REASON = "field does not map to the target version"


class ReadPackage:
    """A package at the reader version, with field IDs the reader does not know."""

    def __init__(self, document: dict[str, Any], extensions: tuple[str, ...]) -> None:
        self.document = document
        self.extensions = extensions


class ExportDecision:
    """An older package, or a refusal whose loss report names every unmappable field."""

    def __init__(
        self, *, refused: bool, package: dict[str, Any] | None, loss_report: dict[str, Any]
    ) -> None:
        self.refused = refused
        self.package = package
        self.loss_report = loss_report


def read_package(
    document: dict[str, Any],
    *,
    reader: str,
    chain: UpgradeChain,
    known_fields: set[str],
) -> ReadPackage:
    """Accept the current version, upgrade an older one, and keep unknown newer-minor fields."""
    _records(document)
    version = parse_version(_text(document.get("contract_version")))
    reader_version = parse_version(reader)
    if version.major > reader_version.major:
        _LOG.info("refused interchange package: newer major")
        raise InterchangeError(
            [problem(("contract_version",), "version", "refuse a newer major version")]
        )
    if not version < reader_version:
        cloned = _clone(document)
        return ReadPackage(cloned, _extensions(cloned, known_fields))
    upgraded = upgrade_document(document, chain)
    return ReadPackage(_clone(upgraded), _extensions(upgraded, known_fields))


def export_version(
    document: dict[str, Any],
    target: ContractView,
    chain: UpgradeChain,
    contract: InterchangeContract,
) -> ExportDecision:
    """Write `target` only when every field maps back. Otherwise return a loss report."""
    records = _records(document)
    if _text(document.get("contract_version")) != chain.current:
        raise InterchangeError(
            [problem(("contract_version",), "version", "upgrade the package before exporting")]
        )
    if parse_version(target.version) > parse_version(chain.current) or not supported(
        chain, target.version
    ):
        raise InterchangeError(
            [problem(("contract_version",), "version", "export only to a supported older version")]
        )
    losses = _losses(records, target, chain)
    report = _loss_report(contract.version, losses)
    validate(report, "loss_report", contract)
    if losses:
        _LOG.info("refused older interchange export: %d unmappable fields", len(losses))
        return ExportDecision(refused=True, package=None, loss_report=report)
    package = _downgrade(document, target.version, chain)
    return ExportDecision(refused=False, package=package, loss_report=report)


def _losses(
    records: list[dict[str, Any]], target: ContractView, chain: UpgradeChain
) -> list[dict[str, Any]]:
    counts: dict[tuple[str, str, str], int] = {}
    for record in records:
        class_id = str(record["class"])
        kn_id = str(record["kn_id"])
        for field in record["fields"]:
            field_id = str(field["field_id"])
            mapped = map_back(field_id, target.version, chain)
            if mapped is not None and mapped in target.fields:
                continue
            key = (field_id, kn_id, class_id)
            counts[key] = counts.get(key, 0) + 1
    return [
        {
            "class": class_id,
            "count": count,
            "field_id": field_id,
            "kind": "unrepresentable",
            "kn_id": kn_id,
            "reason": _LOSS_REASON,
        }
        for (field_id, kn_id, class_id), count in sorted(counts.items())
    ]


def _downgrade(document: dict[str, Any], target: str, chain: UpgradeChain) -> dict[str, Any]:
    records = []
    for record in document["records"]:
        fields = []
        for field in record["fields"]:
            updated = dict(field)
            mapped = map_back(str(field["field_id"]), target, chain)
            if mapped is None:
                raise InterchangeError(
                    [problem(("fields",), "version", "export only to a supported older version")]
                )
            updated["field_id"] = mapped
            fields.append(updated)
        records.append({**record, "fields": fields})
    return _clone({**document, "contract_version": target, "records": records})


def _loss_report(version: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"contract_version": version, "items": items}


def _extensions(document: dict[str, Any], known_fields: set[str]) -> tuple[str, ...]:
    found = []
    for record in document["records"]:
        for field in record["fields"]:
            field_id = str(field["field_id"])
            if field_id not in known_fields:
                found.append(field_id)
    return tuple(found)


def _records(document: dict[str, Any]) -> list[dict[str, Any]]:
    parse_version(_text(document.get("contract_version")))
    records = document.get("records")
    if not isinstance(records, list):
        raise ContractError(("records",), "package", "list package records")
    for index, record in enumerate(records):
        _record(record, index)
    return records


def _record(record: object, index: int) -> None:
    path = ("records", index)
    if not isinstance(record, dict):
        raise ContractError(path, "package", "use a record object")
    if not isinstance(record.get("class"), str) or not isinstance(record.get("kn_id"), str):
        raise ContractError(path, "package", "name the record")
    fields = record.get("fields")
    if not isinstance(fields, list):
        raise ContractError((*path, "fields"), "package", "list record fields")
    for field_index, field in enumerate(fields):
        if not isinstance(field, dict) or not isinstance(field.get("field_id"), str):
            raise ContractError((*path, "fields", field_index), "package", "name the field")


def _text(value: object) -> str:
    if isinstance(value, str):
        return value
    raise ContractError(("contract_version",), "version", "use a semantic version")


def _clone(document: dict[str, Any]) -> dict[str, Any]:
    return parse_json(canonical(document))
