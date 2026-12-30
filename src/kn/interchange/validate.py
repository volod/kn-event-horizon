"""Validate one interchange document against its compiled schema and semantic rules."""

from typing import Any

from jsonschema import Draft202012Validator, ValidationError

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.model import RECORD_DOCUMENTS, InterchangeContract
from kn.interchange.packages import loss_problems, manifest_problems
from kn.interchange.records import identifier_problems, record_problems
from kn.interchange.schema import compile_schemas
from kn.interchange.values import claim_key_problem

_SCHEMAS: dict[str, dict[str, dict[str, Any]]] = {}
_REFERENCE = frozenset(
    {
        "class",
        "field_id",
        "kn_id",
        "relation_type",
        "source_class",
        "source_kn_id",
        "subject_class",
        "subject_kn_id",
        "target_class",
        "target_kn_id",
    }
)
_HINTS = {
    "additionalProperties": "omit properties the contract does not define",
    "anyOf": "match a permitted shape",
    "const": "use the required value",
    "enum": "use a permitted value",
    "format": "use the required format",
    "maxItems": "omit extra items",
    "maxLength": "use a shorter value",
    "maximum": "use a value in range",
    "minItems": "include the required items",
    "minLength": "use a non-empty value",
    "minimum": "use a value in range",
    "not": "omit a property this shape forbids",
    "oneOf": "match one permitted shape",
    "pattern": "use the required pattern",
    "type": "use the required type",
    "uniqueItems": "use each item once",
}


def validate(document: dict[str, Any], schema_name: str, contract: InterchangeContract) -> None:
    """Raise every schema and semantic diagnostic. A valid document returns nothing."""
    schemas = _schemas(contract)
    if schema_name not in schemas:
        raise InterchangeError([problem((), "schema", "use a known interchange document")])
    if not isinstance(document, dict):
        raise InterchangeError([problem((), "type", "use a JSON object")])
    found = _schema_problems(document, schemas[schema_name])
    found.extend(_semantic(document, schema_name, contract))
    if found:
        raise InterchangeError(found)


def valid_identifier(item: dict[str, Any], contract: InterchangeContract) -> bool:
    """Whether the contract can carry this identifier on an object."""
    schema = _schemas(contract)["object_record"]["$defs"]["identifier"]
    return Draft202012Validator(schema).is_valid(item) and not identifier_problems([item])


def _schemas(contract: InterchangeContract) -> dict[str, dict[str, Any]]:
    cached = _SCHEMAS.get(contract.digest)
    if cached is None:
        cached = compile_schemas(contract)
        _SCHEMAS[contract.digest] = cached
    return cached


def _semantic(
    document: dict[str, Any], schema_name: str, contract: InterchangeContract
) -> list[ContractError]:
    if schema_name in RECORD_DOCUMENTS:
        return record_problems(document, schema_name, contract)
    if schema_name == "package_manifest":
        return manifest_problems(document, contract)
    return loss_problems(document, contract)


def _schema_problems(document: dict[str, Any], schema: dict[str, Any]) -> list[ContractError]:
    validator = Draft202012Validator(schema)
    return [_schema_problem(error) for error in validator.iter_errors(document)]


def _schema_problem(error: ValidationError) -> ContractError:
    path = tuple(error.absolute_path)
    if path and path[-1] == "claim_key":
        return claim_key_problem(path)
    return problem(path, _rule(path), _hint(error))


def _rule(path: Location) -> str:
    if "verification" in path:
        return "verification"
    leaf = "" if not path else str(path[-1])
    if leaf == "missing_reason":
        return "missing_reason"
    if leaf == "contract_version":
        return "version"
    if leaf in _REFERENCE:
        return "reference"
    return "schema"


def _hint(error: ValidationError) -> str:
    required = error.validator_value
    if (
        error.validator == "required"
        and isinstance(error.instance, dict)
        and isinstance(required, list)
    ):
        missing = [
            name for name in required if isinstance(name, str) and name not in error.instance
        ]
        if missing:
            return "include " + ", ".join(missing)
    return _HINTS.get(str(error.validator), "satisfy the contract schema")
