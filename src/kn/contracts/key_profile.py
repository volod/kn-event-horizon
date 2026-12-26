"""The native storage form of a key column in every artifact that the compiler writes.

A field's `kn.key` role and its ODCS `physicalType` select the form. A key without a physical type
stores text, as a logical or source-native ID does.
"""

from dataclasses import dataclass
from typing import Any

import sqlalchemy as sa

from kn.contracts.key_roles import BYTES, UUID
from kn.contracts.key_storage import storage_type
from kn.contracts.model import Field
from kn.contracts.physical import extensions
from kn.keys.forms import (
    ARCHIVE_VERSION,
    DIGEST_ROLES,
    KEY_VERSION,
    OPAQUE_VERSION,
    KeyForm,
    text_patterns,
)
from kn.keys.native import DIGEST_BYTES, KEY_BYTES
from kn.keys.registry import registry

AVRO_NAMESPACE = "kn.key"
_AVRO_NAMES = {"opaque_id": "kn_id", "archive_identity": "archive_id"}
_AVRO_DIGEST = "sha256"
# Bytes of a UUID that hold its version and variant, and the RFC 9562 variant in the top two bits.
_VERSION_BYTE = 6
_VARIANT_BYTE = 8
_VARIANT_MASK = 0b1100_0000
_RFC_VARIANT = 0b1000_0000


@dataclass(frozen=True)
class NativeKey:
    """A key or digest column in its native form, 16 or 32 bytes wide."""

    role: str
    kinds: tuple[str, ...]

    @property
    def is_digest(self) -> bool:
        return self.role in DIGEST_ROLES

    @property
    def patterns(self) -> tuple[str, ...]:
        return text_patterns(self.role, self.kinds)


def native_key(field: Field) -> NativeKey | None:
    """The native form of the column, or None when it stores text or holds no key."""
    if field.physical_type not in {UUID, BYTES}:
        return None
    declared = extensions(field)["key"]
    return NativeKey(declared["role"], tuple(declared.get("kinds", ())))


def native_column_type(key: NativeKey) -> sa.types.TypeEngine[Any]:
    return storage_type(KeyForm(key.role, key.kinds))


def key_check(field: Field, column: sa.Column[Any]) -> sa.ColumnElement[bool]:
    """A check that is true or false for every value, and true for NULL only when it may be NULL.

    PostgreSQL accepts a check whose result is unknown. The rule therefore reads bytes, which are
    never null for a value, and `IS TRUE` closes the result.
    """
    key = native_key(field)
    assert key is not None
    valid = _digest_length(column) if key.is_digest else _uuid_forms(key, column)
    definite = valid.is_(sa.true())
    return definite if field.required else sa.or_(column.is_(None), definite)


def _digest_length(column: sa.Column[Any]) -> sa.ColumnElement[bool]:
    return sa.func.octet_length(column) == DIGEST_BYTES


def _uuid_forms(key: NativeKey, column: sa.Column[Any]) -> sa.ColumnElement[bool]:
    data = sa.func.uuid_send(column)

    def byte(position: int) -> sa.ColumnElement[int]:
        return sa.func.get_byte(data, position, type_=sa.Integer())

    version = byte(_VERSION_BYTE).bitwise_rshift(4)
    forms: list[sa.ColumnElement[bool]] = []
    if key.role == "opaque_id":
        forms.append(version == OPAQUE_VERSION)
    if key.role == "archive_identity":
        forms.append(version == ARCHIVE_VERSION)
    if key.kinds:
        code = byte(0).bitwise_lshift(4).bitwise_or(byte(1).bitwise_rshift(4))
        forms.append(sa.and_(version == KEY_VERSION, code.in_(_codes(key.kinds))))
    variant = byte(_VARIANT_BYTE).bitwise_and(_VARIANT_MASK) == _RFC_VARIANT
    return sa.and_(variant, sa.or_(*forms))


def _codes(kinds: tuple[str, ...]) -> list[int]:
    codes = {kind.label: kind.code for kind in registry().kinds}
    return sorted(codes[kind] for kind in kinds)


def json_schema_key(key: NativeKey) -> dict[str, Any]:
    """One alternative for each accepted kind. The text form is fixed, so no `format` applies."""
    forms = [{"type": "string", "pattern": pattern} for pattern in key.patterns]
    return forms[0] if len(forms) == 1 else {"anyOf": forms}


def avro_key(key: NativeKey, defined: set[str]) -> object:
    """A named `fixed` for each accepted kind; Avro defines a name once and then refers to it."""
    if key.is_digest:
        names = [(_AVRO_DIGEST, DIGEST_BYTES)]
    else:
        fixed = [_AVRO_NAMES[key.role]] if key.role in _AVRO_NAMES else []
        names = [(name, KEY_BYTES) for name in (*fixed, *key.kinds)]
    types = [_avro_fixed(name, size, defined) for name, size in names]
    return types[0] if len(types) == 1 else types


def _avro_fixed(name: str, size: int, defined: set[str]) -> object:
    if name in defined:
        return f"{AVRO_NAMESPACE}.{name}"
    defined.add(name)
    return {"type": "fixed", "name": name, "namespace": AVRO_NAMESPACE, "size": size}


def python_key(key: NativeKey) -> str:
    """The annotation of a generated Pydantic model: the text form, one alternative per kind."""
    return " | ".join(
        "_kn_typing.Annotated[_kn_builtins.str, "
        f"_kn_pydantic.StringConstraints(strict=True, pattern={pattern!r})]"
        for pattern in key.patterns
    )
