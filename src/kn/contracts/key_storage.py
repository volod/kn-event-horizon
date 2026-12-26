"""Column types that store a key natively and give KN's code its text form.

Statements bind and return text. The value is converted once at this boundary, so a caller never
handles `uuid.UUID` or `bytes`, and a value of another form is refused before a statement runs.
"""

from typing import Any
from uuid import UUID

import sqlalchemy as sa

from kn.keys.forms import KeyForm
from kn.keys.native import digest_bytes, digest_text, is_key, key_text, key_uuid


class KeyColumn(sa.types.TypeDecorator[str]):
    """A `uuid` column whose Python value is the text form of a key, KN ID or archive ID."""

    impl = sa.Uuid
    cache_ok = True

    def __init__(self, form: KeyForm) -> None:
        super().__init__()
        self.form = form

    def process_bind_param(self, value: str | None, dialect: sa.Dialect) -> UUID | None:
        return None if value is None else key_uuid(self.form, value)

    def process_result_value(self, value: Any | None, dialect: sa.Dialect) -> str | None:
        return None if value is None else key_text(self.form, value)


class DigestColumn(sa.types.TypeDecorator[str]):
    """A `bytea` column of 32 bytes whose Python value is 64 lowercase hexadecimal characters."""

    impl = sa.LargeBinary
    cache_ok = True

    def __init__(self, form: KeyForm) -> None:
        super().__init__()
        self.form = form

    def process_bind_param(self, value: str | None, dialect: sa.Dialect) -> bytes | None:
        return None if value is None else digest_bytes(self.form, value)

    def process_result_value(self, value: Any | None, dialect: sa.Dialect) -> str | None:
        return None if value is None else digest_text(self.form, value)


def key_form(column: sa.ColumnElement[Any]) -> KeyForm | None:
    """The form of a key or digest column, or None for a column of another type."""
    kind = column.type
    return kind.form if isinstance(kind, KeyColumn | DigestColumn) else None


def storage_type(form: KeyForm) -> sa.types.TypeEngine[Any]:
    return KeyColumn(form) if is_key(form) else DigestColumn(form)
