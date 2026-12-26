"""Convert a key or digest between its text form and the form that PostgreSQL and Parquet store.

KN's code, journals and exports use the text form. A stored key is a UUID and a stored digest is
32 bytes. Both directions refuse a value of another form, so a wrong key never reaches a statement.
"""

from uuid import UUID

from kn.keys.forms import (
    ARCHIVE_VERSION,
    KEY_VERSION,
    KIND_ROLES,
    OPAQUE_VERSION,
    KeyForm,
    KeyFormError,
)
from kn.keys.recipe import ARCHIVE_PREFIX, KN_ID_PREFIX
from kn.keys.registry import key_space

KEY_BYTES = 16
DIGEST_BYTES = 32


def key_uuid(form: KeyForm, text: str) -> UUID:
    """The stored form of a key, KN ID or archive ID that `form` accepts."""
    form.check(text)
    for prefix in (KN_ID_PREFIX, ARCHIVE_PREFIX):
        if text.startswith(prefix):
            return UUID(text.removeprefix(prefix))
    return UUID(hex=text.rpartition("-")[2])


def key_text(form: KeyForm, value: UUID) -> str:
    """The text form of a stored UUID; its version selects the spelling."""
    if value.version == KEY_VERSION and form.kinds:
        text = key_space().to_text(value.bytes)
    elif value.version == OPAQUE_VERSION and form.role == "opaque_id":
        text = f"{KN_ID_PREFIX}{value}"
    elif value.version == ARCHIVE_VERSION and form.role == "archive_identity":
        text = f"{ARCHIVE_PREFIX}{value}"
    else:
        raise KeyFormError(form)
    return form.check(text)


def digest_bytes(form: KeyForm, text: str) -> bytes:
    return bytes.fromhex(form.check(text))


def digest_text(form: KeyForm, value: bytes) -> str:
    return form.check(bytes(value).hex())


def is_key(form: KeyForm) -> bool:
    """Whether the form stores a UUID; every other form is a digest."""
    return form.role in KIND_ROLES | {"opaque_id", "archive_identity"}
