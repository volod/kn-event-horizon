"""The source record of each package record: one per object, or per observation and condition set."""

from typing import Any

from kn.contracts.model import canonical
from kn.identity.model import SourceKey
from kn.interchange.errors import InterchangeError, problem
from kn.keys.registry import derive
from kn.review.model import digest

PACKAGE_SOURCE_ID = "interchange:package"


def object_source(producer: str, kn_id: str) -> SourceKey:
    return SourceKey(source=PACKAGE_SOURCE_ID, key=f"{producer}:{kn_id}")


def field_record(source: SourceKey, field_id: str) -> SourceKey:
    """One tracked record per field, owned through the object's source record.

    Each field carries its own fetch time. Tracking fields as versions of one record would make
    every earlier field history once a later delta arrived, whatever order packages came in.
    """
    return SourceKey(source=source.source, key=f"{source.key}#{field_id}")


def stating_record(record: SourceKey, field_id: str) -> SourceKey:
    """The source record that stated a field: the inverse of `field_record`.

    Only a package keeps a tracked record per field. A record of another source is its own.
    """
    suffix = f"#{field_id}"
    if record.source != PACKAGE_SOURCE_ID or not record.key.endswith(suffix):
        return record
    return SourceKey(source=record.source, key=record.key.removesuffix(suffix))


def record_source(producer: str, record: dict[str, Any]) -> SourceKey:
    """One source key per object, or per observation of one subject and condition set.

    Condition sets are part of the key, so two price breaks of one offer are two records. A
    later fetch of the same set is a new version of that record. An observation with no
    conditions keeps the key of its class, owner and target.
    """
    if "lifecycle" in record and isinstance(record.get("kn_id"), str):
        return object_source(producer, str(record["kn_id"]))
    conditions = _condition_sets(record)
    fields = {
        "producer": producer,
        "record_class": record.get("class"),
        "owner": owner_id(record),
        "target": record.get("target_kn_id"),
        "conditions_sha256": digest(conditions) if conditions else None,
    }
    return SourceKey(source=PACKAGE_SOURCE_ID, key=derive("pkgrecord", fields).text)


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
