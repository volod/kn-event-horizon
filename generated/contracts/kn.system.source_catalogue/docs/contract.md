# kn.system.source_catalogue

Version: 1.0.0

Digest: `3f95478ced82bbd471a59b7451e1dbaabe21caf9a633809a402b2c84d75997af`

Storage schema: `system`

## source_catalogue

Source discovery and lifecycle catalogue. Catalogue rows confer no execution authority.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| source_id | system.source_catalogue.source_id | string | True | True | The stable domain-qualified catalogue identifier |
| domain | system.source_catalogue.domain | string | True | False | The owning knowledge domain |
| original_id | system.source_catalogue.original_id | string | False | False | Native proposal identifier when the sheet supplies one |
| label | system.source_catalogue.label | string | True | False | Original proposal resource name or reviewed registration label |
| priority | system.source_catalogue.priority | string | True | False | Proposal or registration priority for investigation |
| cadence | system.source_catalogue.cadence | string | True | False | Cadence stated in the proposal or reviewed registration |
| access_notes_json | system.source_catalogue.access_notes_json | string | True | False | Canonical JSON of provisional access notes |
| access_verification | system.source_catalogue.access_verification | string | True | False | Verification status of the provisional access notes |
| lifecycle_state | system.source_catalogue.lifecycle_state | string | True | False | Current reviewed lifecycle state, independent of crawler execution approval |
| proposal_workbook | system.source_catalogue.proposal_workbook | string | False | False | Original workbook file name |
| proposal_sheet | system.source_catalogue.proposal_sheet | string | False | False | Original workbook sheet name |
| proposal_sha256 | system.source_catalogue.proposal_sha256 | string | False | False | SHA-256 of the original proposal workbook |
| proposal_row | system.source_catalogue.proposal_row | integer | False | False | One-based row number in the original workbook |
| proposal_values_json | system.source_catalogue.proposal_values_json | string | False | False | All proposal cells as canonical JSON including source text and nulls |
| registration_json | system.source_catalogue.registration_json | string | False | False | Canonical JSON with the approver, reference and date for non-proposal sources |
| lifecycle_decisions_json | system.source_catalogue.lifecycle_decisions_json | string | True | False | Canonical JSON array of reviewed lifecycle decisions in order, empty for an undecided candidate |

## Contract metadata

All ODCS and KN metadata is retained in `contract.json`.
Reference definitions used for compilation are in `references.json`.
