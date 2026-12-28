"""Parsed native records and their mapped or refused results."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from kn.archive.model import Metadata
from kn.identity.matching.observe import Observation
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Citation, Delivery


@dataclass(frozen=True, slots=True)
class NativeRecord:
    """A parsed record: JSON values by native field name, and a JSON Pointer to the record."""

    locator: str
    fields: Mapping[str, Any]
    language: str = "und"
    native_class: str | None = None


@dataclass(frozen=True, slots=True)
class Problem:
    """A value-free quality finding: the rule and the native field it concerns."""

    rule: str
    native: str | None = None


@dataclass(frozen=True, slots=True)
class InvalidRecord:
    record: SourceKey | None
    problems: tuple[Problem, ...]


@dataclass(frozen=True, slots=True)
class RelationRef:
    """A stated relation whose target records resolve to KN IDs after identity resolution."""

    field_id: str
    locator: str
    targets: tuple[tuple[SourceKey, str], ...]


@dataclass(frozen=True, slots=True)
class ObjectRef:
    """A scalar object value whose KN ID belongs to another instance, and the record of its object."""

    field_id: str
    record: SourceKey


@dataclass(frozen=True, slots=True)
class MappedRecord:
    locator: str
    entity_class: str | None
    observation: Observation
    delivery: Delivery
    relations: tuple[RelationRef, ...] = ()
    objects: tuple[ObjectRef, ...] = ()


@dataclass(frozen=True, slots=True)
class Context:
    source_id: str
    capture: Metadata
    contract_digest: str
    citation: Citation | None = None
