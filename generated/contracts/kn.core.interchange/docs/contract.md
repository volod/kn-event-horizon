# kn.core.interchange

Version: 1.0.0

Digest: `307190148ffa27251d69b0e214dce00e0991e9c4cedc75eeffd29d1234997596`

Storage schema: `interchange`

## approvals

Approval or rejection of one plan, with the approver and provenance.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| approval_id | interchange.approvals.approval_id | string | True | True | Deterministic approval id |
| plan_id | interchange.approvals.plan_id | string | True | False | Plan this decision covers |
| decision | interchange.approvals.decision | string | True | False | Approval decision |
| approver | interchange.approvals.approver | string | True | False | Synthetic approver id |
| approved_at | interchange.approvals.approved_at | timestamp | True | False | UTC instant of the decision |
| purpose | interchange.approvals.purpose | string | True | False | Review purpose |
| target_digest | interchange.approvals.target_digest | string | True | False | Digest of the exact plan content |
| rights | interchange.approvals.rights | string | True | False | Rights profile of the decision |
| claim_key | interchange.approvals.claim_key | string | True | False | Key of the claim or record that this row cites |
| origin_uri | interchange.approvals.origin_uri | string | True | False | Redacted origin URI with no userinfo |
| fetched_at | interchange.approvals.fetched_at | timestamp | True | False | UTC instant the cited record was fetched |
| licence | interchange.approvals.licence | string | True | False | Licence token of the cited record |
| record_version | interchange.approvals.record_version | string | True | False | Version of the cited record, or the digest of its capture |

## bindings

Counterpart bindings. An active binding leaves ended_at null.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| binding_id | interchange.bindings.binding_id | string | True | True | Deterministic binding id |
| counterpart_id | interchange.bindings.counterpart_id | string | True | False | Synthetic counterpart instance id |
| resource | interchange.bindings.resource | string | True | False | Counterpart resource name |
| class_id | interchange.bindings.class_id | string | True | False | Interchange class id of the bound KN object |
| counterpart_key | interchange.bindings.counterpart_key | string | True | False | Counterpart object key |
| kn_id | interchange.bindings.kn_id | string | False | False | Subject KN ID; null when the binding is a parameter template |
| series | interchange.bindings.series | string | True | False | Digest of the conditions or template field; empty for an object |
| template_key | interchange.bindings.template_key | string | False | False | Counterpart key of the template that KN gave to an observation; null without one |
| binding_version | interchange.bindings.binding_version | string | True | False | Binding generation |
| bound_at | interchange.bindings.bound_at | timestamp | True | False | UTC instant the binding was recorded |
| status | interchange.bindings.status | string | True | False | Binding status |
| redirect_state | interchange.bindings.redirect_state | string | True | False | Redirect state |
| redirect_kn_id | interchange.bindings.redirect_kn_id | string | False | False | KN ID the binding redirects to |
| ended_at | interchange.bindings.ended_at | timestamp | False | False | UTC instant the binding closed |
| rights | interchange.bindings.rights | string | True | False | Rights profile of the binding |
| claim_key | interchange.bindings.claim_key | string | True | False | Key of the claim or record that this row cites |
| origin_uri | interchange.bindings.origin_uri | string | True | False | Redacted origin URI with no userinfo |
| fetched_at | interchange.bindings.fetched_at | timestamp | True | False | UTC instant the cited record was fetched |
| licence | interchange.bindings.licence | string | True | False | Licence token of the cited record |
| record_version | interchange.bindings.record_version | string | True | False | Version of the cited record, or the digest of its capture |

## conflicts

Recorded conflicts. field_id is binding when the conflict names the whole binding.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| conflict_id | interchange.conflicts.conflict_id | string | True | True | Deterministic conflict id |
| kind | interchange.conflicts.kind | string | True | False | Conflict kind |
| binding_id | interchange.conflicts.binding_id | string | True | False | Binding this conflict cites |
| other_binding_id | interchange.conflicts.other_binding_id | string | False | False | Second binding of a duplicate-binding conflict |
| field_id | interchange.conflicts.field_id | string | True | False | Interchange field ID, or binding |
| kn_id | interchange.conflicts.kn_id | string | False | False | KN ID named by the conflict; null for a parameter template |
| counterpart_id | interchange.conflicts.counterpart_id | string | True | False | Counterpart instance id |
| resource | interchange.conflicts.resource | string | True | False | Counterpart resource name |
| class_id | interchange.conflicts.class_id | string | True | False | Interchange class id of the bound KN object |
| counterpart_key | interchange.conflicts.counterpart_key | string | True | False | Counterpart object key |
| opened_at | interchange.conflicts.opened_at | timestamp | True | False | UTC instant the conflict was recorded |
| resolved_at | interchange.conflicts.resolved_at | timestamp | False | False | UTC instant the conflict closed |
| plan_id | interchange.conflicts.plan_id | string | False | False | Plan that recorded the conflict |
| detail_json | interchange.conflicts.detail_json | string | True | False | Canonical JSON object with no credentials |
| rights | interchange.conflicts.rights | string | True | False | Rights profile of the conflict |
| claim_key | interchange.conflicts.claim_key | string | True | False | Key of the claim or record that this row cites |
| origin_uri | interchange.conflicts.origin_uri | string | True | False | Redacted origin URI with no userinfo |
| fetched_at | interchange.conflicts.fetched_at | timestamp | True | False | UTC instant the cited record was fetched |
| licence | interchange.conflicts.licence | string | True | False | Licence token of the cited record |
| record_version | interchange.conflicts.record_version | string | True | False | Version of the cited record, or the digest of its capture |

## field_owners

One owner for each mapped interchange field of a counterpart resource.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| counterpart_id | interchange.field_owners.counterpart_id | string | True | True | Counterpart instance id |
| resource | interchange.field_owners.resource | string | True | True | Counterpart resource name |
| class_id | interchange.field_owners.class_id | string | True | False | Interchange class id of the field |
| field_id | interchange.field_owners.field_id | string | True | True | Interchange field ID |
| owner | interchange.field_owners.owner | string | True | False | Field owner |
| rights | interchange.field_owners.rights | string | True | False | Rights profile of the field |

## field_sync

Base, KN and counterpart versions and hashes for one bound field.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| binding_id | interchange.field_sync.binding_id | string | True | True | Binding that holds this field |
| field_id | interchange.field_sync.field_id | string | True | True | Interchange field ID |
| owner | interchange.field_sync.owner | string | True | False | Field owner copied from ownership |
| sync_state | interchange.field_sync.sync_state | string | True | False | Stored sync state |
| base_version | interchange.field_sync.base_version | string | True | False | base version |
| base_hash | interchange.field_sync.base_hash | string | True | False | SHA-256 of the base value |
| base_value | interchange.field_sync.base_value | string | True | False | Canonical JSON base value |
| kn_version | interchange.field_sync.kn_version | string | True | False | KN version |
| kn_hash | interchange.field_sync.kn_hash | string | True | False | SHA-256 of the KN value |
| kn_value | interchange.field_sync.kn_value | string | True | False | Canonical JSON KN value |
| counterpart_version | interchange.field_sync.counterpart_version | string | True | False | counterpart version |
| counterpart_hash | interchange.field_sync.counterpart_hash | string | True | False | SHA-256 of the counterpart value |
| counterpart_value | interchange.field_sync.counterpart_value | string | True | False | Canonical JSON counterpart value |

## plan_operations

One field action. The primary key is the resumable operation key.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| idempotency_key | interchange.plan_operations.idempotency_key | string | True | True | Resumable operation key |
| plan_id | interchange.plan_operations.plan_id | string | True | False | Plan that contains this action |
| binding_id | interchange.plan_operations.binding_id | string | True | False | Binding this action addresses |
| field_id | interchange.plan_operations.field_id | string | True | False | Interchange field ID |
| action | interchange.plan_operations.action | string | True | False | Create or update. Deletion is absent. |
| sequence | interchange.plan_operations.sequence | integer | True | False | Dependency order within the plan |
| owner | interchange.plan_operations.owner | string | True | False | Field owner |
| rights | interchange.plan_operations.rights | string | True | False | Rights profile of the action |
| before_version | interchange.plan_operations.before_version | string | True | False | Version before the action |
| before_hash | interchange.plan_operations.before_hash | string | True | False | Hash before the action |
| after_version | interchange.plan_operations.after_version | string | True | False | Version the action proposes |
| after_hash | interchange.plan_operations.after_hash | string | True | False | Hash the action proposes |

## plans

Exchange plans. idempotency_key resumes the same plan version.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| plan_id | interchange.plans.plan_id | string | True | True | Deterministic plan id |
| idempotency_key | interchange.plans.idempotency_key | string | True | False | Resumable plan key |
| counterpart_id | interchange.plans.counterpart_id | string | True | False | Counterpart instance id |
| plan_version | interchange.plans.plan_version | string | True | False | Plan version |
| status | interchange.plans.status | string | True | False | Plan status |
| created_at | interchange.plans.created_at | timestamp | True | False | UTC instant the plan was recorded |
| contract_version | interchange.plans.contract_version | string | True | False | Interchange contract version |
| contract_digest | interchange.plans.contract_digest | string | True | False | Interchange contract digest |
| rights | interchange.plans.rights | string | True | False | Rights profile of the plan |
| claim_key | interchange.plans.claim_key | string | True | False | Key of the claim or record that this row cites |
| origin_uri | interchange.plans.origin_uri | string | True | False | Redacted origin URI with no userinfo |
| fetched_at | interchange.plans.fetched_at | timestamp | True | False | UTC instant the cited record was fetched |
| licence | interchange.plans.licence | string | True | False | Licence token of the cited record |
| record_version | interchange.plans.record_version | string | True | False | Version of the cited record, or the digest of its capture |

## receipts

Read-back receipts. Columns cover later apply, echo, conflict, loss and verification.

| Field | Stable ID | Type | Required | Primary key | Description |
| --- | --- | --- | --- | --- | --- |
| receipt_id | interchange.receipts.receipt_id | string | True | True | Deterministic receipt id |
| idempotency_key | interchange.receipts.idempotency_key | string | True | False | Operation key this receipt closes |
| plan_id | interchange.receipts.plan_id | string | True | False | Plan the operation belongs to |
| approval_id | interchange.receipts.approval_id | string | True | False | Approval that authorized the plan |
| binding_id | interchange.receipts.binding_id | string | True | False | Binding the receipt addresses |
| conflict_id | interchange.receipts.conflict_id | string | False | False | Conflict cited by a conflict outcome |
| kn_id | interchange.receipts.kn_id | string | False | False | Subject KN ID at receipt time; null for a parameter template |
| counterpart_id | interchange.receipts.counterpart_id | string | True | False | Counterpart instance id |
| resource | interchange.receipts.resource | string | True | False | Counterpart resource name |
| class_id | interchange.receipts.class_id | string | True | False | Interchange class id of the bound KN object |
| counterpart_key | interchange.receipts.counterpart_key | string | True | False | Counterpart object key |
| field_id | interchange.receipts.field_id | string | True | False | Interchange field ID |
| owner | interchange.receipts.owner | string | True | False | Field owner |
| action | interchange.receipts.action | string | True | False | Planned action |
| outcome | interchange.receipts.outcome | string | True | False | Receipt outcome |
| sync_state | interchange.receipts.sync_state | string | True | False | Sync state copied onto the receipt |
| binding_version | interchange.receipts.binding_version | string | True | False | Binding generation at receipt time |
| base_version | interchange.receipts.base_version | string | True | False | base version |
| base_hash | interchange.receipts.base_hash | string | True | False | SHA-256 of the base value |
| base_value | interchange.receipts.base_value | string | True | False | Canonical JSON base value |
| kn_version | interchange.receipts.kn_version | string | True | False | KN version |
| kn_hash | interchange.receipts.kn_hash | string | True | False | SHA-256 of the KN value |
| kn_value | interchange.receipts.kn_value | string | True | False | Canonical JSON KN value |
| counterpart_version | interchange.receipts.counterpart_version | string | True | False | counterpart version |
| counterpart_hash | interchange.receipts.counterpart_hash | string | True | False | SHA-256 of the counterpart value |
| counterpart_value | interchange.receipts.counterpart_value | string | True | False | Canonical JSON counterpart value |
| written_version | interchange.receipts.written_version | string | False | False | written version |
| written_hash | interchange.receipts.written_hash | string | False | False | SHA-256 of the written value |
| written_value | interchange.receipts.written_value | string | False | False | Canonical JSON written value |
| read_back_version | interchange.receipts.read_back_version | string | False | False | read-back version |
| read_back_hash | interchange.receipts.read_back_hash | string | False | False | SHA-256 of the read-back value |
| read_back_value | interchange.receipts.read_back_value | string | False | False | Canonical JSON read-back value |
| recorded_at | interchange.receipts.recorded_at | timestamp | True | False | UTC instant the receipt was recorded |
| rights | interchange.receipts.rights | string | True | False | Rights profile of the receipt |
| contract_version | interchange.receipts.contract_version | string | True | False | Interchange contract version |
| contract_digest | interchange.receipts.contract_digest | string | True | False | Interchange contract digest |
| claim_key | interchange.receipts.claim_key | string | True | False | Key of the claim or record that this row cites |
| origin_uri | interchange.receipts.origin_uri | string | True | False | Redacted origin URI with no userinfo |
| fetched_at | interchange.receipts.fetched_at | timestamp | True | False | UTC instant the cited record was fetched |
| licence | interchange.receipts.licence | string | True | False | Licence token of the cited record |
| record_version | interchange.receipts.record_version | string | True | False | Version of the cited record, or the digest of its capture |
| verification_ref | interchange.receipts.verification_ref | string | False | False | Digest of a referenced review |
| verification_purpose | interchange.receipts.verification_purpose | string | False | False | Purpose of the referenced review |
| verification_attribution | interchange.receipts.verification_attribution | string | False | False | Whether the reference is local or external |
| loss_kind | interchange.receipts.loss_kind | string | False | False | Loss kind when the field could not be carried |

## Contract metadata

All ODCS and KN metadata is retained in `contract.json`.
Reference definitions used for compilation are in `references.json`.
