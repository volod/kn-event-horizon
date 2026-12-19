"""Classify a candidate schema against the reviewed target and name the profile work."""

import json
import re
from pathlib import Path

from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import SchemaSnapshot
from kn.interchange.evolution.model import Change
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.snapshots import COMPATIBLE, MATCHED, mapped

V2_PREFIX = "inv-"
V1_LENGTH = 40
V1_TOKEN = re.compile(r"^[0-9a-fA-F]{40}$")
TARGET_TOKEN_FORMAT = "v2"
COMPATIBLE_STATUS = "compatible"
DRIFT_STATUS = "schema_drift"
TOKEN_STATUS = "token_changed"
SUITE_STATUS = "suite_failed"
ALLOWED = "allowed"
BLOCKED = "blocked"
OPERATIONS = frozenset({"list", "create", "update", "retrieve"})
ACTIONS = {
    "field_removed": "drop or remap the field; if it is needed, mark the resource read-only",
    "field_read_only": "stop writing the field and name the loss",
    "filter_removed": "update the list filter",
    "endpoint_moved": "update the endpoint",
    "required_on_create": "add the field to the create call",
    "authentication": "review the roles of the call",
}
DEFAULT_ACTION = "review the mapped subset"


def token_format(token: str) -> str:
    """The InvenTree token format: v2 starts with inv-, v1 is 40 hex characters."""
    if token.startswith(V2_PREFIX):
        return "v2"
    if len(token) == V1_LENGTH and V1_TOKEN.fullmatch(token):
        return "v1"
    return "unknown"


def compare_candidate(
    root: Path,
    target: SchemaSnapshot,
    candidate: SchemaSnapshot,
    *,
    token_before: str,
    token_after: str,
    suite_passed: bool,
    suite_failures: tuple[str, ...] = (),
) -> dict[str, object]:
    """The compatibility report of one candidate schema, token format, and suite."""
    profile = mapped(root, target)
    report = None if candidate.digest == target.digest else diff_schemas(target, candidate, profile)
    schema_status = MATCHED if report is None else _schema_status(report.classification)
    changes = () if report is None else report.changes
    classification = COMPATIBLE if report is None else report.classification
    token_changed = token_before != token_after
    status = _status(schema_status, token_changed, suite_passed)
    promotion = ALLOWED if status == COMPATIBLE_STATUS else BLOCKED
    rows = [_change_row(profile, item) for item in changes]
    return {
        "status": status,
        "schema_status": schema_status,
        "classification": classification,
        "from_version": target.api_version,
        "to_version": candidate.api_version,
        "digest": candidate.digest,
        "target_digest": target.digest,
        "token_format": token_after,
        "target_token_format": token_before,
        "token_changed": token_changed,
        "changes": rows,
        "profile_changes": [row for row in rows if row["classification"] != COMPATIBLE],
        "suite": {"passed": suite_passed, "failures": list(suite_failures)},
        "promotion": promotion,
    }


def write_report(path: Path, report: dict[str, object]) -> None:
    """Write the report as ASCII JSON. An interrupted write leaves no report under this name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    text = json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    partial.write_text(text, encoding="ascii")
    partial.replace(path)


def _schema_status(classification: str) -> str:
    return COMPATIBLE if classification == COMPATIBLE else DRIFT_STATUS


def _status(schema_status: str, token_changed: bool, suite_passed: bool) -> str:
    if schema_status == DRIFT_STATUS:
        return DRIFT_STATUS
    if token_changed:
        return TOKEN_STATUS
    if not suite_passed:
        return SUITE_STATUS
    return COMPATIBLE_STATUS


def _change_row(profile: InventreeProfile, change: Change) -> dict[str, object]:
    return {
        "change": change.change,
        "classification": change.classification,
        "key": change.key,
        "profile_fields": list(affected_fields(profile, change.key)),
        "action": ACTIONS.get(change.change, DEFAULT_ACTION),
    }


def affected_fields(profile: InventreeProfile, key: str) -> tuple[str, ...]:
    """The interchange field IDs, or profile names, that one schema change touches."""
    resource, native = _place(key)
    mapping = profile.resource(resource)
    found: list[str] = []
    if mapping is not None:
        found.extend(
            item.field_id for item in mapping.mappings if native is None or item.native == native
        )
    if native is not None and not found:
        found.append(f"{resource}.{native}")
    if not found:
        found.extend(_operation_fields(profile, resource))
    if not found:
        found.append(resource)
    return tuple(dict.fromkeys(found))


def _place(key: str) -> tuple[str, str | None]:
    parts = key.split(".")
    resource = parts[0]
    rest = parts[1:]
    if rest and rest[0] in OPERATIONS:
        rest = rest[1:]
    if rest[:1] == ["filter"] and len(rest) >= 2:
        return resource, rest[1]
    if rest and rest[-1] != "authentication":
        return resource, rest[-1]
    return resource, None


def _operation_fields(profile: InventreeProfile, resource: str) -> list[str]:
    names: list[str] = []
    for operation in profile.operations:
        if operation.resource == resource:
            names.extend(f"{resource}.{name}" for name in operation.fields)
    return names
