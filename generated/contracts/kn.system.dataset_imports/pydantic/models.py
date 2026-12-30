"""Generated from the contract. Regenerate instead of editing."""
import builtins as _kn_builtins
import datetime as _kn_datetime
import decimal as _kn_decimal
import re as _kn_re
import typing as _kn_typing

import pydantic as _kn_pydantic


class DatasetFiles(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    source_id: _kn_builtins.str = _kn_pydantic.Field(alias='source_id', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_files.source_id', 'key': {'role': 'logical_id'}}})
    import_id: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^[0-9a-f]{64}$')] = _kn_pydantic.Field(alias='import_id', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_files.import_id', 'foreignKey': {'fields': ['source_id', 'import_id'], 'table': 'dataset_imports', 'targetFields': ['source_id', 'import_id']}, 'key': {'role': 'integrity_digest'}}})
    path: _kn_builtins.str = _kn_pydantic.Field(alias='path', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_files.path', 'key': {'role': 'native_id'}}})
    sha256: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^[0-9a-f]{64}$')] = _kn_pydantic.Field(alias='sha256', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_files.sha256', 'key': {'role': 'integrity_digest'}}})
    size_bytes: _kn_typing.Annotated[_kn_builtins.int, _kn_pydantic.Field(ge=-9223372036854775808, le=9223372036854775807)] = _kn_pydantic.Field(alias='size_bytes', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_files.size_bytes'}})

class DatasetImports(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    source_id: _kn_builtins.str = _kn_pydantic.Field(alias='source_id', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_imports.source_id', 'key': {'role': 'logical_id'}}})
    import_id: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^[0-9a-f]{64}$')] = _kn_pydantic.Field(alias='import_id', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_imports.import_id', 'key': {'role': 'integrity_digest'}}})
    contract_id: _kn_builtins.str = _kn_pydantic.Field(alias='contract_id', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_imports.contract_id', 'key': {'role': 'logical_id'}}})
    contract_version: _kn_builtins.str = _kn_pydantic.Field(alias='contract_version', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_imports.contract_version'}})
    contract_digest: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^[0-9a-f]{64}$')] = _kn_pydantic.Field(alias='contract_digest', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_imports.contract_digest', 'key': {'role': 'integrity_digest'}}})
    adapter_version: _kn_builtins.str = _kn_pydantic.Field(alias='adapter_version', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_imports.adapter_version'}})
    archive_record_id: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')] = _kn_pydantic.Field(alias='archive_record_id', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_imports.archive_record_id', 'key': {'role': 'archive_identity', 'unlinked': 'raw_archive'}}})

class DatasetRows(_kn_pydantic.BaseModel):
    model_config = _kn_pydantic.ConfigDict(extra='forbid', strict=True)
    source_id: _kn_builtins.str = _kn_pydantic.Field(alias='source_id', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_rows.source_id', 'key': {'role': 'logical_id'}}})
    import_id: _kn_typing.Annotated[_kn_builtins.str, _kn_pydantic.StringConstraints(strict=True, pattern='^[0-9a-f]{64}$')] = _kn_pydantic.Field(alias='import_id', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_rows.import_id', 'foreignKey': {'fields': ['source_id', 'import_id'], 'table': 'dataset_imports', 'targetFields': ['source_id', 'import_id']}, 'key': {'role': 'integrity_digest'}}})
    table_name: _kn_builtins.str = _kn_pydantic.Field(alias='table_name', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_rows.table_name', 'key': {'role': 'native_id'}}})
    row_number: _kn_typing.Annotated[_kn_builtins.int, _kn_pydantic.Field(ge=-9223372036854775808, le=9223372036854775807)] = _kn_pydantic.Field(alias='row_number', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_rows.row_number'}})
    cells_json: _kn_builtins.str = _kn_pydantic.Field(alias='cells_json', description='', json_schema_extra={'x-kn': {'fieldId': 'system.dataset_rows.cells_json', 'nestedKeys': []}})
