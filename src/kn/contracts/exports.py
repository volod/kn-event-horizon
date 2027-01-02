"""Engine artifacts derived from one supported logical profile."""

import hashlib
import json
from typing import Any

from kn.contracts.ddl import postgresql_ddl
from kn.contracts.diagnostics import ContractError
from kn.contracts.field_exports import json_field
from kn.contracts.key_profile import avro_key, native_key
from kn.contracts.model import Contract, Field, Table
from kn.contracts.physical import EXACTLY_ONE, EXCLUDES, column_names, extensions, presence_rules
from kn.contracts.postgresql import manifest as postgresql_manifest
from kn.contracts.templates import contract_docs, dbt_sources, pydantic_models


def _avro_type(field: Field, defined: set[str]) -> object:
    if key := native_key(field):
        return avro_key(key, defined)
    types: dict[str, object] = {
        "string": "string",
        "integer": "long",
        "boolean": "boolean",
        "date": {"type": "int", "logicalType": "date"},
        "timestamp": {"type": "long", "logicalType": "timestamp-micros"},
        "number": {
            "type": "bytes",
            "logicalType": "decimal",
            "precision": field.precision,
            "scale": field.scale,
        },
    }
    return types[field.logical_type]


# Avro forbids defining a named type with a primitive type name, in any namespace.
AVRO_PRIMITIVES = frozenset(
    {"null", "boolean", "int", "long", "float", "double", "bytes", "string"}
)


def avro(contract: Contract, table: Table) -> dict[str, Any]:
    if table.name in AVRO_PRIMITIVES:
        number = next(i for i, item in enumerate(contract.tables) if item.name == table.name)
        raise ContractError(
            ("schema", number, "name"),
            "avro",
            "rename tables named after Avro primitive types; those names are reserved",
        )
    fields: list[dict[str, Any]] = []
    defined: set[str] = set()
    for field in table.fields:
        item: dict[str, Any] = {
            "name": field.name,
            "type": _avro_type(field, defined),
            "kn.fieldId": field.field_id,
            "kn.extensions": extensions(field),
        }
        if not field.required:
            accepted = item["type"] if isinstance(item["type"], list) else [item["type"]]
            item.update(type=["null", *accepted], default=None)
        fields.append(item)
    return {
        "type": "record",
        "name": table.name,
        "namespace": f"kn.{contract.schema}",
        "kn.contractVersion": contract.version,
        "kn.contractDigest": contract.digest,
        "kn.extensions": extensions(table),
        "fields": fields,
    }


def elasticsearch(contract: Contract, table: Table) -> dict[str, Any]:
    types = {
        "string": "keyword",
        "integer": "long",
        "boolean": "boolean",
        "date": "date",
        "timestamp": "date",
        "number": "keyword",
    }
    properties = {}
    for field in table.fields:
        item = {"type": types[field.logical_type]}
        if field.logical_type in {"date", "timestamp"}:
            item["format"] = "strict_date" if field.logical_type == "date" else "strict_date_time"
        properties[field.name] = item
    return {
        "dynamic": "strict",
        "date_detection": False,
        "numeric_detection": False,
        "_meta": {
            "contract_version": contract.version,
            "contract_digest": contract.digest,
            "decimal_encoding": "exact base-10 strings",
        },
        "properties": properties,
    }


def json_schema(table: Table) -> dict[str, Any]:
    """Portable wire validation uses exact decimal strings, never JSON floating point."""
    result = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "required": [field.name for field in table.fields if field.required],
        "properties": {field.name: json_field(field) for field in table.fields},
        "x-kn": extensions(table),
    }
    rules = [_json_presence(table, rule) for rule in presence_rules(table)]
    return {**result, "allOf": rules} if rules else result


def _json_presence(table: Table, rule: dict[str, Any]) -> dict[str, Any]:
    """An absent optional property is null, as in SQL and the Pydantic models."""
    present = [
        {"required": [name], "properties": {name: {"not": {"type": "null"}}}}
        for name in column_names(table, rule["fields"])
    ]
    if rule["rule"] == EXACTLY_ONE:
        return {"oneOf": present}
    if rule["rule"] == EXCLUDES:
        return {"anyOf": [{"not": present[0]}, {"not": {"anyOf": present[1:]}}]}
    return {"anyOf": [{"allOf": present}, {"not": {"anyOf": present}}]}


def artifact_json(value: object) -> str:
    """Serialize review artifacts as stable, line-oriented ASCII JSON."""
    return json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n"


def artifacts(contract: Contract) -> dict[str, str]:
    """Generated content is independent of input object order and machine paths."""
    result = {
        "postgresql/metadata.json": artifact_json(postgresql_manifest(contract)),
        "postgresql/schema.sql": postgresql_ddl(contract),
        "pydantic/models.py": pydantic_models(contract),
        # JSON is a YAML 1.2 subset, giving dbt a deterministic, escaped YAML document.
        "dbt/sources.yaml": artifact_json(dbt_sources(contract)),
        "docs/contract.md": contract_docs(contract),
        "contract.json": artifact_json(json.loads(contract.document_json)),
        "references.json": artifact_json(json.loads(contract.references_json)),
    }
    for table in sorted(contract.tables, key=lambda table: table.name):
        for engine, content in [
            ("avro", avro(contract, table)),
            ("elasticsearch", elasticsearch(contract, table)),
            ("jsonschema", json_schema(table)),
        ]:
            result[f"{engine}/{table.name}.json"] = artifact_json(content)
    return result


def artifact_digests(contract: Contract) -> dict[str, str]:
    return {
        name: hashlib.sha256(content.encode()).hexdigest()
        for name, content in artifacts(contract).items()
    }
