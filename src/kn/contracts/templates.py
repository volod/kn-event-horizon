"""Small typed-model, dbt, and documentation templates for the supported profile."""

import keyword
from typing import Any

from pydantic import BaseModel

from kn.contracts.diagnostics import ContractError
from kn.contracts.key_profile import native_key, python_key
from kn.contracts.model import Contract, Field, Table
from kn.contracts.physical import EXACTLY_ONE, EXCLUDES, column_names, extensions, presence_rules
from kn.contracts.sqlalchemy import INTEGER_MAX, INTEGER_MIN
from kn.instants import FRACTION_DIGITS, TIMESTAMP_PATTERN
from kn.partial_dates import PARTIAL_DATE

# Generated models import nothing from this package, so they hold their own copy of `kn.instants`.
_INSTANT = (
    "",
    "def _kn_exact(value: object, info: _kn_pydantic.ValidationInfo) -> object:",
    "    if info.mode != 'json' or not isinstance(value, str):",
    "        return value",
    "    if not _kn_re.fullmatch(",
    f"        {TIMESTAMP_PATTERN!r},",
    "        value,",
    "    ):",
    "        raise ValueError(",
    "            'use an exact timestamp with an explicit UTC offset and at most '",
    f"            '{FRACTION_DIGITS} fraction digits'",
    "        )",
    "    return _kn_datetime.datetime.fromisoformat(value.upper())",
    "",
    "",
    "def _kn_instant(value: _kn_datetime.datetime) -> _kn_datetime.datetime:",
    "    try:",
    "        value.astimezone(_kn_datetime.UTC)",
    "    except OverflowError:",
    "        raise ValueError(",
    "            'the UTC value of this timestamp is outside the calendar'",
    "        ) from None",
    "    return value",
    "",
    "",
    "_KnInstant = _kn_typing.Annotated[",
    "    _kn_pydantic.AwareDatetime,",
    "    _kn_pydantic.BeforeValidator(_kn_exact),",
    "    _kn_pydantic.AfterValidator(_kn_instant),",
    "]",
    "",
)


def model_name(table: Table) -> str:
    return "".join(part.capitalize() for part in table.name.split("_"))


def pydantic_models(contract: Contract) -> str:
    """Native strict values; JSON mode retains Pydantic's decimal and date encodings."""
    lines = [
        '"""Generated from the contract. Regenerate instead of editing."""',
        "import builtins as _kn_builtins",
        "import datetime as _kn_datetime",
        "import decimal as _kn_decimal",
        "import re as _kn_re",
        "import typing as _kn_typing",
        "",
        "import pydantic as _kn_pydantic",
        "",
    ]
    if any(
        field.logical_type == "timestamp" for table in contract.tables for field in table.fields
    ):
        lines += _INSTANT
    names: set[str] = set()
    positions = {table.name: number for number, table in enumerate(contract.tables)}
    for table in sorted(contract.tables, key=lambda item: item.name):
        name = model_name(table)
        # Imports are private, so only keywords (None, True, False) and repeats are refused.
        if name in names or keyword.iskeyword(name):
            raise ContractError(
                ("schema", positions[table.name], "name"),
                "model",
                "rename tables whose Python class names are reserved or repeated",
            )
        names.add(name)
        lines += [
            "",
            f"class {name}(_kn_pydantic.BaseModel):",
            "    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)",
        ]
        for index, field in enumerate(table.fields):
            lines.append(_model_field(table, field, index))
        lines += _presence_validator(table, name)
    return "\n".join(lines) + "\n"


def _attribute(table: Table, field: Field, index: int) -> str:
    attribute = field.name
    if (
        keyword.iskeyword(attribute)
        or hasattr(BaseModel, attribute)
        or attribute.startswith("model_")
    ):
        attribute = f"kn_field_{index}"
    if attribute != field.name and any(other.name == attribute for other in table.fields):
        raise ContractError((), "model", "rename fields that collide with generated Python aliases")
    return attribute


def _presence_validator(table: Table, name: str) -> list[str]:
    """The same null rules as the SQL checks and JSON Schema; None is the only absent value."""
    rules = presence_rules(table)
    if not rules:
        return []
    attributes = {
        field.name: _attribute(table, field, index) for index, field in enumerate(table.fields)
    }
    named = [
        (rule["rule"], tuple(attributes[n] for n in column_names(table, rule["fields"])))
        for rule in rules
    ]
    counted = tuple((rule == EXACTLY_ONE, names) for rule, names in named if rule != EXCLUDES)
    alone = tuple(names for rule, names in named if rule == EXCLUDES)
    failure = "raise ValueError('presence rule violated: ' + ', '.join(_kn_names))"
    lines = [
        "",
        "    @_kn_pydantic.model_validator(mode='after')",
        f"    def _kn_presence(self) -> {name!r}:",
    ]
    if counted:
        lines += [
            f"        for _kn_exact, _kn_names in {counted!a}:",
            "            _kn_count = sum(getattr(self, _kn_n) is not None for _kn_n in _kn_names)",
            "            if _kn_count not in ((1,) if _kn_exact else (0, len(_kn_names))):",
            f"                {failure}",
        ]
    if alone:
        lines += [
            f"        for _kn_names in {alone!a}:",
            "            _kn_first, *_kn_rest = (getattr(self, _kn_n) for _kn_n in _kn_names)",
            "            if _kn_first is not None and any(_kn_n is not None for _kn_n in _kn_rest):",
            f"                {failure}",
        ]
    return [*lines, "        return self"]


def _model_field(table: Table, field: Field, index: int) -> str:
    attribute = _attribute(table, field, index)
    annotation = _annotation(field)
    default = "" if field.required else "default=None, "
    if not field.required:
        annotation += " | None"
    info = {"x-kn": extensions(field)}
    return (
        f"    {attribute}: {annotation} = _kn_pydantic.Field({default}alias={field.name!r}, "
        f"description={field.description!a}, json_schema_extra={info!a})"
    )


def _annotation(field: Field) -> str:
    if key := native_key(field):
        return python_key(key)
    if field.enum:
        return "_kn_typing.Literal[" + ", ".join(ascii(value) for value in field.enum) + "]"
    if field.partial_date:
        return (
            f"_kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.Field(pattern={PARTIAL_DATE!r})]"
        )
    if field.logical_type == "number":
        return (
            f"_kn_typing.Annotated[_kn_decimal.Decimal, _kn_pydantic.Field(max_digits={field.precision}, "
            f"decimal_places={field.scale}, allow_inf_nan=False)]"
        )
    if field.logical_type == "integer":
        return (
            "_kn_typing.Annotated[_kn_builtins.int, "
            f"_kn_pydantic.Field(ge={INTEGER_MIN}, le={INTEGER_MAX})]"
        )
    return {
        "string": "_kn_builtins.str",
        "boolean": "_kn_builtins.bool",
        "date": "_kn_datetime.date",
        "timestamp": "_KnInstant",
    }[field.logical_type]


def dbt_sources(contract: Contract) -> dict[str, Any]:
    return {
        "version": 2,
        "sources": [
            {
                "name": contract.schema,
                "schema": contract.schema,
                "meta": {"contract_id": contract.contract_id, "contract_digest": contract.digest},
                "tables": [
                    {
                        "name": table.name,
                        "description": table.description,
                        "meta": extensions(table),
                        "columns": [
                            {
                                "name": field.name,
                                "description": field.description,
                                "meta": extensions(field),
                            }
                            for field in table.fields
                        ],
                    }
                    for table in sorted(contract.tables, key=lambda item: item.name)
                ],
            }
        ],
    }


def _cell(value: str) -> str:
    return (
        value.encode("ascii", "backslashreplace").decode().replace("|", "\\|").replace("\n", "<br>")
    )


def contract_docs(contract: Contract) -> str:
    lines = [
        f"# {_cell(contract.contract_id)}",
        "",
        f"Version: {contract.version}",
        "",
        f"Digest: `{contract.digest}`",
        "",
        f"Storage schema: `{contract.schema}`",
        "",
    ]
    for table in sorted(contract.tables, key=lambda item: item.name):
        lines += [
            f"## {table.name}",
            "",
            _cell(table.description),
            "",
            "| Field | Stable ID | Type | Required | Primary key | Description |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for field in table.fields:
            cells = [
                field.name,
                field.field_id,
                field.logical_type,
                str(field.required),
                str(field.primary_key),
                field.description,
            ]
            lines.append("| " + " | ".join(_cell(cell) for cell in cells) + " |")
        lines += [""]
    lines += [
        "## Contract metadata",
        "",
        "All ODCS and KN metadata is retained in `contract.json`.",
        "Reference definitions used for compilation are in `references.json`.",
        "",
    ]
    return "\n".join(lines)
