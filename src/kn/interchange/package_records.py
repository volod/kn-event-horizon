"""What one record of a package is about: its owner, and the key that tells observations apart."""

from typing import Any

from kn.contracts.model import canonical
from kn.interchange.errors import InterchangeError, problem
from kn.keys.registry import derive
from kn.review.model import digest


def record_key(producer: str, record: dict[str, Any]) -> str:
    """One key per observation or relation of one subject, target and condition set.

    Condition sets are part of the key, so two price breaks of one offer are two records, and two
    fetches of one set are one. Without conditions the class, owner and target make the key.
    """
    conditions = _condition_sets(record)
    fields = {
        "producer": producer,
        "record_class": record.get("class"),
        "owner": owner_id(record),
        "target": record.get("target_kn_id"),
        "conditions_sha256": digest(conditions) if conditions else None,
    }
    return derive("pkgrecord", fields).text


def _condition_sets(record: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    for field in record.get("fields", []):
        if not isinstance(field, dict):
            continue
        raw = field.get("conditions")
        if not isinstance(raw, dict) or not raw:
            continue
        text = canonical(raw)
        if text in seen:
            continue
        seen.add(text)
        found.append(dict(raw))
    return found


def owner_id(record: dict[str, Any]) -> str:
    """The package KN ID that owns the record's claims."""
    if "lifecycle" in record and isinstance(record.get("kn_id"), str):
        return str(record["kn_id"])
    for key in ("subject_kn_id", "source_kn_id"):
        if isinstance(record.get(key), str):
            return str(record[key])
    raise InterchangeError([problem(("kn_id",), "reference", "name the record")])
