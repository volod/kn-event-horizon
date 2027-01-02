"""Parsed native records and their mapped or refused results."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from kn.archive.model import Metadata
from kn.identity.matching.observe import Observation
from kn.identity.model import SourceKey
from kn.identity.tracking.blanks import Citation
from kn.identity.tracking.delivery import Delivery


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
    """A stated relation whose target records resolve to KN IDs after identity resolution.

    `many` is a set of targets; otherwise there is one or none. `stated` holds the claim times and
    the revision kind of the record, as its other fields have them. An `observed` relation belongs to a
    row that one version states as a whole.
    """

    field_id: str
    locator: str
    targets: tuple[tuple[SourceKey, str], ...]
    many: bool = True
    stated: Mapping[str, Any] = field(default_factory=dict)
    observed: bool = False


@dataclass(frozen=True, slots=True)
class MappedRecord:
    locator: str
    entity_class: str | None
    observation: Observation
    delivery: Delivery
    relations: tuple[RelationRef, ...] = ()


@dataclass(frozen=True, slots=True)
class Context:
    source_id: str
    capture: Metadata
    contract_digest: str
    citation: Citation | None = None
