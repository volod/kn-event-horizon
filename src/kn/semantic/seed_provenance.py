"""Validate durable proposal row locators without reopening source workbooks."""

from pathlib import Path
from typing import Any

from kn.keys.registry import DIGEST_TEXT


def validate_provenance(document: dict[str, Any]) -> None:
    provenance = document["provenance"]
    identifiers = {row["id"] for row in document["snapshot"].get("terms", [])}
    if not isinstance(provenance, dict) or set(provenance) != identifiers:
        raise ValueError("every reviewed term requires provenance")
    for sources in provenance.values():
        if not isinstance(sources, list) or not sources:
            raise ValueError("reviewed provenance requires source rows")
        for source in sources:
            _validate_locator(source)
            if source.get("source_language") != "en" or not isinstance(source.get("values"), dict):
                raise ValueError(
                    "proposal provenance requires English source language and original values"
                )
    _reviewed_labels(document["snapshot"])


def _reviewed_labels(snapshot: dict[str, Any]) -> None:
    for dataset in ("labels", "namespace_labels", "alternative_labels"):
        for row in snapshot.get(dataset, []):
            if row["locale"].lower() != "en" and not row.get("review_reference"):
                raise ValueError("derived seed labels require a terminology review reference")
    for dataset, key in (("labels", "term_id"), ("namespace_labels", "namespace_id")):
        subjects = {row[key] for row in snapshot.get(dataset, [])}
        english = {row[key] for row in snapshot.get(dataset, []) if row["locale"].lower() == "en"}
        if subjects != english:
            raise ValueError("proposal content requires its English preferred label")


def _origin_keys(source: dict[str, Any]) -> tuple[str, str]:
    """A converted row names its workbook; an authored row names its proposal set and record."""
    if "proposal_set" not in source:
        return "workbook_file", "workbook_sha256"
    if {"workbook_file", "workbook_sha256"} & source.keys():
        raise ValueError("authored provenance has no source workbook")
    return "proposal_set", "record"


def _validate_locator(source: object) -> None:
    if not isinstance(source, dict):
        raise ValueError("reviewed provenance requires a source locator object")
    origin = _origin_keys(source)
    for key in ("file", "sheet", "sha256", *origin):
        required = source.get(key)
        if not isinstance(required, str) or not required.strip():
            raise ValueError("reviewed provenance requires source file, digest, sheet, and row")
    for key in {"sha256", "workbook_sha256"} & {"sha256", *origin}:
        if DIGEST_TEXT.fullmatch(source[key]) is None:
            raise ValueError("reviewed provenance requires SHA-256 digests")
    if type(source.get("row")) is not int or source["row"] < 1:
        raise ValueError("reviewed provenance requires a positive row locator")
    path = Path(source["file"])
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("reviewed provenance file must be repository-relative")
