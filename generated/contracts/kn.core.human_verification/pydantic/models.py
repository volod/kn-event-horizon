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


class HumanVerificationDecisions(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    decision_id: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^[0-9a-f]{64}$')] = _kn_pydantic.Field(alias='decision_id', description='Deterministic SHA-256 of the canonical typed event', json_schema_extra={'x-kn': {'fieldId': 'evidence.human_verification_decisions.decision_id', 'key': {'role': 'event_identity'}}})
    target_id: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^[0-9a-f]{64}$')] = _kn_pydantic.Field(alias='target_id', description='SHA-256 of the exact typed target including scope, version and purpose', json_schema_extra={'x-kn': {'fieldId': 'evidence.human_verification_decisions.target_id', 'key': {'role': 'identity_digest'}}})
    request_key: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^(?:hvrequest-207[0-9a-f]{9}8[0-9a-f]{3}[89ab][0-9a-f]{15})$')] = _kn_pydantic.Field(alias='request_key', description='Key derived from authenticated reviewer and client request ID', json_schema_extra={'x-kn': {'fieldId': 'evidence.human_verification_decisions.request_key', 'key': {'kinds': ['hvrequest'], 'role': 'operation_key'}}})
    reviewer: _kn_builtins.str = _kn_pydantic.Field(alias='reviewer', description='Authenticated authorized human principal reference', json_schema_extra={'x-kn': {'fieldId': 'evidence.human_verification_decisions.reviewer', 'key': {'role': 'logical_id'}}})
    performed_at: _KnInstant = _kn_pydantic.Field(alias='performed_at', description='Actual UTC instant of the human decision', json_schema_extra={'x-kn': {'fieldId': 'evidence.human_verification_decisions.performed_at'}})
    recorded_at: _KnInstant = _kn_pydantic.Field(alias='recorded_at', description='Separate trusted UTC journal recording time', json_schema_extra={'x-kn': {'fieldId': 'evidence.human_verification_decisions.recorded_at'}})
    outcome: _kn_typing.Literal['accept', 'reject', 'revoke', 'supersede'] = _kn_pydantic.Field(alias='outcome', description='Append-only acceptance, rejection, revocation or supersession', json_schema_extra={'x-kn': {'enum': ['accept', 'reject', 'revoke', 'supersede'], 'fieldId': 'evidence.human_verification_decisions.outcome'}})
    event_json: _kn_builtins.str = _kn_pydantic.Field(alias='event_json', description='Canonical human-verification v1 event; authoritative replay payload', json_schema_extra={'x-kn': {'fieldId': 'evidence.human_verification_decisions.event_json', 'nestedKeys': [{'kinds': ['reviewitem', 'idreview'], 'path': '/queue/item_id', 'role': 'content_key'}, {'kinds': ['claim', 'bookproposal', 'xcandidate'], 'path': '/queue/candidates/*', 'role': 'content_key'}, {'path': '/queue/candidates/*', 'role': 'opaque_id'}, {'path': '/queue/candidates/*', 'role': 'event_identity'}, {'path': '/queue/record/kn_id', 'role': 'opaque_id'}, {'path': '/queue/record/field_id', 'role': 'logical_id'}, {'kinds': ['fact'], 'path': '/queue/record/fact_key', 'role': 'content_key'}, {'path': '/queue/record/opened_by', 'role': 'logical_id'}, {'kinds': ['claim', 'bookproposal', 'xcandidate'], 'path': '/queue/selected', 'role': 'content_key'}, {'path': '/queue/selected', 'role': 'opaque_id'}, {'path': '/queue/selected', 'role': 'event_identity'}, {'path': '/decision_id', 'role': 'event_identity'}, {'path': '/override', 'role': 'hash_link'}, {'path': '/predecessors/*', 'role': 'hash_link'}, {'path': '/target/version', 'role': 'version_digest'}, {'kinds': ['alert', 'alias', 'assertion', 'band', 'category', 'claim', 'compliance', 'confirmation', 'coverage', 'doclink', 'elementset', 'evidence', 'factversion', 'launchperf', 'leadtime', 'lifecycle', 'maturity', 'media', 'metric', 'orgcontrol', 'outcome', 'parameter', 'pathsegment', 'payload', 'price', 'reviewitem', 'shell', 'srcrecord', 'stock', 'substitute', 'tariff', 'trade', 'translation', 'visibility', 'weather', 'xapproval', 'xbinding', 'xconflict', 'xreceipt'], 'path': '/target/key/*/value', 'role': 'content_key'}, {'kinds': ['xoperation', 'xplan'], 'path': '/target/key/*/value', 'role': 'operation_key'}, {'path': '/target/key/*/value', 'role': 'opaque_id'}, {'path': '/target/key/*/value', 'role': 'event_identity'}, {'path': '/target/key/*/value', 'role': 'integrity_digest'}, {'path': '/target/key/*/value', 'role': 'logical_id'}, {'path': '/target/key/*/value', 'role': 'native_id'}, {'path': '/evidence', 'role': 'native_id'}, {'path': '/request_id', 'role': 'native_id'}, {'path': '/reviewer', 'role': 'logical_id'}, {'path': '/target/contract_id', 'role': 'logical_id'}, {'path': '/target/dataset', 'role': 'logical_id'}, {'path': '/target/field_id', 'role': 'logical_id'}, {'path': '/target/key/*/field_id', 'role': 'logical_id'}]}})
