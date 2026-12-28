"""Public registry names and values shared by observations, holdings and qualified lookups."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Protocol

from kn.identity.matching.normalizers import normalize

type IdentifierKey = tuple[str, str]


@dataclass(frozen=True)
class Registry:
    issuer: str
    fields: tuple[str, ...]
    normalizer: str = "upper-identifier-v1"


# Only these names (including their profile fields) join values across issuers.
PUBLIC: Mapping[str, Registry] = MappingProxyType(
    {
        "cospar": Registry("COSPAR", ("space.spacecraft.cospar_id",)),
        "gtin": Registry("GS1", ("part.gtin", "variant.gtin"), "gtin-v1"),
        "lei": Registry("GLEIF", ("organization.lei",)),
        "norad": Registry("NORAD", ("space.spacecraft.norad_id",)),
    }
)
_NAMES = {name: key for key, registry in PUBLIC.items() for name in (key, *registry.fields)}
_LEI = re.compile(r"[A-Z0-9]{18}[0-9]{2}")
_COSPAR = re.compile(r"[0-9]{4}-[0-9]{3}[A-Z]{1,3}")
_NORAD = re.compile(r"[0-9]{1,9}")


def _valid_lei(value: str) -> bool:
    if not _LEI.fullmatch(value):
        return False
    # ISO 7064 MOD 97-10. Letters stand for the decimal numbers 10 through 35.
    digits = "".join(str(int(char, 36)) for char in value[:-2])
    return int(value[-2:]) == 98 - int(digits + "00") % 97


def identifier_key(namespace: str, value: str) -> IdentifierKey | None:
    """Return the indexed spelling, or None for a malformed public identifier."""
    name = _NAMES.get(namespace.strip().lower())
    if name is None:
        return namespace, value
    code = normalize(PUBLIC[name].normalizer, value)
    if code is None:
        return None
    if name == "lei" and not _valid_lei(code):
        return None
    if name == "cospar" and not _COSPAR.fullmatch(code):
        return None
    if name == "norad":
        return (name, code.lstrip("0")) if _NORAD.fullmatch(code) and int(code) else None
    return name, code


class _Identifier(Protocol):
    namespace: str
    value: str


def canonicalize(item: _Identifier) -> None:
    """Set the indexed spelling during model validation, keeping the issuer as stated."""
    key = identifier_key(item.namespace, item.value)
    if key is None:
        raise ValueError(f"invalid public identifier in {item.namespace}")
    object.__setattr__(item, "namespace", key[0])
    object.__setattr__(item, "value", key[1])


def same_issuer(namespace: str, left: str, right: str) -> bool:
    """Whether equal values of two stated issuers are one identifier."""
    return left == right or namespace in PUBLIC


def identity_parts(namespace: str, issuer: str, value: str) -> tuple[str, str, str]:
    """The parts that two statements of one canonical identifier share."""
    registry = PUBLIC.get(namespace)
    return namespace, registry.issuer if registry else issuer, value
