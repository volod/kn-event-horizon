"""Generated from the contract. Regenerate instead of editing."""
import builtins as _kn_builtins
import datetime as _kn_datetime
import decimal as _kn_decimal
import typing as _kn_typing

import pydantic as _kn_pydantic


def _kn_instant(value: _kn_datetime.datetime) -> _kn_datetime.datetime:
    try:
        value.astimezone(_kn_datetime.UTC)
    except OverflowError:
        raise ValueError(
            'the UTC value of this timestamp is outside the calendar'
        ) from None
    return value


_KnInstant = _kn_typing.Annotated[
    _kn_pydantic.AwareDatetime, _kn_pydantic.AfterValidator(_kn_instant)
]


class Attributes(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    attribute_id: _kn_builtins.str = _kn_pydantic.Field(alias='attribute_id', description='attributes: attribute id.', json_schema_extra={'x-kn': {'fieldId': 'identity.attributes.attribute_id', 'foreignKey': {'fields': ['attribute_id'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})
    kn_id: _kn_builtins.str = _kn_pydantic.Field(alias='kn_id', description='attributes: kn id.', json_schema_extra={'x-kn': {'fieldId': 'identity.attributes.kn_id', 'foreignKey': {'fields': ['kn_id'], 'table': 'objects', 'targetFields': ['kn_id']}, 'key': {'role': 'opaque_id'}}})
    field_id: _kn_builtins.str = _kn_pydantic.Field(alias='field_id', description='attributes: field id.', json_schema_extra={'x-kn': {'fieldId': 'identity.attributes.field_id', 'key': {'role': 'logical_id'}}})
    original: _kn_builtins.str = _kn_pydantic.Field(alias='original', description='attributes: original.', json_schema_extra={'x-kn': {'fieldId': 'identity.attributes.original'}})
    normalized: _kn_builtins.str = _kn_pydantic.Field(alias='normalized', description='attributes: normalized.', json_schema_extra={'x-kn': {'fieldId': 'identity.attributes.normalized'}})
    normalizer: _kn_builtins.str = _kn_pydantic.Field(alias='normalizer', description='attributes: normalizer.', json_schema_extra={'x-kn': {'fieldId': 'identity.attributes.normalizer'}})
    profile_digest: _kn_builtins.str = _kn_pydantic.Field(alias='profile_digest', description='attributes: profile digest.', json_schema_extra={'x-kn': {'fieldId': 'identity.attributes.profile_digest', 'key': {'role': 'integrity_digest'}}})
    evidence: _kn_builtins.str = _kn_pydantic.Field(alias='evidence', description='attributes: evidence.', json_schema_extra={'x-kn': {'fieldId': 'identity.attributes.evidence', 'key': {'role': 'native_id'}}})

class ChangeSets(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    change_set_id: _kn_builtins.str = _kn_pydantic.Field(alias='change_set_id', description='change_sets: change set id.', json_schema_extra={'x-kn': {'fieldId': 'identity.change_sets.change_set_id', 'foreignKey': {'fields': ['change_set_id'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})
    version_id: _kn_builtins.str = _kn_pydantic.Field(alias='version_id', description='change_sets: version id.', json_schema_extra={'x-kn': {'fieldId': 'identity.change_sets.version_id', 'foreignKey': {'fields': ['version_id'], 'table': 'source_versions', 'targetFields': ['version_id']}, 'key': {'role': 'event_identity'}}})
    changes_json: _kn_builtins.str = _kn_pydantic.Field(alias='changes_json', description='change_sets: changes json.', json_schema_extra={'x-kn': {'fieldId': 'identity.change_sets.changes_json', 'nestedKeys': [{'kinds': ['setitem'], 'path': '/*/item_key', 'role': 'content_key'}, {'path': '/*/previous_hash', 'role': 'version_digest'}, {'path': '/*/current_hash', 'role': 'version_digest'}, {'path': '/*/field_id', 'role': 'logical_id'}]}})

class Identifiers(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    identifier_id: _kn_builtins.str = _kn_pydantic.Field(alias='identifier_id', description='identifiers: identifier id.', json_schema_extra={'x-kn': {'fieldId': 'identity.identifiers.identifier_id', 'foreignKey': {'fields': ['identifier_id'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})
    kn_id: _kn_builtins.str = _kn_pydantic.Field(alias='kn_id', description='identifiers: kn id.', json_schema_extra={'x-kn': {'fieldId': 'identity.identifiers.kn_id', 'foreignKey': {'fields': ['kn_id'], 'table': 'objects', 'targetFields': ['kn_id']}, 'key': {'role': 'opaque_id'}}})
    namespace: _kn_builtins.str = _kn_pydantic.Field(alias='namespace', description='identifiers: namespace.', json_schema_extra={'x-kn': {'fieldId': 'identity.identifiers.namespace', 'key': {'role': 'logical_id'}}})
    value: _kn_builtins.str = _kn_pydantic.Field(alias='value', description='identifiers: value.', json_schema_extra={'x-kn': {'fieldId': 'identity.identifiers.value', 'key': {'role': 'native_id'}}})
    issuer: _kn_builtins.str = _kn_pydantic.Field(alias='issuer', description='identifiers: issuer.', json_schema_extra={'x-kn': {'fieldId': 'identity.identifiers.issuer', 'key': {'role': 'logical_id'}}})
    authority: _kn_typing.Literal['authoritative', 'source_qualified', 'weak'] = _kn_pydantic.Field(alias='authority', description='identifiers: authority.', json_schema_extra={'x-kn': {'enum': ['authoritative', 'source_qualified', 'weak'], 'fieldId': 'identity.identifiers.authority'}})
    valid_from: _KnInstant = _kn_pydantic.Field(alias='valid_from', description='identifiers: valid from.', json_schema_extra={'x-kn': {'fieldId': 'identity.identifiers.valid_from'}})
    valid_to: _KnInstant | None = _kn_pydantic.Field(default=None, alias='valid_to', description='identifiers: valid to.', json_schema_extra={'x-kn': {'fieldId': 'identity.identifiers.valid_to'}})
    evidence: _kn_builtins.str = _kn_pydantic.Field(alias='evidence', description='identifiers: evidence.', json_schema_extra={'x-kn': {'fieldId': 'identity.identifiers.evidence', 'key': {'role': 'native_id'}}})

class LifecycleEvents(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    event_id: _kn_builtins.str = _kn_pydantic.Field(alias='event_id', description='lifecycle_events: event id.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.event_id', 'key': {'role': 'event_identity'}}})
    sequence: _kn_typing.Annotated[_kn_builtins.int, _kn_pydantic.Field(ge=-9223372036854775808, le=9223372036854775807)] = _kn_pydantic.Field(alias='sequence', description='lifecycle_events: sequence.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.sequence'}})
    previous: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='previous', description='lifecycle_events: previous.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.previous', 'foreignKey': {'fields': ['previous'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'hash_link'}}})
    kind: _kn_typing.Literal['minted', 'linked', 'unlinked', 'merged', 'split', 'reclassified', 'retired', 'restored', 'identifier_recorded', 'attribute_recorded', 'version_recorded', 'match_recorded', 'changes_recorded', 'record_seen'] = _kn_pydantic.Field(alias='kind', description='lifecycle_events: kind.', json_schema_extra={'x-kn': {'enum': ['minted', 'linked', 'unlinked', 'merged', 'split', 'reclassified', 'retired', 'restored', 'identifier_recorded', 'attribute_recorded', 'version_recorded', 'match_recorded', 'changes_recorded', 'record_seen'], 'fieldId': 'identity.lifecycle_events.kind'}})
    occurred_at: _KnInstant = _kn_pydantic.Field(alias='occurred_at', description='lifecycle_events: occurred at.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.occurred_at'}})
    actor: _kn_builtins.str = _kn_pydantic.Field(alias='actor', description='lifecycle_events: actor.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.actor', 'key': {'role': 'logical_id'}}})
    reason: _kn_builtins.str = _kn_pydantic.Field(alias='reason', description='lifecycle_events: reason.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.reason'}})
    evidence: _kn_builtins.str = _kn_pydantic.Field(alias='evidence', description='lifecycle_events: evidence.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.evidence', 'key': {'role': 'native_id'}}})
    decision_ref: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='decision_ref', description='lifecycle_events: decision ref.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.decision_ref', 'key': {'role': 'logical_id'}}})
    event_json: _kn_builtins.str = _kn_pydantic.Field(alias='event_json', description='lifecycle_events: event json.', json_schema_extra={'x-kn': {'fieldId': 'identity.lifecycle_events.event_json', 'nestedKeys': [{'path': '/event_id', 'role': 'event_identity'}, {'path': '/previous', 'role': 'hash_link'}, {'path': '/payload/kn_id', 'role': 'opaque_id'}, {'path': '/payload/survivor', 'role': 'opaque_id'}, {'path': '/payload/authoritative/kn_id', 'role': 'opaque_id'}, {'path': '/payload/successors/*', 'role': 'opaque_id'}, {'path': '/payload/assignments/*/successor', 'role': 'opaque_id'}, {'path': '/payload/successor/kn_id', 'role': 'opaque_id'}, {'path': '/payload/profile_digest', 'role': 'integrity_digest'}, {'path': '/payload/match_id', 'role': 'event_identity'}, {'path': '/payload/assignments/*/item_id', 'role': 'event_identity'}, {'path': '/payload/version_id', 'role': 'event_identity'}, {'path': '/payload/parent_link_id', 'role': 'event_identity'}, {'path': '/payload/content_digest', 'role': 'version_digest'}, {'path': '/payload/code_digest', 'role': 'integrity_digest'}, {'kinds': ['stagedfetch'], 'path': '/payload/fetch_id', 'role': 'archive_identity'}, {'path': '/payload/archive_record_id', 'role': 'archive_identity'}, {'path': '/payload/field_hashes/*/digest', 'role': 'version_digest'}, {'kinds': ['setitem'], 'path': '/payload/field_hashes/*/items/*/item_key', 'role': 'content_key'}, {'path': '/payload/field_hashes/*/items/*/digest', 'role': 'version_digest'}, {'path': '/payload/candidates/*/kn_id', 'role': 'opaque_id'}, {'path': '/payload/selected', 'role': 'opaque_id'}, {'path': '/payload/trace/request_digest', 'role': 'version_digest'}, {'path': '/payload/trace/minted_id', 'role': 'opaque_id'}, {'kinds': ['setitem'], 'path': '/payload/changes/*/item_key', 'role': 'content_key'}, {'path': '/payload/changes/*/previous_hash', 'role': 'version_digest'}, {'path': '/payload/changes/*/current_hash', 'role': 'version_digest'}, {'path': '/evidence', 'role': 'native_id'}, {'path': '/decision_ref', 'role': 'logical_id'}, {'path': '/payload/version', 'role': 'native_id'}, {'path': '/actor', 'role': 'logical_id'}, {'path': '/payload/trace/source_version', 'role': 'native_id'}, {'path': '/payload/entity_class', 'role': 'logical_id'}, {'path': '/payload/successor/entity_class', 'role': 'logical_id'}, {'path': '/payload/field_id', 'role': 'logical_id'}, {'path': '/payload/field_hashes/*/field_id', 'role': 'logical_id'}, {'path': '/payload/changes/*/field_id', 'role': 'logical_id'}, {'path': '/payload/candidates/*/features/*/field_id', 'role': 'logical_id'}, {'path': '/payload/namespace', 'role': 'logical_id'}, {'path': '/payload/authoritative/namespace', 'role': 'logical_id'}, {'path': '/payload/value', 'role': 'native_id'}, {'path': '/payload/authoritative/value', 'role': 'native_id'}, {'path': '/payload/record/source', 'role': 'logical_id'}, {'path': '/payload/record/key', 'role': 'native_id'}, {'path': '/payload/anchor/source', 'role': 'logical_id'}, {'path': '/payload/anchor/key', 'role': 'native_id'}, {'path': '/payload/successor/anchor/source', 'role': 'logical_id'}, {'path': '/payload/successor/anchor/key', 'role': 'native_id'}, {'path': '/payload/original', 'role': 'opaque_id'}, {'path': '/payload/normalized', 'role': 'opaque_id'}, {'path': '/payload/issuer', 'role': 'opaque_id'}, {'path': '/payload/authoritative/issuer', 'role': 'opaque_id'}, {'path': '/payload/issuer', 'role': 'logical_id'}, {'path': '/payload/authoritative/issuer', 'role': 'logical_id'}, {'path': '/payload/candidates/*/features/*/left', 'role': 'opaque_id'}, {'path': '/payload/candidates/*/features/*/right', 'role': 'opaque_id'}]}})

class Links(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    link_id: _kn_builtins.str = _kn_pydantic.Field(alias='link_id', description='links: link id.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.link_id', 'foreignKey': {'fields': ['link_id'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})
    record_id: _kn_builtins.str = _kn_pydantic.Field(alias='record_id', description='links: record id.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.record_id', 'foreignKey': {'fields': ['record_id'], 'table': 'source_records', 'targetFields': ['record_id']}, 'key': {'kinds': ['srcrecord'], 'role': 'content_key'}}})
    kn_id: _kn_builtins.str = _kn_pydantic.Field(alias='kn_id', description='links: kn id.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.kn_id', 'foreignKey': {'fields': ['kn_id'], 'table': 'objects', 'targetFields': ['kn_id']}, 'key': {'role': 'opaque_id'}}})
    method: _kn_typing.Literal['authoritative_key', 'existing_link', 'scored_match', 'review_decision', 'minted'] = _kn_pydantic.Field(alias='method', description='links: method.', json_schema_extra={'x-kn': {'enum': ['authoritative_key', 'existing_link', 'scored_match', 'review_decision', 'minted'], 'fieldId': 'identity.links.method'}})
    score: _kn_typing.Annotated[_kn_decimal.Decimal, _kn_pydantic.Field(max_digits=38, decimal_places=18, allow_inf_nan=False)] | None = _kn_pydantic.Field(default=None, alias='score', description='links: score.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.score'}})
    probability: _kn_typing.Annotated[_kn_decimal.Decimal, _kn_pydantic.Field(max_digits=38, decimal_places=18, allow_inf_nan=False)] | None = _kn_pydantic.Field(default=None, alias='probability', description='links: probability.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.probability'}})
    profile_digest: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='profile_digest', description='links: profile digest.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.profile_digest', 'key': {'role': 'integrity_digest'}}})
    profile_version: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='profile_version', description='links: profile version.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.profile_version'}})
    match_id: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='match_id', description='links: match id.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.match_id', 'foreignKey': {'fields': ['match_id'], 'table': 'matches', 'targetFields': ['match_id']}, 'key': {'role': 'event_identity'}}})
    decision_ref: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='decision_ref', description='links: decision ref.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.decision_ref', 'key': {'role': 'logical_id'}}})
    ended_event: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='ended_event', description='links: ended event.', json_schema_extra={'x-kn': {'fieldId': 'identity.links.ended_event', 'foreignKey': {'fields': ['ended_event'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})

class Matches(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    match_id: _kn_builtins.str = _kn_pydantic.Field(alias='match_id', description='matches: match id.', json_schema_extra={'x-kn': {'fieldId': 'identity.matches.match_id', 'foreignKey': {'fields': ['match_id'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})
    record_id: _kn_builtins.str = _kn_pydantic.Field(alias='record_id', description='matches: record id.', json_schema_extra={'x-kn': {'fieldId': 'identity.matches.record_id', 'foreignKey': {'fields': ['record_id'], 'table': 'source_records', 'targetFields': ['record_id']}, 'key': {'kinds': ['srcrecord'], 'role': 'content_key'}}})
    profile_digest: _kn_builtins.str = _kn_pydantic.Field(alias='profile_digest', description='matches: profile digest.', json_schema_extra={'x-kn': {'fieldId': 'identity.matches.profile_digest', 'key': {'role': 'integrity_digest'}}})
    profile_version: _kn_builtins.str = _kn_pydantic.Field(alias='profile_version', description='matches: profile version.', json_schema_extra={'x-kn': {'fieldId': 'identity.matches.profile_version'}})
    candidates_json: _kn_builtins.str = _kn_pydantic.Field(alias='candidates_json', description='matches: candidates json.', json_schema_extra={'x-kn': {'fieldId': 'identity.matches.candidates_json', 'nestedKeys': [{'path': '/*/kn_id', 'role': 'opaque_id'}, {'path': '/*/features/*/field_id', 'role': 'logical_id'}, {'path': '/*/features/*/left', 'role': 'opaque_id'}, {'path': '/*/features/*/right', 'role': 'opaque_id'}]}})
    decision: _kn_typing.Literal['link', 'review', 'mint'] = _kn_pydantic.Field(alias='decision', description='matches: decision.', json_schema_extra={'x-kn': {'enum': ['link', 'review', 'mint'], 'fieldId': 'identity.matches.decision'}})
    selected: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='selected', description='matches: selected.', json_schema_extra={'x-kn': {'fieldId': 'identity.matches.selected', 'foreignKey': {'fields': ['selected'], 'table': 'objects', 'targetFields': ['kn_id']}, 'key': {'role': 'opaque_id'}}})
    decision_ref: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='decision_ref', description='matches: decision ref.', json_schema_extra={'x-kn': {'fieldId': 'identity.matches.decision_ref', 'key': {'role': 'logical_id'}}})

class Objects(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    kn_id: _kn_builtins.str = _kn_pydantic.Field(alias='kn_id', description='objects: kn id.', json_schema_extra={'x-kn': {'fieldId': 'identity.objects.kn_id', 'key': {'role': 'opaque_id'}}})
    entity_class: _kn_builtins.str = _kn_pydantic.Field(alias='entity_class', description='objects: entity class.', json_schema_extra={'x-kn': {'fieldId': 'identity.objects.entity_class', 'key': {'role': 'logical_id'}}})
    state: _kn_typing.Literal['active', 'merged', 'split', 'retired'] = _kn_pydantic.Field(alias='state', description='objects: state.', json_schema_extra={'x-kn': {'enum': ['active', 'merged', 'split', 'retired'], 'fieldId': 'identity.objects.state'}})
    anchor_record_id: _kn_builtins.str = _kn_pydantic.Field(alias='anchor_record_id', description='objects: anchor record id.', json_schema_extra={'x-kn': {'fieldId': 'identity.objects.anchor_record_id', 'foreignKey': {'fields': ['anchor_record_id'], 'table': 'source_records', 'targetFields': ['record_id']}, 'key': {'kinds': ['srcrecord'], 'role': 'content_key'}}})
    mint_event: _kn_builtins.str = _kn_pydantic.Field(alias='mint_event', description='objects: mint event.', json_schema_extra={'x-kn': {'fieldId': 'identity.objects.mint_event', 'foreignKey': {'fields': ['mint_event'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})
    current_redirect: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='current_redirect', description='objects: current redirect.', json_schema_extra={'x-kn': {'fieldId': 'identity.objects.current_redirect', 'foreignKey': {'fields': ['current_redirect'], 'table': 'objects', 'targetFields': ['kn_id']}, 'key': {'role': 'opaque_id'}}})
    revision_event: _kn_builtins.str = _kn_pydantic.Field(alias='revision_event', description='Lifecycle event defining the current object revision.', json_schema_extra={'x-kn': {'fieldId': 'identity.objects.revision_event', 'foreignKey': {'fields': ['revision_event'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})

class Redirects(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    kn_id: _kn_builtins.str = _kn_pydantic.Field(alias='kn_id', description='redirects: kn id.', json_schema_extra={'x-kn': {'fieldId': 'identity.redirects.kn_id', 'foreignKey': {'fields': ['kn_id'], 'table': 'objects', 'targetFields': ['kn_id']}, 'key': {'role': 'opaque_id'}}})
    successor: _kn_builtins.str = _kn_pydantic.Field(alias='successor', description='redirects: successor.', json_schema_extra={'x-kn': {'fieldId': 'identity.redirects.successor', 'foreignKey': {'fields': ['successor'], 'table': 'objects', 'targetFields': ['kn_id']}, 'key': {'role': 'opaque_id'}}})

class SourceRecords(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    record_id: _kn_builtins.str = _kn_pydantic.Field(alias='record_id', description='source_records: record id.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_records.record_id', 'key': {'kinds': ['srcrecord'], 'role': 'content_key'}}})
    source: _kn_builtins.str = _kn_pydantic.Field(alias='source', description='source_records: source.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_records.source', 'key': {'role': 'logical_id'}}})
    native_key: _kn_builtins.str = _kn_pydantic.Field(alias='native_key', description='source_records: native key.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_records.native_key', 'key': {'role': 'native_id'}}})
    last_seen: _KnInstant | None = _kn_pydantic.Field(default=None, alias='last_seen', description='source_records: last seen.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_records.last_seen'}})

class SourceVersions(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    version_id: _kn_builtins.str = _kn_pydantic.Field(alias='version_id', description='source_versions: version id.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.version_id', 'foreignKey': {'fields': ['version_id'], 'table': 'lifecycle_events', 'targetFields': ['event_id']}, 'key': {'role': 'event_identity'}}})
    record_id: _kn_builtins.str = _kn_pydantic.Field(alias='record_id', description='source_versions: record id.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.record_id', 'foreignKey': {'fields': ['record_id'], 'table': 'source_records', 'targetFields': ['record_id']}, 'key': {'kinds': ['srcrecord'], 'role': 'content_key'}}})
    version: _kn_builtins.str = _kn_pydantic.Field(alias='version', description='source_versions: version.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.version', 'key': {'role': 'native_id'}}})
    content_digest: _kn_builtins.str = _kn_pydantic.Field(alias='content_digest', description='source_versions: content digest.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.content_digest', 'key': {'role': 'version_digest'}}})
    field_hashes_json: _kn_builtins.str = _kn_pydantic.Field(alias='field_hashes_json', description='source_versions: field hashes json.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.field_hashes_json', 'nestedKeys': [{'path': '/*/digest', 'role': 'version_digest'}, {'kinds': ['setitem'], 'path': '/*/items/*/item_key', 'role': 'content_key'}, {'path': '/*/items/*/digest', 'role': 'version_digest'}, {'path': '/*/field_id', 'role': 'logical_id'}]}})
    observed_at: _KnInstant = _kn_pydantic.Field(alias='observed_at', description='source_versions: observed at.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.observed_at'}})
    source_updated_at: _KnInstant | None = _kn_pydantic.Field(default=None, alias='source_updated_at', description='source_versions: source updated at.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.source_updated_at'}})
    fetch_id: _kn_builtins.str = _kn_pydantic.Field(alias='fetch_id', description='source_versions: fetch id.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.fetch_id', 'key': {'kinds': ['stagedfetch'], 'role': 'archive_identity', 'unlinked': 'raw_archive'}}})
    archive_record_id: _kn_builtins.str = _kn_pydantic.Field(alias='archive_record_id', description='source_versions: archive record id.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.archive_record_id', 'key': {'role': 'archive_identity', 'unlinked': 'raw_archive'}}})
    code_digest: _kn_builtins.str = _kn_pydantic.Field(alias='code_digest', description='source_versions: code digest.', json_schema_extra={'x-kn': {'fieldId': 'identity.source_versions.code_digest', 'key': {'role': 'integrity_digest'}}})
