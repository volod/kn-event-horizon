"""Well-formed keys and archive IDs for tests that need a reference and not its derivation."""

import hashlib
from uuid import NAMESPACE_URL, uuid5

from kn.contracts.model import Field
from kn.contracts.physical import extensions
from kn.keys.forms import DIGEST_ROLES, KIND_ROLES
from kn.keys.registry import registry

KN_ID = "kn:019b76da-a800-7000-8000-0000000000e1"
_CODES = {kind.label: kind.code for kind in registry().kinds}


def sample_key(label: str, name: object = "") -> str:
    """A key of one kind with a value that only `name` decides."""
    digits = hashlib.sha256(f"{label}/{name}".encode()).hexdigest()
    body = f"{_CODES[label]:03x}{digits[:9]}8{digits[9:12]}8{digits[12:27]}"
    return f"{label}-{body}"


def archive_id(name: object) -> str:
    """An archive record or fetch ID, in the form that the archive writes."""
    return uuid5(NAMESPACE_URL, str(name)).urn


def sample_text(field: Field, name: str = "example") -> str:
    """A value that the text column accepts: a key of its declared kind, a digest, or `name`."""
    declared = extensions(field).get("key", {})
    role = declared.get("role")
    if role in KIND_ROLES:
        return sample_key(declared["kinds"][0], name)
    if role in DIGEST_ROLES:
        return hashlib.sha256(name.encode()).hexdigest()
    if role == "archive_identity":
        return archive_id(name)
    return KN_ID if role == "opaque_id" else name
