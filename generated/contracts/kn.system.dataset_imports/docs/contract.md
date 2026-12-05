# kn.system.dataset_imports

Version: 1.0.0

Digest: `f44250816c6f42f2bcc1803c1a3b4af31b6293615739b729be51fedfa72e1524`

Storage schema: `system`

## dataset_files



| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| source_id | system.dataset_files.source_id | string | True | True |  |
| import_id | system.dataset_files.import_id | string | True | True |  |
| path | system.dataset_files.path | string | True | True |  |
| sha256 | system.dataset_files.sha256 | string | True | False |  |
| size_bytes | system.dataset_files.size_bytes | integer | True | False |  |

## dataset_imports



| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| source_id | system.dataset_imports.source_id | string | True | True |  |
| import_id | system.dataset_imports.import_id | string | True | True |  |
| contract_id | system.dataset_imports.contract_id | string | True | False |  |
| contract_version | system.dataset_imports.contract_version | string | True | False |  |
| contract_digest | system.dataset_imports.contract_digest | string | True | False |  |
| adapter_version | system.dataset_imports.adapter_version | string | True | False |  |
| archive_record_id | system.dataset_imports.archive_record_id | string | True | False |  |

## dataset_rows



| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| source_id | system.dataset_rows.source_id | string | True | True |  |
| import_id | system.dataset_rows.import_id | string | True | True |  |
| table_name | system.dataset_rows.table_name | string | True | True |  |
| row_number | system.dataset_rows.row_number | integer | True | True |  |
| cells_json | system.dataset_rows.cells_json | string | True | False |  |

## Contract metadata

All ODCS and KN metadata is retained in `contract.json`.
Reference definitions used for compilation are in `references.json`.
