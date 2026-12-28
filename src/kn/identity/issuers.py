"""Which identifiers are the same whoever states them, and which belong to their issuer.

A public namespace has one authority for the whole world. A source can name that authority in its own
way, or not at all, so the issuer that it states takes no part. In every other namespace each issuer
has values of its own, and equal values of two issuers say nothing about each other.
"""

from collections.abc import Mapping
from types import MappingProxyType

# The namespace and the value.
type IdentifierKey = tuple[str, str]

# A new entry joins objects of different sources. Add only a registry that never gives one value to
# two objects, under the namespace that sources and packages use.
PUBLIC_ISSUERS: Mapping[str, str] = MappingProxyType(
    {
        "cospar": "COSPAR",
        "gtin": "GS1",
        "lei": "GLEIF",
        "norad": "NORAD",
    }
)


def same_issuer(namespace: str, left: str, right: str) -> bool:
    """Whether equal values of two stated issuers are one identifier."""
    return left == right or namespace in PUBLIC_ISSUERS


def identity_parts(namespace: str, issuer: str, value: str) -> tuple[str, str, str]:
    """The parts that two statements of one identifier share."""
    return namespace, PUBLIC_ISSUERS.get(namespace, issuer), value
