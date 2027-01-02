"""Generated from the contract. Regenerate instead of editing."""
import builtins as _kn_builtins
import datetime as _kn_datetime
import decimal as _kn_decimal
import re as _kn_re
import typing as _kn_typing

import pydantic as _kn_pydantic


def _kn_exact(value: object, info: _kn_pydantic.ValidationInfo) -> object:
    if info.mode != 'json' or not isinstance(value, str):
        return value
    if not _kn_re.fullmatch(
        '^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\\.[0-9]{1,6})?(?:[Zz]|[+-][0-9]{2}:[0-5][0-9])$',
        value,
    ):
        raise ValueError(
            'use an exact timestamp with an explicit UTC offset and at most '
            '6 fraction digits'
        )
    return _kn_datetime.datetime.fromisoformat(value.upper())


def _kn_instant(value: _kn_datetime.datetime) -> _kn_datetime.datetime:
    try:
        value.astimezone(_kn_datetime.UTC)
    except OverflowError:
        raise ValueError(
            'the UTC value of this timestamp is outside the calendar'
        ) from None
    return value


_KnInstant = _kn_typing.Annotated[
    _kn_pydantic.AwareDatetime,
    _kn_pydantic.BeforeValidator(_kn_exact),
    _kn_pydantic.AfterValidator(_kn_instant),
]


class AlternativeLabels(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    term_id: _kn_builtins.str = _kn_pydantic.Field(alias='term_id', description='Reference to terms', json_schema_extra={'x-kn': {'fieldId': 'semantic.alternative_labels.term_id', 'foreignKey': {'fields': ['term_id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    locale: _kn_builtins.str = _kn_pydantic.Field(alias='locale', description='BCP 47 language tag', json_schema_extra={'x-kn': {'fieldId': 'semantic.alternative_labels.locale', 'key': {'role': 'logical_id'}}})
    label: _kn_builtins.str = _kn_pydantic.Field(alias='label', description='Alternative label', json_schema_extra={'x-kn': {'fieldId': 'semantic.alternative_labels.label', 'key': {'role': 'logical_id'}}})
    review_reference: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='review_reference', description='Durable terminology review reference for derived text', json_schema_extra={'x-kn': {'fieldId': 'semantic.alternative_labels.review_reference', 'key': {'role': 'logical_id'}}})
    reviewed_identical: _kn_builtins.bool | None = _kn_pydantic.Field(default=None, alias='reviewed_identical', description='Review explicitly confirms identical English and Ukrainian text', json_schema_extra={'x-kn': {'fieldId': 'semantic.alternative_labels.reviewed_identical'}})

class AttributeDefinitions(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.attribute_definitions.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    entity_class_id: _kn_builtins.str = _kn_pydantic.Field(alias='entity_class_id', description='Reference to entity_classes', json_schema_extra={'x-kn': {'fieldId': 'semantic.attribute_definitions.entity_class_id', 'foreignKey': {'fields': ['entity_class_id'], 'table': 'entity_classes', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    value_type: _kn_typing.Literal['string', 'integer', 'number', 'boolean', 'date', 'timestamp'] = _kn_pydantic.Field(alias='value_type', description='Attribute value type', json_schema_extra={'x-kn': {'enum': ['string', 'integer', 'number', 'boolean', 'date', 'timestamp'], 'fieldId': 'semantic.attribute_definitions.value_type'}})
    unit: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='unit', description='Original unit identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.attribute_definitions.unit', 'key': {'role': 'logical_id'}}})
    quantity_type: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='quantity_type', description='Quantity type identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.attribute_definitions.quantity_type', 'key': {'role': 'logical_id'}}})

class ComparisonProfiles(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.comparison_profiles.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    entity_class_id: _kn_builtins.str = _kn_pydantic.Field(alias='entity_class_id', description='Reference to entity_classes', json_schema_extra={'x-kn': {'fieldId': 'semantic.comparison_profiles.entity_class_id', 'foreignKey': {'fields': ['entity_class_id'], 'table': 'entity_classes', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    condition_set_id: _kn_builtins.str = _kn_pydantic.Field(alias='condition_set_id', description='Reference to condition_sets', json_schema_extra={'x-kn': {'fieldId': 'semantic.comparison_profiles.condition_set_id', 'foreignKey': {'fields': ['condition_set_id'], 'table': 'condition_sets', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})

class ConceptMappings(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_mappings.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    source_id: _kn_builtins.str = _kn_pydantic.Field(alias='source_id', description='Reference to concepts', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_mappings.source_id', 'foreignKey': {'fields': ['source_id'], 'table': 'concepts', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    target_id: _kn_builtins.str = _kn_pydantic.Field(alias='target_id', description='Reference to concepts', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_mappings.target_id', 'foreignKey': {'fields': ['target_id'], 'table': 'concepts', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    mapping_type: _kn_typing.Literal['exactMatch', 'closeMatch', 'broadMatch', 'narrowMatch', 'relatedMatch', 'analyst_crosswalk'] = _kn_pydantic.Field(alias='mapping_type', description='Directional or symmetric mapping', json_schema_extra={'x-kn': {'enum': ['exactMatch', 'closeMatch', 'broadMatch', 'narrowMatch', 'relatedMatch', 'analyst_crosswalk'], 'fieldId': 'semantic.concept_mappings.mapping_type'}})
    method: _kn_builtins.str = _kn_pydantic.Field(alias='method', description='Mapping method', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_mappings.method'}})
    evidence_id: _kn_builtins.str = _kn_pydantic.Field(alias='evidence_id', description='Evidence reference resolved by caller', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_mappings.evidence_id', 'key': {'role': 'logical_id'}}})

class ConceptSchemes(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_schemes.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    origin: _kn_typing.Literal['official', 'kb_normalized', 'kb_extension', 'service_extension', 'native'] = _kn_pydantic.Field(alias='origin', description='Scheme provenance class', json_schema_extra={'x-kn': {'enum': ['official', 'kb_normalized', 'kb_extension', 'service_extension', 'native'], 'fieldId': 'semantic.concept_schemes.origin'}})
    publisher: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='publisher', description='Publishing body', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_schemes.publisher'}})
    edition: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='edition', description='Publication edition', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_schemes.edition'}})
    source_uri: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='source_uri', description='Publication URI', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_schemes.source_uri'}})
    source_sha256: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^[0-9a-f]{64}$')] | None = _kn_pydantic.Field(default=None, alias='source_sha256', description='Checked publication checksum', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_schemes.source_sha256', 'key': {'role': 'integrity_digest'}}})
    verification_state: _kn_typing.Literal['unverified', 'verified'] = _kn_pydantic.Field(alias='verification_state', description='Official publication verification', json_schema_extra={'x-kn': {'enum': ['unverified', 'verified'], 'fieldId': 'semantic.concept_schemes.verification_state'}})
    verification_reason: _kn_builtins.str = _kn_pydantic.Field(alias='verification_reason', description='Evidence or reason verification is unavailable', json_schema_extra={'x-kn': {'fieldId': 'semantic.concept_schemes.verification_reason'}})

class Concepts(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.concepts.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    scheme_id: _kn_builtins.str = _kn_pydantic.Field(alias='scheme_id', description='Reference to concept_schemes', json_schema_extra={'x-kn': {'fieldId': 'semantic.concepts.scheme_id', 'foreignKey': {'fields': ['scheme_id'], 'table': 'concept_schemes', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    parent_id: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='parent_id', description='Reference to concepts', json_schema_extra={'x-kn': {'fieldId': 'semantic.concepts.parent_id', 'foreignKey': {'fields': ['parent_id'], 'table': 'concepts', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    replacement_id: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='replacement_id', description='Reference to concepts', json_schema_extra={'x-kn': {'fieldId': 'semantic.concepts.replacement_id', 'foreignKey': {'fields': ['replacement_id'], 'table': 'concepts', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})

class ConditionSets(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.condition_sets.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})

class ConditionValues(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    condition_set_id: _kn_builtins.str = _kn_pydantic.Field(alias='condition_set_id', description='Reference to condition_sets', json_schema_extra={'x-kn': {'fieldId': 'semantic.condition_values.condition_set_id', 'foreignKey': {'fields': ['condition_set_id'], 'table': 'condition_sets', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    attribute_id: _kn_builtins.str = _kn_pydantic.Field(alias='attribute_id', description='Reference to attribute_definitions', json_schema_extra={'x-kn': {'fieldId': 'semantic.condition_values.attribute_id', 'foreignKey': {'fields': ['attribute_id'], 'table': 'attribute_definitions', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    value: _kn_builtins.str = _kn_pydantic.Field(alias='value', description='Exact original condition value', json_schema_extra={'x-kn': {'fieldId': 'semantic.condition_values.value'}})
    unit: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='unit', description='Original unit identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.condition_values.unit', 'key': {'role': 'logical_id'}}})

class DisjointClasses(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    class_id: _kn_builtins.str = _kn_pydantic.Field(alias='class_id', description='The class of the pair that sorts first', json_schema_extra={'x-kn': {'fieldId': 'semantic.disjoint_classes.class_id', 'foreignKey': {'fields': ['class_id'], 'table': 'entity_classes', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    other_id: _kn_builtins.str = _kn_pydantic.Field(alias='other_id', description='The class of the pair that sorts last', json_schema_extra={'x-kn': {'fieldId': 'semantic.disjoint_classes.other_id', 'foreignKey': {'fields': ['other_id'], 'table': 'entity_classes', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})

class EntityClasses(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_classes.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    parent_id: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='parent_id', description='Reference to entity_classes', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_classes.parent_id', 'foreignKey': {'fields': ['parent_id'], 'table': 'entity_classes', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})

class EntityTags(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    entity_id: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^kn:[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')] = _kn_pydantic.Field(alias='entity_id', description='The object that has the classification. It follows a merge and a split.', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_tags.entity_id', 'key': {'role': 'opaque_id', 'unlinked': 'other_contract'}}})
    concept_id: _kn_builtins.str = _kn_pydantic.Field(alias='concept_id', description='The classification, a concept of a reviewed or native scheme. Its policy holds for the classification field of every scheme.', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_tags.concept_id', 'foreignKey': {'fields': ['concept_id'], 'table': 'concepts', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}, 'updatePolicy': {'emptyValueHandling': 'review', 'freshnessSeconds': 0, 'minimumEvidenceClass': 'secondary', 'minimumSourceRank': 'third_party', 'mode': 'accumulate', 'priorityCriteria': ['source_rank', 'evidence_class', 'data_time'], 'timeBasis': 'observed', 'valueTolerance': 0}}})
    record_id: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^(?:srcrecord-201[0-9a-f]{9}8[0-9a-f]{3}[89ab][0-9a-f]{15})$')] = _kn_pydantic.Field(alias='record_id', description='The source record that states the classification', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_tags.record_id', 'key': {'kinds': ['srcrecord'], 'role': 'content_key', 'unlinked': 'other_contract'}}})
    method: _kn_builtins.str = _kn_pydantic.Field(alias='method', description='How the record gives the classification', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_tags.method', 'key': {'role': 'logical_id'}}})
    evidence_id: _kn_builtins.str = _kn_pydantic.Field(alias='evidence_id', description='The evidence of the statement, in the evidence schema', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_tags.evidence_id', 'key': {'role': 'logical_id'}}})
    verification_state: _kn_typing.Literal['unreviewed', 'corroborated', 'verified', 'disputed', 'rejected'] = _kn_pydantic.Field(alias='verification_state', description='Tag review state', json_schema_extra={'x-kn': {'enum': ['unreviewed', 'corroborated', 'verified', 'disputed', 'rejected'], 'fieldId': 'semantic.entity_tags.verification_state'}})
    valid_from: _KnInstant | None = _kn_pydantic.Field(default=None, alias='valid_from', description='Inclusive validity start', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_tags.valid_from'}})
    valid_to: _KnInstant | None = _kn_pydantic.Field(default=None, alias='valid_to', description='Exclusive validity end', json_schema_extra={'x-kn': {'fieldId': 'semantic.entity_tags.valid_to'}})

class Labels(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    term_id: _kn_builtins.str = _kn_pydantic.Field(alias='term_id', description='Reference to terms', json_schema_extra={'x-kn': {'fieldId': 'semantic.labels.term_id', 'foreignKey': {'fields': ['term_id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    locale: _kn_builtins.str = _kn_pydantic.Field(alias='locale', description='BCP 47 language tag', json_schema_extra={'x-kn': {'fieldId': 'semantic.labels.locale', 'key': {'role': 'logical_id'}}})
    label: _kn_builtins.str = _kn_pydantic.Field(alias='label', description='Preferred label', json_schema_extra={'x-kn': {'fieldId': 'semantic.labels.label'}})
    definition: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='definition', description='Localized definition', json_schema_extra={'x-kn': {'fieldId': 'semantic.labels.definition'}})
    inverse_label: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='inverse_label', description='Inverse relation label', json_schema_extra={'x-kn': {'fieldId': 'semantic.labels.inverse_label'}})
    review_reference: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='review_reference', description='Durable terminology review reference for derived text', json_schema_extra={'x-kn': {'fieldId': 'semantic.labels.review_reference', 'key': {'role': 'logical_id'}}})
    reviewed_identical: _kn_builtins.bool | None = _kn_pydantic.Field(default=None, alias='reviewed_identical', description='Review explicitly confirms identical English and Ukrainian text', json_schema_extra={'x-kn': {'fieldId': 'semantic.labels.reviewed_identical'}})

class NamespaceLabels(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    namespace_id: _kn_builtins.str = _kn_pydantic.Field(alias='namespace_id', description='Reference to namespaces', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespace_labels.namespace_id', 'foreignKey': {'fields': ['namespace_id'], 'table': 'namespaces', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    locale: _kn_builtins.str = _kn_pydantic.Field(alias='locale', description='BCP 47 language tag', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespace_labels.locale', 'key': {'role': 'logical_id'}}})
    label: _kn_builtins.str = _kn_pydantic.Field(alias='label', description='Preferred namespace label', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespace_labels.label'}})
    review_reference: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='review_reference', description='Durable terminology review reference for derived text', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespace_labels.review_reference', 'key': {'role': 'logical_id'}}})
    reviewed_identical: _kn_builtins.bool | None = _kn_pydantic.Field(default=None, alias='reviewed_identical', description='Review explicitly confirms identical English and Ukrainian text', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespace_labels.reviewed_identical'}})

class Namespaces(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Domain-qualified namespace', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespaces.id', 'key': {'role': 'logical_id'}}})
    domain: _kn_builtins.str = _kn_pydantic.Field(alias='domain', description='Domain identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespaces.domain', 'key': {'role': 'logical_id'}}})
    code: _kn_builtins.str = _kn_pydantic.Field(alias='code', description='Scheme or edition namespace code', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespaces.code', 'key': {'role': 'logical_id'}}})
    definition: _kn_builtins.str = _kn_pydantic.Field(alias='definition', description='Namespace definition', json_schema_extra={'x-kn': {'fieldId': 'semantic.namespaces.definition'}})

class ProfileAttributes(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    profile_id: _kn_builtins.str = _kn_pydantic.Field(alias='profile_id', description='Reference to comparison_profiles', json_schema_extra={'x-kn': {'fieldId': 'semantic.profile_attributes.profile_id', 'foreignKey': {'fields': ['profile_id'], 'table': 'comparison_profiles', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    attribute_id: _kn_builtins.str = _kn_pydantic.Field(alias='attribute_id', description='Reference to attribute_definitions', json_schema_extra={'x-kn': {'fieldId': 'semantic.profile_attributes.attribute_id', 'foreignKey': {'fields': ['attribute_id'], 'table': 'attribute_definitions', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    required: _kn_builtins.bool = _kn_pydantic.Field(alias='required', description='Whether absence excludes matched ranking', json_schema_extra={'x-kn': {'fieldId': 'semantic.profile_attributes.required'}})

class RelationTypes(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.relation_types.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    source_class_id: _kn_builtins.str = _kn_pydantic.Field(alias='source_class_id', description='Reference to entity_classes', json_schema_extra={'x-kn': {'fieldId': 'semantic.relation_types.source_class_id', 'foreignKey': {'fields': ['source_class_id'], 'table': 'entity_classes', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    target_class_id: _kn_builtins.str = _kn_pydantic.Field(alias='target_class_id', description='Reference to entity_classes', json_schema_extra={'x-kn': {'fieldId': 'semantic.relation_types.target_class_id', 'foreignKey': {'fields': ['target_class_id'], 'table': 'entity_classes', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    cardinality: _kn_typing.Literal['one_to_one', 'one_to_many', 'many_to_one', 'many_to_many'] = _kn_pydantic.Field(alias='cardinality', description='Allowed endpoint multiplicity', json_schema_extra={'x-kn': {'enum': ['one_to_one', 'one_to_many', 'many_to_one', 'many_to_many'], 'fieldId': 'semantic.relation_types.cardinality'}})
    minimum_evidence: _kn_typing.Literal['primary', 'secondary', 'derived', 'extracted'] = _kn_pydantic.Field(alias='minimum_evidence', description='Minimum evidence class', json_schema_extra={'x-kn': {'enum': ['primary', 'secondary', 'derived', 'extracted'], 'fieldId': 'semantic.relation_types.minimum_evidence'}})
    guarded_errors: _kn_builtins.str = _kn_pydantic.Field(alias='guarded_errors', description='Common errors this relation prevents', json_schema_extra={'x-kn': {'fieldId': 'semantic.relation_types.guarded_errors'}})

class RubricCriteria(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    rubric_id: _kn_builtins.str = _kn_pydantic.Field(alias='rubric_id', description='Reference to rubrics', json_schema_extra={'x-kn': {'fieldId': 'semantic.rubric_criteria.rubric_id', 'foreignKey': {'fields': ['rubric_id'], 'table': 'rubrics', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    attribute_id: _kn_builtins.str = _kn_pydantic.Field(alias='attribute_id', description='Reference to attribute_definitions', json_schema_extra={'x-kn': {'fieldId': 'semantic.rubric_criteria.attribute_id', 'foreignKey': {'fields': ['attribute_id'], 'table': 'attribute_definitions', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    weight: _kn_typing.Annotated[_kn_decimal.Decimal, _kn_pydantic.Field(max_digits=38, decimal_places=18, allow_inf_nan=False)] = _kn_pydantic.Field(alias='weight', description='Positive exact decimal weight', json_schema_extra={'x-kn': {'fieldId': 'semantic.rubric_criteria.weight'}})
    direction: _kn_typing.Literal['minimize', 'maximize'] = _kn_pydantic.Field(alias='direction', description='Preferred value direction', json_schema_extra={'x-kn': {'enum': ['minimize', 'maximize'], 'fieldId': 'semantic.rubric_criteria.direction'}})

class Rubrics(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Stable qualified identifier', json_schema_extra={'x-kn': {'fieldId': 'semantic.rubrics.id', 'foreignKey': {'fields': ['id'], 'table': 'terms', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    profile_id: _kn_builtins.str = _kn_pydantic.Field(alias='profile_id', description='Reference to comparison_profiles', json_schema_extra={'x-kn': {'fieldId': 'semantic.rubrics.profile_id', 'foreignKey': {'fields': ['profile_id'], 'table': 'comparison_profiles', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})

class Terms(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    id: _kn_builtins.str = _kn_pydantic.Field(alias='id', description='Namespace plus native code', json_schema_extra={'x-kn': {'fieldId': 'semantic.terms.id', 'key': {'role': 'logical_id'}}})
    namespace_id: _kn_builtins.str = _kn_pydantic.Field(alias='namespace_id', description='Reference to namespaces', json_schema_extra={'x-kn': {'fieldId': 'semantic.terms.namespace_id', 'foreignKey': {'fields': ['namespace_id'], 'table': 'namespaces', 'targetFields': ['id']}, 'key': {'role': 'logical_id'}}})
    code: _kn_builtins.str = _kn_pydantic.Field(alias='code', description='Original string code, including leading zeroes', json_schema_extra={'x-kn': {'fieldId': 'semantic.terms.code', 'key': {'role': 'logical_id'}}})
    kind: _kn_typing.Literal['entity_class', 'relation_type', 'concept_scheme', 'concept', 'concept_mapping', 'attribute_definition', 'condition_set', 'comparison_profile', 'rubric'] = _kn_pydantic.Field(alias='kind', description='Semantic dataset kind', json_schema_extra={'x-kn': {'enum': ['entity_class', 'relation_type', 'concept_scheme', 'concept', 'concept_mapping', 'attribute_definition', 'condition_set', 'comparison_profile', 'rubric'], 'fieldId': 'semantic.terms.kind'}})
    status: _kn_typing.Literal['draft', 'active', 'deprecated', 'replaced'] = _kn_pydantic.Field(alias='status', description='Lifecycle status; deprecated terms remain resolvable', json_schema_extra={'x-kn': {'enum': ['draft', 'active', 'deprecated', 'replaced'], 'fieldId': 'semantic.terms.status'}})
    definition: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='definition', description='Prose definition when supplied; proposal metadata belongs in provenance', json_schema_extra={'x-kn': {'fieldId': 'semantic.terms.definition'}})
