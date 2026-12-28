"""Property builders for the interchange ODCS source."""

from typing import Any

from kn.interchange.model import CONTRACT_VERSION

URI = r"^[A-Za-z][A-Za-z0-9+.-]*:\S+$"
LICENCE = r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$"
QUALIFIER = r"^[a-z][a-z0-9_]*$"
FIELD_ID = r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$"
CLASS_ID = r"^core\.[a-z][a-z0-9_]*$"
TERM_ID = r"^[a-z][a-z0-9_]*(\.[A-Za-z0-9_-]+)+$"
PRODUCER = r"^[a-z0-9][a-z0-9-]{0,62}$"
RECORD_VERSION = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
NAMESPACE = r"^[a-z][a-z0-9_]{0,63}$"
PATH = r"^[a-z0-9][a-z0-9._/-]{0,200}$"
REVIEWER = r"^\S+$"
NORMALIZER = r"^[a-z0-9][a-z0-9-]{0,63}$"
UNIT = r"^[A-Za-z0-9][A-Za-z0-9._+/-]{0,31}$"
NATIVE = r"^\S+$"


def _prop(
    owner: str,
    name: str,
    logical: str,
    *,
    required: bool,
    description: str,
    enum: tuple[str, ...] | None = None,
    options: dict[str, Any] | None = None,
    items: dict[str, Any] | None = None,
    physical: str | None = None,
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "name": name,
        "logicalType": logical,
        "required": required,
        "description": description,
        "customProperties": [{"property": "kn.fieldId", "value": f"interchange.{owner}.{name}"}],
    }
    if enum is not None:
        node["customProperties"].append({"property": "kn.enum", "value": list(enum)})
    if options:
        node["logicalTypeOptions"] = options
    if items is not None:
        node["items"] = items
    if physical is not None:
        node["physicalName"] = physical
    return node


def _text(
    owner: str,
    name: str,
    *,
    required: bool,
    description: str,
    pattern: str | None = None,
    minimum: int | None = None,
    maximum: int | None = None,
    enum: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    options: dict[str, Any] = {}
    if pattern is not None:
        options["pattern"] = pattern
    if minimum is not None:
        options["minLength"] = minimum
    if maximum is not None:
        options["maxLength"] = maximum
    return _prop(
        owner,
        name,
        "string",
        required=required,
        description=description,
        enum=enum,
        options=options,
    )


def _stamp(owner: str, name: str, *, required: bool, description: str) -> dict[str, Any]:
    return _prop(owner, name, "timestamp", required=required, description=description)


def _count(
    owner: str, name: str, *, required: bool, description: str, minimum: int
) -> dict[str, Any]:
    return _prop(
        owner,
        name,
        "integer",
        required=required,
        description=description,
        options={"minimum": minimum},
    )


def _ref(
    owner: str, name: str, definition: str, *, required: bool, description: str
) -> dict[str, Any]:
    return _prop(
        owner, name, "object", required=required, description=description, physical=definition
    )


def _refs(
    owner: str,
    name: str,
    definition: str,
    *,
    required: bool,
    description: str,
    minimum: int | None = None,
    maximum: int | None = None,
    unique: bool = False,
) -> dict[str, Any]:
    options: dict[str, Any] = {}
    if minimum is not None:
        options["minItems"] = minimum
    if maximum is not None:
        options["maxItems"] = maximum
    if unique:
        options["uniqueItems"] = True
    return _prop(
        owner,
        name,
        "array",
        required=required,
        description=description,
        options=options,
        items={"logicalType": "object", "physicalName": definition},
    )


def _strings(
    owner: str,
    name: str,
    *,
    required: bool,
    description: str,
    pattern: str | None = None,
    unique: bool = False,
) -> dict[str, Any]:
    items: dict[str, Any] = {"logicalType": "string"}
    if pattern is not None:
        items["logicalTypeOptions"] = {"pattern": pattern}
    options = {"uniqueItems": True} if unique else None
    return _prop(
        owner,
        name,
        "array",
        required=required,
        description=description,
        options=options,
        items=items,
    )


def _version(owner: str) -> dict[str, Any]:
    return _text(
        owner,
        "contract_version",
        required=True,
        description="Interchange contract version of this document.",
        enum=(CONTRACT_VERSION,),
    )
