"""A small contract with native key columns, under the identity that KN's own recipes name."""

import json
from pathlib import Path
from typing import Any

from kn.contracts import load_contract
from kn.contracts.model import Contract

CONTRACT_ID = "kn.core.evidence"


def column(
    name: str,
    key: dict[str, Any] | None = None,
    *,
    physical: str | None = None,
    primary: bool = False,
    required: bool = False,
    logical: str = "string",
    description: str = "",
    **extensions: Any,
) -> dict[str, Any]:
    """One field; `key` is its `kn.key` value."""
    named = {**({"key": key} if key else {}), **extensions}
    node: dict[str, Any] = {
        "name": name,
        "logicalType": logical,
        "required": required or primary,
        "primaryKey": primary,
        "description": description,
        "customProperties": [
            {"property": f"kn.{extension}", "value": value} for extension, value in named.items()
        ],
    }
    if physical:
        node["physicalType"] = physical
    return node


def content(*kinds: str, **others: Any) -> dict[str, Any]:
    return {"role": "content_key", "kinds": list(kinds), **others}


def reference(table: str, name: str, target: str) -> dict[str, Any]:
    return {"table": table, "fields": [name], "targetFields": [target]}


def evidence() -> list[dict[str, Any]]:
    return [
        column("evidence_id", content("evidence"), physical="uuid", primary=True),
        column(
            "fetch_id",
            {"role": "archive_identity", "kinds": ["stagedfetch"], "unlinked": "raw_archive"},
            physical="uuid",
            required=True,
        ),
        column("code_digest", {"role": "integrity_digest"}, physical="bytea", required=True),
    ]


def claims() -> list[dict[str, Any]]:
    return [
        column("claim_key", content("claim"), physical="uuid", primary=True),
        column(
            "evidence_id",
            content("evidence"),
            physical="uuid",
            required=True,
            foreignKey=reference("evidence_records", "evidence_id", "evidence_id"),
        ),
        column(
            "supersedes",
            content("claim"),
            physical="uuid",
            foreignKey=reference("claims", "supersedes", "claim_key"),
        ),
        column("kn_id", {"role": "opaque_id", "unlinked": "other_contract"}, physical="uuid"),
        column("previous", {"role": "hash_link", "unlinked": "other_contract"}, physical="bytea"),
    ]


def document(**tables: list[dict[str, Any]]) -> dict[str, Any]:
    """The named tables, or the evidence and claim tables, as one storage contract."""
    chosen = tables or {"evidence_records": evidence(), "claims": claims()}
    for name, fields in chosen.items():
        for field in fields:
            field["customProperties"].insert(
                0, {"property": "kn.fieldId", "value": f"example.{name}.{field['name']}"}
            )
    return {
        "apiVersion": "v3.1.0",
        "kind": "DataContract",
        "id": CONTRACT_ID,
        "version": "1.0.0",
        "status": "draft",
        "customProperties": [{"property": "kn.storageSchema", "value": "evidence"}],
        "schema": [
            {"name": name, "logicalType": "object", "physicalType": "table", "properties": fields}
            for name, fields in chosen.items()
        ],
    }


def load(tmp_path: Path, data: dict[str, Any]) -> Contract:
    path = tmp_path / "keys.json"
    path.write_text(json.dumps(data), encoding="ascii")
    return load_contract(path)
