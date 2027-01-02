"""Typed shape of the vendor information coverage matrix, contracts/core/supply/coverage.yaml."""

from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from kn.review.model import Frozen, Text

type FieldId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")]
type FieldIds = tuple[FieldId, ...]
type FieldType = Literal[
    "text",
    "identifier",
    "enum",
    "integer",
    "decimal",
    "quantity",
    "date",
    "datetime",
    "uri",
    "currency",
    "country",
    "language",
    "boolean",
    "relation",
    "hash",
    "json",
    "classification",
]
type ValueType = Literal[
    "text", "enum", "list", "count", "quantity", "range", "curve", "dimensions"
]
type Decision = Literal[
    "core",
    "organization",
    "parameter",
    "classification",
    "domain_observation",
    "domain_provenance",
    "domain_class",
]
# Value types that carry a unit; the others are dimensionless by construction.
UNIT_VALUE_TYPES: frozenset[str] = frozenset({"quantity", "range", "curve", "dimensions"})
# Decisions that map a dictionary row onto fields of this matrix.
MAPPING_DECISIONS: frozenset[str] = frozenset({"core", "organization"})
# A by_modality parameter states the sensor modality that selects its unit as this condition.
MODALITY_CONDITION = "modality"


class SupplyField(Frozen):
    id: FieldId
    owner_class: Text = Field(alias="class")
    type: FieldType
    unit: Text | None = None
    enum: tuple[Text, ...] | None = None
    observed: bool = False
    per_jurisdiction: bool = False
    note: Text | None = None

    @model_validator(mode="after")
    def shape(self) -> Self:
        if (self.type == "enum") != bool(self.enum):
            raise ValueError(f"{self.id}: an enum field, and only one, lists its values")
        if (self.type == "quantity") != (self.unit is not None):
            raise ValueError(f"{self.id}: a quantity field, and only one, declares a unit")
        return self


class Exclusion(Frozen):
    kind: Literal["no_permitted_source", "raw_only", "out_of_scope"]
    reason: Text


class Item(Frozen):
    """One content item of a specification group: field IDs or a recorded exclusion."""

    content: Text
    fields: FieldIds = ()
    exclusion: Exclusion | None = None
    unsourced: Text | None = None
    note: Text | None = None

    @model_validator(mode="after")
    def mapped_or_excluded(self) -> Self:
        if bool(self.fields) == (self.exclusion is not None):
            raise ValueError(f"{self.content!r}: give field IDs or an exclusion, not both")
        if self.exclusion is not None and self.unsourced is not None:
            raise ValueError(f"{self.content!r}: an excluded item has no source note")
        return self


class Group(Frozen):
    id: Text
    label: Text
    spec_content: Text
    fields: tuple[SupplyField, ...] = Field(min_length=1)
    items: tuple[Item, ...] = Field(min_length=1)


class ChannelField(Frozen):
    """One documented native field and its single classification."""

    native: Text | tuple[Text, ...]
    mapped: FieldIds = ()
    raw_only: Text | None = None
    excluded: Text | None = None

    @property
    def natives(self) -> tuple[str, ...]:
        return (self.native,) if isinstance(self.native, str) else self.native

    @model_validator(mode="after")
    def one_classification(self) -> Self:
        if not self.natives:
            raise ValueError("a channel field names at least one native field")
        chosen = [bool(self.mapped), self.raw_only is not None, self.excluded is not None]
        if sum(chosen) != 1:
            raise ValueError(f"{self.natives[0]}: classify as mapped, raw_only or excluded")
        return self


class Documentation(Frozen):
    uri: Text
    read: bool
    note: Text | None = None


class Licence(Frozen):
    terms: Literal["read", "not_read"]
    terms_uri: Text | None = None
    export_policy: Literal["forbidden", "restricted", "permitted", "owner_private", "unknown"]
    caching: Text
    redistribution: Text
    attribution: Text | None = None
    note: Text | None = None
    blocker: Text | None = None

    @model_validator(mode="after")
    def evidence(self) -> Self:
        if self.terms == "read" and self.terms_uri is None:
            raise ValueError("read terms name their URI")
        if self.terms == "not_read" and self.blocker is None:
            raise ValueError("unread terms record a blocker")
        if self.terms == "not_read" and self.export_policy not in {"unknown", "forbidden"}:
            raise ValueError("unread terms cannot permit export")
        return self


class Channel(Frozen):
    id: Text
    name: Text
    kind: Literal["distributor_api", "aggregator_api", "manufacturer_web", "counterpart_api"]
    source_ids: tuple[Text, ...]
    access: Literal["documented", "partial", "blocked"]
    blocker: Text | None = None
    documentation: tuple[Documentation, ...] = Field(min_length=1)
    licence: Licence
    fields: tuple[ChannelField, ...]

    @model_validator(mode="after")
    def access_evidence(self) -> Self:
        if (self.access == "documented") == (self.blocker is not None):
            raise ValueError(f"{self.id}: only a partial or blocked channel records a blocker")
        if (self.access == "blocked") == bool(self.fields):
            raise ValueError(f"{self.id}: a blocked channel, and only one, has no fields")
        return self


class DecisionKind(Frozen):
    owner: Text
    meaning: Text


type ConditionName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]


class DictionaryRow(Frozen):
    row: int = Field(ge=1, strict=True)
    profile: Text
    field: Text
    decision: Decision
    maps_to: FieldIds = ()
    id: FieldId | None = None
    value: ValueType | None = None
    unit: Text | None = None
    units: tuple[Text, ...] | None = Field(default=None, min_length=2)
    unit_rule: Literal["by_modality"] | None = None
    x_unit: Text | None = None
    conditions: tuple[ConditionName, ...] | None = None

    @model_validator(mode="after")
    def decided(self) -> Self:
        label = f"row {self.row} {self.profile}.{self.field}"
        if (self.decision in MAPPING_DECISIONS) != bool(self.maps_to):
            raise ValueError(f"{label}: core and organization rows, and only they, map fields")
        typed = (self.id, self.value, self.conditions)
        units = (self.unit, self.units, self.unit_rule)
        if self.decision != "parameter":
            if any(part is not None for part in (*typed, *units, self.x_unit)):
                raise ValueError(f"{label}: only a parameter row declares a typed value")
            return self
        if any(part is None for part in typed):
            raise ValueError(f"{label}: a parameter declares id, value and conditions")
        self._unit_shape(label)
        return self

    def _unit_shape(self, label: str) -> None:
        declared = sum(part is not None for part in (self.unit, self.units, self.unit_rule))
        if declared != (self.value in UNIT_VALUE_TYPES):
            raise ValueError(f"{label}: a quantity-like value, and only one, names one unit form")
        if (self.value == "curve") != (self.x_unit is not None):
            raise ValueError(f"{label}: a curve, and only a curve, names its x-axis unit")
        conditions = self.conditions or ()
        if len(set(conditions)) != len(conditions):
            raise ValueError(f"{label}: condition names repeat")
        if self.unit_rule == "by_modality" and MODALITY_CONDITION not in conditions:
            raise ValueError(f"{label}: a by_modality unit needs the modality condition")

    @property
    def admissible_units(self) -> tuple[str, ...]:
        """Registry symbols that fix the quantity types; empty for by_modality and unitless rows."""
        return self.units or ((self.unit,) if self.unit is not None else ())


class AttributeDictionary(Frozen):
    proposal: Text
    decisions: dict[Decision, DecisionKind]
    rows: tuple[DictionaryRow, ...] = Field(min_length=1)


class Coverage(Frozen):
    schema_version: Literal[1]
    status: Literal["proposed", "fixed"]
    studied_on: Text
    groups: tuple[Group, ...] = Field(min_length=1)
    channels: tuple[Channel, ...] = Field(min_length=1)
    attribute_dictionary: AttributeDictionary
