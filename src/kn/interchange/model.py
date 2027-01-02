"""Versioned interchange documents and the frozen field and class catalogs."""

from dataclasses import dataclass
from typing import Annotated, Any, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from kn.review.model import Frozen, Text

FieldId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")]
ClassId = Annotated[str, StringConstraints(pattern=r"^core\.[a-z][a-z0-9_]*$")]

CONTRACT_ID = "kn.interchange"
CONTRACT_VERSION = "0.1.0"
CATALOG_ROOT = ("contracts", "interchange", CONTRACT_VERSION)
GENERATED_ROOT = ("generated", "interchange", CONTRACT_VERSION)

CHANGES = ("added", "changed", "unchanged", "emptied", "not_stated")
LIFECYCLE_STATES = ("active", "merged", "split", "retired")
AUTHORITIES = ("authoritative", "source_qualified", "weak")
ATTRIBUTIONS = ("local", "external")
VERIFICATION_SCOPES = ("record", "field")
PURPOSES = ("factual", "publication", "terminology", "integrity", "workflow")
MISSING_REASONS = (
    "source_empty",
    "not_found",
    "not_disclosed",
    "requires_vendor_quote",
    "cannot_verify",
    "not_applicable",
)
EXPORT_POLICIES = ("forbidden", "restricted", "permitted", "owner_private", "unknown")
PACKAGE_KINDS = ("full", "delta")
LOSS_KINDS = ("rights_excluded", "unrepresentable", "verification_unsupported")
EXCLUSION_REASONS = ("rights", "unrepresentable", "verification")
MEDIA_TYPES = ("application/json", "application/x-ndjson")
VALUE_KINDS = (
    "text",
    "enum",
    "integer",
    "decimal",
    "boolean",
    "date",
    "timestamp",
    "kn_id",
    "json",
    "concept",
)
LOGICAL_FOR_KIND = {
    "text": "string",
    "enum": "string",
    "kn_id": "string",
    "json": "string",
    "concept": "string",
    "date": "string",
    "timestamp": "timestamp",
    "integer": "integer",
    "decimal": "number",
    "boolean": "boolean",
}
DOCUMENT_FOR_KIND = {
    "object": "object_record",
    "observation": "observation_record",
    "relation": "relation_record",
}
RECORD_DOCUMENTS = frozenset(DOCUMENT_FOR_KIND.values())

type ValueKind = Literal[
    "text", "enum", "integer", "decimal", "boolean", "date", "timestamp", "kn_id", "json", "concept"
]
type ClassKind = Literal["object", "observation", "relation"]
type Compatibility = Literal["stable", "experimental", "deprecated"]


class FieldSpec(Frozen):
    """One interchange field and the storage field it still maps to."""

    field_id: FieldId
    storage_field_id: FieldId
    compatibility: Compatibility
    logical_type: Literal["string", "integer", "number", "boolean", "date", "timestamp"]
    value_kind: ValueKind
    enum: tuple[str, ...] = ()
    unit: Text | None = None
    partial_date: bool = False
    aliases: tuple[FieldId, ...] = ()
    classes: tuple[ClassId, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def shape(self) -> Self:
        if (self.value_kind == "enum") != bool(self.enum):
            raise ValueError("an enum field, and only one, lists its values")
        if self.partial_date and self.value_kind != "date":
            raise ValueError("only a date field is a partial date")
        if self.unit is not None and self.value_kind != "decimal":
            raise ValueError("only a decimal field declares a normalized unit")
        if self.logical_type != LOGICAL_FOR_KIND[self.value_kind]:
            raise ValueError("value kind does not match the storage logical type")
        if len(set(self.classes)) != len(self.classes) or len(set(self.aliases)) != len(
            self.aliases
        ):
            raise ValueError("classes and aliases are unique")
        if self.field_id in self.aliases:
            raise ValueError("an alias does not repeat the field ID")
        return self


class AttributeSpec(Frozen):
    field_id: FieldId
    normalizer: Text


class ClassSpec(Frozen):
    """An object, observation or relation class an adapter can address."""

    id: ClassId
    kind: ClassKind
    blocking_keys: tuple[tuple[FieldId, ...], ...] = ()
    attributes: tuple[AttributeSpec, ...] = ()
    subject_classes: tuple[ClassId, ...] = ()
    relation_type: ClassId | None = None
    source_class: ClassId | None = None
    target_class: ClassId | None = None

    @model_validator(mode="after")
    def shape(self) -> Self:
        if self.kind == "object":
            _object_shape(self)
        elif self.kind == "observation":
            _observation_shape(self)
        else:
            _relation_shape(self)
        return self


def _object_shape(spec: ClassSpec) -> None:
    if not spec.blocking_keys or not spec.attributes:
        raise ValueError("an object class declares blocking keys and attributes")
    if spec.subject_classes or spec.relation_type or spec.source_class or spec.target_class:
        raise ValueError("an object class has no subject or relation endpoints")


def _observation_shape(spec: ClassSpec) -> None:
    if not spec.subject_classes:
        raise ValueError("an observation class names subject classes")
    if spec.blocking_keys or spec.attributes or spec.relation_type:
        raise ValueError("an observation class has no identity or relation endpoints")
    if spec.source_class or spec.target_class:
        raise ValueError("an observation class has no relation endpoints")


def _relation_shape(spec: ClassSpec) -> None:
    if not (spec.relation_type and spec.source_class and spec.target_class):
        raise ValueError("a relation class names its type and endpoints")
    if spec.blocking_keys or spec.attributes or spec.subject_classes:
        raise ValueError("a relation class has no identity attributes or subjects")


@dataclass(frozen=True)
class InterchangeContract:
    """The compiled-from source of contract `0.1.0`, before JSON Schema is emitted."""

    version: str
    digest: str
    document: dict[str, Any]
    fields_document: dict[str, Any]
    classes_document: dict[str, Any]
    fields: tuple[FieldSpec, ...]
    classes: tuple[ClassSpec, ...]
    fields_by_id: dict[str, FieldSpec]
    classes_by_id: dict[str, ClassSpec]

    @property
    def contract_id(self) -> str:
        return CONTRACT_ID


def document_name(contract: InterchangeContract, class_id: str) -> str | None:
    """The JSON Schema document that carries one class, if the class is in the catalog."""
    spec = contract.classes_by_id.get(class_id)
    if spec is None:
        return None
    return DOCUMENT_FOR_KIND[spec.kind]
