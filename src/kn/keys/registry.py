"""KN's key space: kn-ontology's core kinds, book-ocr's published kinds and KN's own.

KN calls kn-ontology for every canonical form, derivation and pattern. The runtime never imports
book-ocr. It reads the reviewed copy of the manifest that book-ocr publishes, by its pinned digest,
so KN's registry is a verified superset of the snapshot that a book package names.
"""

import json
import re
from collections.abc import Mapping
from datetime import UTC, date, datetime
from functools import cache
from importlib.resources import files
from typing import Annotated, Any, Final

from kn_ontology.contracts.key_registry import Negative, Positive, Registry
from kn_ontology.keys import DIGEST_PATTERN, Identity, KeySpace, key_pattern
from pydantic import StrictStr, StringConstraints

from kn.keys.kinds import RECIPES
from kn.keys.recipe import Vectors

__all__ = [
    "DIGEST_PATTERN",
    "DIGEST_TEXT",
    "Digest",
    "derive",
    "derived",
    "fits_key",
    "in_key_range",
    "key_space",
    "pattern",
    "registry",
]

# The kind registry snapshot that every key in a book package was derived under. A package carries
# only this digest, so KN accepts exactly the manifest it reviewed.
KEY_REGISTRY_SHA256: Final = "3fad7d540511e53da5e533912631588a8e87617163ce9a85843bbefdd0b44745"
# KN's own snapshot. A changed or added kind changes it, and a frozen kind never changes.
KN_REGISTRY_SHA256: Final = "699eb160b9e0a611632a3feda1abeac0094b93ed146411727a85e718a976b39f"
# A canonical key input has at most 65,536 bytes. The rest is for names, digests and references.
_MAX_OUTSIDE_TEXT_BYTES: Final = 60_000
_RESOURCES: Final = files("kn") / "contracts" / "resources" / "keys"
_BOOK_OCR: Final = "book-ocr-3.1.0.json"
_VECTORS: Final = "kn-vectors.json"

# A daily key holds its day since 1970 in 16 bits.
_FIRST_DAY: Final = date(1970, 1, 1)
_DAYS: Final = 1 << 16

# A full SHA-256 as text: 64 lowercase hexadecimal characters. Match the whole value.
DIGEST_TEXT: Final = re.compile(DIGEST_PATTERN)
Digest = Annotated[StrictStr, StringConstraints(pattern=DIGEST_PATTERN)]


@cache
def book_ocr_registry() -> Registry:
    """The reviewed manifest; other bytes or another digest are refused."""
    return Registry.read((_RESOURCES / _BOOK_OCR).read_bytes(), KEY_REGISTRY_SHA256)


@cache
def registry() -> Registry:
    """The merged allocation snapshot, which must have the pinned digest."""
    vectors = _vectors()
    merged = book_ocr_registry().extend(*(item.kind(vectors[item.label]) for item in RECIPES))
    if merged.digest != KN_REGISTRY_SHA256:
        raise ValueError("the KN key registry differs from its reviewed snapshot")
    return merged


def _vectors() -> dict[str, Vectors]:
    data: dict[str, Any] = json.loads((_RESOURCES / _VECTORS).read_text(encoding="ascii"))
    return {
        label: Vectors(
            tuple(Positive.model_validate(item) for item in entry["positive"]),
            tuple(Negative.model_validate(item) for item in entry["negative"]),
        )
        for label, entry in data.items()
    }


@cache
def key_space() -> KeySpace:
    """Validates every allocation and replays every vector, once per process."""
    return KeySpace(registry(), history=(book_ocr_registry(),))


def derive(label: str, fields: Mapping[str, object]) -> Identity:
    """The canonical identity and key of one record from its explicitly projected fields."""
    return key_space().derive(label, dict(fields))


def in_key_range(at: datetime) -> bool:
    """Whether a key that starts with the day of `at` exists: 1970-01-01 to 2149-06-06 in UTC."""
    return 0 <= (at.astimezone(UTC).date() - _FIRST_DAY).days < _DAYS


def fits_key(*texts: str) -> bool:
    """Whether these outside texts fit in one key with every other member of its recipe.

    A text that does not fit has no key. Refuse it before anything that a rebuild reads again is
    stored, because the derivation would then stop every rebuild.
    """
    return sum(len(json.dumps(text)) for text in texts) <= _MAX_OUTSIDE_TEXT_BYTES


def derived(label: str, key: str, fields: Mapping[str, object]) -> bool:
    """Whether `key` is the key of these fields. Fields that the recipe refuses derive no key."""
    try:
        return derive(label, fields).text == key
    except ValueError:
        return False


@cache
def pattern(*labels: str) -> str:
    """The text form of a key of exactly these kinds, as one anchored alternative per kind."""
    return key_pattern(*labels, registry=registry())
