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


class Approvals(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    approval_id: _kn_builtins.str = _kn_pydantic.Field(alias='approval_id', description='Deterministic approval id', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.approval_id', 'key': {'kinds': ['xapproval'], 'role': 'content_key'}}})
    plan_id: _kn_builtins.str = _kn_pydantic.Field(alias='plan_id', description='Plan this decision covers', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.plan_id', 'foreignKey': {'fields': ['plan_id'], 'table': 'plans', 'targetFields': ['plan_id']}, 'key': {'kinds': ['xplan'], 'role': 'operation_key'}}})
    decision: _kn_typing.Literal['approved', 'rejected'] = _kn_pydantic.Field(alias='decision', description='Approval decision', json_schema_extra={'x-kn': {'enum': ['approved', 'rejected'], 'fieldId': 'interchange.approvals.decision'}})
    approver: _kn_builtins.str = _kn_pydantic.Field(alias='approver', description='Synthetic approver id', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.approver', 'key': {'role': 'logical_id'}}})
    approved_at: _KnInstant = _kn_pydantic.Field(alias='approved_at', description='UTC instant of the decision', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.approved_at'}})
    purpose: _kn_typing.Literal['factual', 'publication', 'terminology', 'integrity', 'workflow'] = _kn_pydantic.Field(alias='purpose', description='Review purpose', json_schema_extra={'x-kn': {'enum': ['factual', 'publication', 'terminology', 'integrity', 'workflow'], 'fieldId': 'interchange.approvals.purpose'}})
    target_digest: _kn_builtins.str = _kn_pydantic.Field(alias='target_digest', description='Digest of the exact plan content', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.target_digest', 'key': {'role': 'integrity_digest'}}})
    rights: _kn_typing.Literal['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'] = _kn_pydantic.Field(alias='rights', description='Rights profile of the decision', json_schema_extra={'x-kn': {'enum': ['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'], 'fieldId': 'interchange.approvals.rights'}})
    claim_key: _kn_builtins.str = _kn_pydantic.Field(alias='claim_key', description='SHA-256 claim key cited by this row', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.claim_key', 'key': {'kinds': ['claim', 'srcrecord', 'xobject', 'xplan'], 'role': 'content_key', 'unlinked': 'other_producer'}}})
    origin_uri: _kn_builtins.str = _kn_pydantic.Field(alias='origin_uri', description='Redacted origin URI with no userinfo', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.origin_uri'}})
    fetched_at: _KnInstant = _kn_pydantic.Field(alias='fetched_at', description='UTC instant the cited record was fetched', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.fetched_at'}})
    licence: _kn_builtins.str = _kn_pydantic.Field(alias='licence', description='Licence token of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.licence'}})
    record_version: _kn_builtins.str = _kn_pydantic.Field(alias='record_version', description='Record version of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.approvals.record_version'}})

class Bindings(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    binding_id: _kn_builtins.str = _kn_pydantic.Field(alias='binding_id', description='Deterministic binding id', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.binding_id', 'key': {'kinds': ['xbinding'], 'role': 'content_key'}}})
    counterpart_id: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_id', description='Synthetic counterpart instance id', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.counterpart_id', 'key': {'role': 'logical_id'}}})
    resource: _kn_builtins.str = _kn_pydantic.Field(alias='resource', description='Counterpart resource name', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.resource', 'key': {'role': 'native_id'}}})
    class_id: _kn_builtins.str = _kn_pydantic.Field(alias='class_id', description='Interchange class id of the bound KN object', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.class_id', 'key': {'role': 'logical_id'}}})
    counterpart_key: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_key', description='Counterpart object key', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.counterpart_key', 'key': {'role': 'native_id'}}})
    kn_id: _kn_builtins.str = _kn_pydantic.Field(alias='kn_id', description='Subject KN ID; empty when the binding is a parameter template', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.kn_id', 'key': {'role': 'opaque_id', 'unlinked': 'other_contract'}}})
    series: _kn_builtins.str = _kn_pydantic.Field(alias='series', description='Observation series or template field; empty for an object', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.series'}})
    binding_version: _kn_builtins.str = _kn_pydantic.Field(alias='binding_version', description='Binding generation', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.binding_version'}})
    bound_at: _KnInstant = _kn_pydantic.Field(alias='bound_at', description='UTC instant the binding was recorded', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.bound_at'}})
    status: _kn_typing.Literal['active', 'redirected', 'counterpart_missing', 'closed'] = _kn_pydantic.Field(alias='status', description='Binding status', json_schema_extra={'x-kn': {'enum': ['active', 'redirected', 'counterpart_missing', 'closed'], 'fieldId': 'interchange.bindings.status'}})
    redirect_state: _kn_typing.Literal['none', 'redirect'] = _kn_pydantic.Field(alias='redirect_state', description='Redirect state', json_schema_extra={'x-kn': {'enum': ['none', 'redirect'], 'fieldId': 'interchange.bindings.redirect_state'}})
    redirect_kn_id: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='redirect_kn_id', description='KN ID the binding redirects to', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.redirect_kn_id', 'key': {'role': 'opaque_id', 'unlinked': 'other_contract'}}})
    ended_at: _KnInstant | None = _kn_pydantic.Field(default=None, alias='ended_at', description='UTC instant the binding closed', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.ended_at'}})
    rights: _kn_typing.Literal['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'] = _kn_pydantic.Field(alias='rights', description='Rights profile of the binding', json_schema_extra={'x-kn': {'enum': ['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'], 'fieldId': 'interchange.bindings.rights'}})
    claim_key: _kn_builtins.str = _kn_pydantic.Field(alias='claim_key', description='SHA-256 claim key cited by this row', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.claim_key', 'key': {'kinds': ['claim', 'srcrecord', 'xobject', 'xplan'], 'role': 'content_key', 'unlinked': 'other_producer'}}})
    origin_uri: _kn_builtins.str = _kn_pydantic.Field(alias='origin_uri', description='Redacted origin URI with no userinfo', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.origin_uri'}})
    fetched_at: _KnInstant = _kn_pydantic.Field(alias='fetched_at', description='UTC instant the cited record was fetched', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.fetched_at'}})
    licence: _kn_builtins.str = _kn_pydantic.Field(alias='licence', description='Licence token of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.licence'}})
    record_version: _kn_builtins.str = _kn_pydantic.Field(alias='record_version', description='Record version of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.bindings.record_version'}})

class Conflicts(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    conflict_id: _kn_builtins.str = _kn_pydantic.Field(alias='conflict_id', description='Deterministic conflict id', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.conflict_id', 'key': {'kinds': ['xconflict'], 'role': 'content_key'}}})
    kind: _kn_typing.Literal['duplicate_binding', 'version_mismatch', 'ownership', 'counterpart_missing', 'review'] = _kn_pydantic.Field(alias='kind', description='Conflict kind', json_schema_extra={'x-kn': {'enum': ['duplicate_binding', 'version_mismatch', 'ownership', 'counterpart_missing', 'review'], 'fieldId': 'interchange.conflicts.kind'}})
    binding_id: _kn_builtins.str = _kn_pydantic.Field(alias='binding_id', description='Binding this conflict cites', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.binding_id', 'foreignKey': {'fields': ['binding_id'], 'table': 'bindings', 'targetFields': ['binding_id']}, 'key': {'kinds': ['xbinding'], 'role': 'content_key'}}})
    other_binding_id: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='other_binding_id', description='Second binding of a duplicate-binding conflict', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.other_binding_id', 'foreignKey': {'fields': ['other_binding_id'], 'table': 'bindings', 'targetFields': ['binding_id']}, 'key': {'kinds': ['xbinding'], 'role': 'content_key'}}})
    field_id: _kn_builtins.str = _kn_pydantic.Field(alias='field_id', description='Interchange field ID, or binding', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.field_id', 'key': {'role': 'logical_id'}}})
    kn_id: _kn_builtins.str = _kn_pydantic.Field(alias='kn_id', description='KN ID named by the conflict', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.kn_id', 'key': {'role': 'opaque_id', 'unlinked': 'other_contract'}}})
    counterpart_id: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_id', description='Counterpart instance id', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.counterpart_id', 'key': {'role': 'logical_id'}}})
    resource: _kn_builtins.str = _kn_pydantic.Field(alias='resource', description='Counterpart resource name', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.resource', 'key': {'role': 'native_id'}}})
    class_id: _kn_builtins.str = _kn_pydantic.Field(alias='class_id', description='Interchange class id of the bound KN object', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.class_id', 'key': {'role': 'logical_id'}}})
    counterpart_key: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_key', description='Counterpart object key', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.counterpart_key', 'key': {'role': 'native_id'}}})
    opened_at: _KnInstant = _kn_pydantic.Field(alias='opened_at', description='UTC instant the conflict was recorded', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.opened_at'}})
    resolved_at: _KnInstant | None = _kn_pydantic.Field(default=None, alias='resolved_at', description='UTC instant the conflict closed', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.resolved_at'}})
    plan_id: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='plan_id', description='Plan that recorded the conflict', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.plan_id', 'foreignKey': {'fields': ['plan_id'], 'table': 'plans', 'targetFields': ['plan_id']}, 'key': {'kinds': ['xplan'], 'role': 'operation_key'}}})
    detail_json: _kn_builtins.str = _kn_pydantic.Field(alias='detail_json', description='Canonical JSON object with no credentials', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.detail_json', 'nestedKeys': []}})
    rights: _kn_typing.Literal['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'] = _kn_pydantic.Field(alias='rights', description='Rights profile of the conflict', json_schema_extra={'x-kn': {'enum': ['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'], 'fieldId': 'interchange.conflicts.rights'}})
    claim_key: _kn_builtins.str = _kn_pydantic.Field(alias='claim_key', description='SHA-256 claim key cited by this row', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.claim_key', 'key': {'kinds': ['claim', 'srcrecord', 'xobject', 'xplan'], 'role': 'content_key', 'unlinked': 'other_producer'}}})
    origin_uri: _kn_builtins.str = _kn_pydantic.Field(alias='origin_uri', description='Redacted origin URI with no userinfo', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.origin_uri'}})
    fetched_at: _KnInstant = _kn_pydantic.Field(alias='fetched_at', description='UTC instant the cited record was fetched', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.fetched_at'}})
    licence: _kn_builtins.str = _kn_pydantic.Field(alias='licence', description='Licence token of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.licence'}})
    record_version: _kn_builtins.str = _kn_pydantic.Field(alias='record_version', description='Record version of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.conflicts.record_version'}})

class FieldOwners(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    counterpart_id: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_id', description='Counterpart instance id', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_owners.counterpart_id', 'key': {'role': 'logical_id'}}})
    resource: _kn_builtins.str = _kn_pydantic.Field(alias='resource', description='Counterpart resource name', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_owners.resource', 'key': {'role': 'native_id'}}})
    class_id: _kn_builtins.str = _kn_pydantic.Field(alias='class_id', description='Interchange class id of the field', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_owners.class_id', 'key': {'role': 'logical_id'}}})
    field_id: _kn_builtins.str = _kn_pydantic.Field(alias='field_id', description='Interchange field ID', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_owners.field_id', 'key': {'role': 'logical_id'}}})
    owner: _kn_typing.Literal['kn', 'counterpart'] = _kn_pydantic.Field(alias='owner', description='Field owner', json_schema_extra={'x-kn': {'enum': ['kn', 'counterpart'], 'fieldId': 'interchange.field_owners.owner'}})
    rights: _kn_typing.Literal['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'] = _kn_pydantic.Field(alias='rights', description='Rights profile of the field', json_schema_extra={'x-kn': {'enum': ['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'], 'fieldId': 'interchange.field_owners.rights'}})

class FieldSync(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    binding_id: _kn_builtins.str = _kn_pydantic.Field(alias='binding_id', description='Binding that holds this field', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.binding_id', 'foreignKey': {'fields': ['binding_id'], 'table': 'bindings', 'targetFields': ['binding_id']}, 'key': {'kinds': ['xbinding'], 'role': 'content_key'}}})
    field_id: _kn_builtins.str = _kn_pydantic.Field(alias='field_id', description='Interchange field ID', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.field_id', 'key': {'role': 'logical_id'}}})
    owner: _kn_typing.Literal['kn', 'counterpart'] = _kn_pydantic.Field(alias='owner', description='Field owner copied from ownership', json_schema_extra={'x-kn': {'enum': ['kn', 'counterpart'], 'fieldId': 'interchange.field_sync.owner'}})
    sync_state: _kn_typing.Literal['in_sync', 'kn_changed', 'counterpart_changed', 'both_changed'] = _kn_pydantic.Field(alias='sync_state', description='Stored sync state', json_schema_extra={'x-kn': {'enum': ['in_sync', 'kn_changed', 'counterpart_changed', 'both_changed'], 'fieldId': 'interchange.field_sync.sync_state'}})
    base_version: _kn_builtins.str = _kn_pydantic.Field(alias='base_version', description='base version', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.base_version'}})
    base_hash: _kn_builtins.str = _kn_pydantic.Field(alias='base_hash', description='SHA-256 of the base value', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.base_hash', 'key': {'role': 'version_digest'}}})
    base_value: _kn_builtins.str = _kn_pydantic.Field(alias='base_value', description='Canonical JSON base value', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.base_value', 'nestedKeys': [{'path': '', 'role': 'opaque_id'}]}})
    kn_version: _kn_builtins.str = _kn_pydantic.Field(alias='kn_version', description='KN version', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.kn_version'}})
    kn_hash: _kn_builtins.str = _kn_pydantic.Field(alias='kn_hash', description='SHA-256 of the KN value', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.kn_hash', 'key': {'role': 'version_digest'}}})
    kn_value: _kn_builtins.str = _kn_pydantic.Field(alias='kn_value', description='Canonical JSON KN value', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.kn_value', 'nestedKeys': [{'path': '', 'role': 'opaque_id'}]}})
    counterpart_version: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_version', description='counterpart version', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.counterpart_version'}})
    counterpart_hash: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_hash', description='SHA-256 of the counterpart value', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.counterpart_hash', 'key': {'role': 'version_digest'}}})
    counterpart_value: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_value', description='Canonical JSON counterpart value', json_schema_extra={'x-kn': {'fieldId': 'interchange.field_sync.counterpart_value', 'nestedKeys': [{'path': '', 'role': 'opaque_id'}]}})

class PlanOperations(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    idempotency_key: _kn_builtins.str = _kn_pydantic.Field(alias='idempotency_key', description='Resumable operation key', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.idempotency_key', 'key': {'kinds': ['xoperation'], 'role': 'operation_key'}}})
    plan_id: _kn_builtins.str = _kn_pydantic.Field(alias='plan_id', description='Plan that contains this action', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.plan_id', 'foreignKey': {'fields': ['plan_id'], 'table': 'plans', 'targetFields': ['plan_id']}, 'key': {'kinds': ['xplan'], 'role': 'operation_key'}}})
    binding_id: _kn_builtins.str = _kn_pydantic.Field(alias='binding_id', description='Binding this action addresses', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.binding_id', 'foreignKey': {'fields': ['binding_id'], 'table': 'bindings', 'targetFields': ['binding_id']}, 'key': {'kinds': ['xbinding'], 'role': 'content_key'}}})
    field_id: _kn_builtins.str = _kn_pydantic.Field(alias='field_id', description='Interchange field ID', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.field_id', 'key': {'role': 'logical_id'}}})
    action: _kn_typing.Literal['create', 'update'] = _kn_pydantic.Field(alias='action', description='Create or update. Deletion is absent.', json_schema_extra={'x-kn': {'enum': ['create', 'update'], 'fieldId': 'interchange.plan_operations.action'}})
    sequence: _kn_typing.Annotated[_kn_builtins.int, _kn_pydantic.Field(ge=-9223372036854775808, le=9223372036854775807)] = _kn_pydantic.Field(alias='sequence', description='Dependency order within the plan', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.sequence'}})
    owner: _kn_typing.Literal['kn', 'counterpart'] = _kn_pydantic.Field(alias='owner', description='Field owner', json_schema_extra={'x-kn': {'enum': ['kn', 'counterpart'], 'fieldId': 'interchange.plan_operations.owner'}})
    rights: _kn_typing.Literal['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'] = _kn_pydantic.Field(alias='rights', description='Rights profile of the action', json_schema_extra={'x-kn': {'enum': ['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'], 'fieldId': 'interchange.plan_operations.rights'}})
    before_version: _kn_builtins.str = _kn_pydantic.Field(alias='before_version', description='Version before the action', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.before_version'}})
    before_hash: _kn_builtins.str = _kn_pydantic.Field(alias='before_hash', description='Hash before the action', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.before_hash', 'key': {'role': 'version_digest'}}})
    after_version: _kn_builtins.str = _kn_pydantic.Field(alias='after_version', description='Version the action proposes', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.after_version'}})
    after_hash: _kn_builtins.str = _kn_pydantic.Field(alias='after_hash', description='Hash the action proposes', json_schema_extra={'x-kn': {'fieldId': 'interchange.plan_operations.after_hash', 'key': {'role': 'version_digest'}}})

class Plans(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    plan_id: _kn_builtins.str = _kn_pydantic.Field(alias='plan_id', description='Deterministic plan id', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.plan_id', 'key': {'kinds': ['xplan'], 'role': 'operation_key'}}})
    idempotency_key: _kn_builtins.str = _kn_pydantic.Field(alias='idempotency_key', description='Resumable plan key', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.idempotency_key', 'key': {'kinds': ['xplan'], 'role': 'operation_key'}}})
    counterpart_id: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_id', description='Counterpart instance id', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.counterpart_id', 'key': {'role': 'logical_id'}}})
    plan_version: _kn_builtins.str = _kn_pydantic.Field(alias='plan_version', description='Plan version', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.plan_version'}})
    status: _kn_typing.Literal['drafted', 'approved', 'applied', 'refused', 'superseded'] = _kn_pydantic.Field(alias='status', description='Plan status', json_schema_extra={'x-kn': {'enum': ['drafted', 'approved', 'applied', 'refused', 'superseded'], 'fieldId': 'interchange.plans.status'}})
    created_at: _KnInstant = _kn_pydantic.Field(alias='created_at', description='UTC instant the plan was recorded', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.created_at'}})
    contract_version: _kn_builtins.str = _kn_pydantic.Field(alias='contract_version', description='Interchange contract version', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.contract_version'}})
    contract_digest: _kn_builtins.str = _kn_pydantic.Field(alias='contract_digest', description='Interchange contract digest', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.contract_digest', 'key': {'role': 'integrity_digest'}}})
    rights: _kn_typing.Literal['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'] = _kn_pydantic.Field(alias='rights', description='Rights profile of the plan', json_schema_extra={'x-kn': {'enum': ['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'], 'fieldId': 'interchange.plans.rights'}})
    claim_key: _kn_builtins.str = _kn_pydantic.Field(alias='claim_key', description='SHA-256 claim key cited by this row', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.claim_key', 'key': {'kinds': ['claim', 'srcrecord', 'xobject', 'xplan'], 'role': 'content_key', 'unlinked': 'other_producer'}}})
    origin_uri: _kn_builtins.str = _kn_pydantic.Field(alias='origin_uri', description='Redacted origin URI with no userinfo', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.origin_uri'}})
    fetched_at: _KnInstant = _kn_pydantic.Field(alias='fetched_at', description='UTC instant the cited record was fetched', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.fetched_at'}})
    licence: _kn_builtins.str = _kn_pydantic.Field(alias='licence', description='Licence token of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.licence'}})
    record_version: _kn_builtins.str = _kn_pydantic.Field(alias='record_version', description='Record version of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.plans.record_version'}})

class Receipts(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    receipt_id: _kn_builtins.str = _kn_pydantic.Field(alias='receipt_id', description='Deterministic receipt id', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.receipt_id', 'key': {'kinds': ['xreceipt'], 'role': 'content_key'}}})
    idempotency_key: _kn_builtins.str = _kn_pydantic.Field(alias='idempotency_key', description='Operation key this receipt closes', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.idempotency_key', 'foreignKey': {'fields': ['idempotency_key'], 'table': 'plan_operations', 'targetFields': ['idempotency_key']}, 'key': {'kinds': ['xoperation'], 'role': 'operation_key'}}})
    plan_id: _kn_builtins.str = _kn_pydantic.Field(alias='plan_id', description='Plan the operation belongs to', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.plan_id', 'foreignKey': {'fields': ['plan_id'], 'table': 'plans', 'targetFields': ['plan_id']}, 'key': {'kinds': ['xplan'], 'role': 'operation_key'}}})
    approval_id: _kn_builtins.str = _kn_pydantic.Field(alias='approval_id', description='Approval that authorized the plan', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.approval_id', 'foreignKey': {'fields': ['approval_id'], 'table': 'approvals', 'targetFields': ['approval_id']}, 'key': {'kinds': ['xapproval'], 'role': 'content_key'}}})
    binding_id: _kn_builtins.str = _kn_pydantic.Field(alias='binding_id', description='Binding the receipt addresses', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.binding_id', 'foreignKey': {'fields': ['binding_id'], 'table': 'bindings', 'targetFields': ['binding_id']}, 'key': {'kinds': ['xbinding'], 'role': 'content_key'}}})
    conflict_id: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='conflict_id', description='Conflict cited by a conflict outcome', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.conflict_id', 'foreignKey': {'fields': ['conflict_id'], 'table': 'conflicts', 'targetFields': ['conflict_id']}, 'key': {'kinds': ['xconflict'], 'role': 'content_key'}}})
    kn_id: _kn_builtins.str = _kn_pydantic.Field(alias='kn_id', description='Subject KN ID at receipt time; empty for a parameter template', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.kn_id', 'key': {'role': 'opaque_id', 'unlinked': 'other_contract'}}})
    counterpart_id: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_id', description='Counterpart instance id', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.counterpart_id', 'key': {'role': 'logical_id'}}})
    resource: _kn_builtins.str = _kn_pydantic.Field(alias='resource', description='Counterpart resource name', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.resource', 'key': {'role': 'native_id'}}})
    class_id: _kn_builtins.str = _kn_pydantic.Field(alias='class_id', description='Interchange class id of the bound KN object', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.class_id', 'key': {'role': 'logical_id'}}})
    counterpart_key: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_key', description='Counterpart object key', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.counterpart_key', 'key': {'role': 'native_id'}}})
    field_id: _kn_builtins.str = _kn_pydantic.Field(alias='field_id', description='Interchange field ID', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.field_id', 'key': {'role': 'logical_id'}}})
    owner: _kn_typing.Literal['kn', 'counterpart'] = _kn_pydantic.Field(alias='owner', description='Field owner', json_schema_extra={'x-kn': {'enum': ['kn', 'counterpart'], 'fieldId': 'interchange.receipts.owner'}})
    action: _kn_typing.Literal['create', 'update'] = _kn_pydantic.Field(alias='action', description='Planned action', json_schema_extra={'x-kn': {'enum': ['create', 'update'], 'fieldId': 'interchange.receipts.action'}})
    outcome: _kn_typing.Literal['read_back_equal', 'read_back_differs', 'echo', 'conflict', 'skipped'] = _kn_pydantic.Field(alias='outcome', description='Receipt outcome', json_schema_extra={'x-kn': {'enum': ['read_back_equal', 'read_back_differs', 'echo', 'conflict', 'skipped'], 'fieldId': 'interchange.receipts.outcome'}})
    sync_state: _kn_typing.Literal['in_sync', 'kn_changed', 'counterpart_changed', 'both_changed'] = _kn_pydantic.Field(alias='sync_state', description='Sync state copied onto the receipt', json_schema_extra={'x-kn': {'enum': ['in_sync', 'kn_changed', 'counterpart_changed', 'both_changed'], 'fieldId': 'interchange.receipts.sync_state'}})
    binding_version: _kn_builtins.str = _kn_pydantic.Field(alias='binding_version', description='Binding generation at receipt time', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.binding_version'}})
    base_version: _kn_builtins.str = _kn_pydantic.Field(alias='base_version', description='base version', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.base_version'}})
    base_hash: _kn_builtins.str = _kn_pydantic.Field(alias='base_hash', description='SHA-256 of the base value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.base_hash', 'key': {'role': 'version_digest'}}})
    base_value: _kn_builtins.str = _kn_pydantic.Field(alias='base_value', description='Canonical JSON base value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.base_value', 'nestedKeys': [{'path': '', 'role': 'opaque_id'}]}})
    kn_version: _kn_builtins.str = _kn_pydantic.Field(alias='kn_version', description='KN version', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.kn_version'}})
    kn_hash: _kn_builtins.str = _kn_pydantic.Field(alias='kn_hash', description='SHA-256 of the KN value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.kn_hash', 'key': {'role': 'version_digest'}}})
    kn_value: _kn_builtins.str = _kn_pydantic.Field(alias='kn_value', description='Canonical JSON KN value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.kn_value', 'nestedKeys': [{'path': '', 'role': 'opaque_id'}]}})
    counterpart_version: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_version', description='counterpart version', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.counterpart_version'}})
    counterpart_hash: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_hash', description='SHA-256 of the counterpart value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.counterpart_hash', 'key': {'role': 'version_digest'}}})
    counterpart_value: _kn_builtins.str = _kn_pydantic.Field(alias='counterpart_value', description='Canonical JSON counterpart value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.counterpart_value', 'nestedKeys': [{'path': '', 'role': 'opaque_id'}]}})
    written_version: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='written_version', description='written version', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.written_version'}})
    written_hash: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='written_hash', description='SHA-256 of the written value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.written_hash', 'key': {'role': 'version_digest'}}})
    written_value: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='written_value', description='Canonical JSON written value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.written_value', 'nestedKeys': [{'path': '', 'role': 'opaque_id'}]}})
    read_back_version: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='read_back_version', description='read-back version', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.read_back_version'}})
    read_back_hash: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='read_back_hash', description='SHA-256 of the read-back value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.read_back_hash', 'key': {'role': 'version_digest'}}})
    read_back_value: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='read_back_value', description='Canonical JSON read-back value', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.read_back_value', 'nestedKeys': [{'path': '', 'role': 'opaque_id'}]}})
    recorded_at: _KnInstant = _kn_pydantic.Field(alias='recorded_at', description='UTC instant the receipt was recorded', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.recorded_at'}})
    rights: _kn_typing.Literal['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'] = _kn_pydantic.Field(alias='rights', description='Rights profile of the receipt', json_schema_extra={'x-kn': {'enum': ['forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'], 'fieldId': 'interchange.receipts.rights'}})
    contract_version: _kn_builtins.str = _kn_pydantic.Field(alias='contract_version', description='Interchange contract version', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.contract_version'}})
    contract_digest: _kn_builtins.str = _kn_pydantic.Field(alias='contract_digest', description='Interchange contract digest', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.contract_digest', 'key': {'role': 'integrity_digest'}}})
    claim_key: _kn_builtins.str = _kn_pydantic.Field(alias='claim_key', description='SHA-256 claim key cited by this row', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.claim_key', 'key': {'kinds': ['claim', 'srcrecord', 'xobject', 'xplan'], 'role': 'content_key', 'unlinked': 'other_producer'}}})
    origin_uri: _kn_builtins.str = _kn_pydantic.Field(alias='origin_uri', description='Redacted origin URI with no userinfo', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.origin_uri'}})
    fetched_at: _KnInstant = _kn_pydantic.Field(alias='fetched_at', description='UTC instant the cited record was fetched', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.fetched_at'}})
    licence: _kn_builtins.str = _kn_pydantic.Field(alias='licence', description='Licence token of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.licence'}})
    record_version: _kn_builtins.str = _kn_pydantic.Field(alias='record_version', description='Record version of the cited record', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.record_version'}})
    verification_ref: _kn_builtins.str | None = _kn_pydantic.Field(default=None, alias='verification_ref', description='Digest of a referenced review', json_schema_extra={'x-kn': {'fieldId': 'interchange.receipts.verification_ref', 'key': {'role': 'event_identity', 'unlinked': 'other_contract'}}})
    verification_purpose: _kn_typing.Literal['factual', 'publication', 'terminology', 'integrity', 'workflow'] | None = _kn_pydantic.Field(default=None, alias='verification_purpose', description='Purpose of the referenced review', json_schema_extra={'x-kn': {'enum': ['factual', 'publication', 'terminology', 'integrity', 'workflow'], 'fieldId': 'interchange.receipts.verification_purpose'}})
    verification_attribution: _kn_typing.Literal['local', 'external'] | None = _kn_pydantic.Field(default=None, alias='verification_attribution', description='Whether the reference is local or external', json_schema_extra={'x-kn': {'enum': ['local', 'external'], 'fieldId': 'interchange.receipts.verification_attribution'}})
    loss_kind: _kn_typing.Literal['rights_excluded', 'unrepresentable', 'verification_unsupported'] | None = _kn_pydantic.Field(default=None, alias='loss_kind', description='Loss kind when the field could not be carried', json_schema_extra={'x-kn': {'enum': ['rights_excluded', 'unrepresentable', 'verification_unsupported'], 'fieldId': 'interchange.receipts.loss_kind'}})

    @_kn_pydantic.model_validator(mode='after')
    def _kn_presence(self) -> 'Receipts':
        for _kn_exact, _kn_names in ((False, ('written_version', 'written_hash', 'written_value')), (False, ('read_back_version', 'read_back_hash', 'read_back_value')), (False, ('verification_ref', 'verification_purpose', 'verification_attribution'))):
            _kn_count = sum(getattr(self, _kn_n) is not None for _kn_n in _kn_names)
            if _kn_count not in ((1,) if _kn_exact else (0, len(_kn_names))):
                raise ValueError('presence rule violated: ' + ', '.join(_kn_names))
        return self
