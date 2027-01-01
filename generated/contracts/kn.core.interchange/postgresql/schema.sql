CREATE TABLE interchange.approvals (
	approval_id UUID NOT NULL,
	plan_id UUID NOT NULL,
	decision TEXT NOT NULL,
	approver TEXT NOT NULL,
	approved_at TIMESTAMP WITH TIME ZONE NOT NULL,
	purpose TEXT NOT NULL,
	target_digest BYTEA NOT NULL,
	rights TEXT NOT NULL,
	claim_key UUID NOT NULL,
	origin_uri TEXT NOT NULL,
	fetched_at TIMESTAMP WITH TIME ZONE NOT NULL,
	licence TEXT NOT NULL,
	record_version TEXT NOT NULL,
	CONSTRAINT pk_approvals PRIMARY KEY (approval_id),
	CONSTRAINT ck_approvals_approval_id_key CHECK ((get_byte(uuid_send(approval_id), 8) & 192 = 128 AND get_byte(uuid_send(approval_id), 6) >> 4 = 8 AND (get_byte(uuid_send(approval_id), 0) << 4) | (get_byte(uuid_send(approval_id), 1) >> 4) IN (579)) IS true),
	CONSTRAINT ck_approvals_plan_id_key CHECK ((get_byte(uuid_send(plan_id), 8) & 192 = 128 AND get_byte(uuid_send(plan_id), 6) >> 4 = 8 AND (get_byte(uuid_send(plan_id), 0) << 4) | (get_byte(uuid_send(plan_id), 1) >> 4) IN (577)) IS true),
	CONSTRAINT ck_approvals_decision_enum CHECK (decision IN ('approved', 'rejected')),
	CONSTRAINT ck_approvals_purpose_enum CHECK (purpose IN ('factual', 'publication', 'terminology', 'integrity', 'workflow')),
	CONSTRAINT ck_approvals_target_digest_key CHECK ((octet_length(target_digest) = 32) IS true),
	CONSTRAINT ck_approvals_rights_enum CHECK (rights IN ('forbidden', 'restricted', 'permitted', 'owner_private', 'unknown')),
	CONSTRAINT ck_approvals_claim_key_key CHECK ((get_byte(uuid_send(claim_key), 8) & 192 = 128 AND get_byte(uuid_send(claim_key), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_key), 0) << 4) | (get_byte(uuid_send(claim_key), 1) >> 4) IN (513, 529, 577, 582)) IS true)
);

CREATE TABLE interchange.bindings (
	binding_id UUID NOT NULL,
	counterpart_id TEXT NOT NULL,
	resource TEXT NOT NULL,
	class_id TEXT NOT NULL,
	counterpart_key TEXT NOT NULL,
	kn_id UUID,
	series TEXT NOT NULL,
	template_key TEXT,
	binding_version TEXT NOT NULL,
	bound_at TIMESTAMP WITH TIME ZONE NOT NULL,
	status TEXT NOT NULL,
	redirect_state TEXT NOT NULL,
	redirect_kn_id UUID,
	ended_at TIMESTAMP WITH TIME ZONE,
	rights TEXT NOT NULL,
	claim_key UUID NOT NULL,
	origin_uri TEXT NOT NULL,
	fetched_at TIMESTAMP WITH TIME ZONE NOT NULL,
	licence TEXT NOT NULL,
	record_version TEXT NOT NULL,
	CONSTRAINT pk_bindings PRIMARY KEY (binding_id),
	CONSTRAINT ck_bindings_binding_id_key CHECK ((get_byte(uuid_send(binding_id), 8) & 192 = 128 AND get_byte(uuid_send(binding_id), 6) >> 4 = 8 AND (get_byte(uuid_send(binding_id), 0) << 4) | (get_byte(uuid_send(binding_id), 1) >> 4) IN (576)) IS true),
	CONSTRAINT ck_bindings_kn_id_key CHECK (kn_id IS NULL OR (get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_bindings_status_enum CHECK (status IN ('active', 'redirected', 'counterpart_missing', 'closed')),
	CONSTRAINT ck_bindings_redirect_state_enum CHECK (redirect_state IN ('none', 'redirect')),
	CONSTRAINT ck_bindings_redirect_kn_id_key CHECK (redirect_kn_id IS NULL OR (get_byte(uuid_send(redirect_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(redirect_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_bindings_rights_enum CHECK (rights IN ('forbidden', 'restricted', 'permitted', 'owner_private', 'unknown')),
	CONSTRAINT ck_bindings_claim_key_key CHECK ((get_byte(uuid_send(claim_key), 8) & 192 = 128 AND get_byte(uuid_send(claim_key), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_key), 0) << 4) | (get_byte(uuid_send(claim_key), 1) >> 4) IN (513, 529, 577, 582)) IS true)
);

CREATE TABLE interchange.conflicts (
	conflict_id UUID NOT NULL,
	kind TEXT NOT NULL,
	binding_id UUID NOT NULL,
	other_binding_id UUID,
	field_id TEXT NOT NULL,
	kn_id UUID,
	counterpart_id TEXT NOT NULL,
	resource TEXT NOT NULL,
	class_id TEXT NOT NULL,
	counterpart_key TEXT NOT NULL,
	opened_at TIMESTAMP WITH TIME ZONE NOT NULL,
	resolved_at TIMESTAMP WITH TIME ZONE,
	plan_id UUID,
	detail_json TEXT NOT NULL,
	rights TEXT NOT NULL,
	claim_key UUID NOT NULL,
	origin_uri TEXT NOT NULL,
	fetched_at TIMESTAMP WITH TIME ZONE NOT NULL,
	licence TEXT NOT NULL,
	record_version TEXT NOT NULL,
	CONSTRAINT pk_conflicts PRIMARY KEY (conflict_id),
	CONSTRAINT ck_conflicts_conflict_id_key CHECK ((get_byte(uuid_send(conflict_id), 8) & 192 = 128 AND get_byte(uuid_send(conflict_id), 6) >> 4 = 8 AND (get_byte(uuid_send(conflict_id), 0) << 4) | (get_byte(uuid_send(conflict_id), 1) >> 4) IN (580)) IS true),
	CONSTRAINT ck_conflicts_kind_enum CHECK (kind IN ('duplicate_binding', 'version_mismatch', 'ownership', 'counterpart_missing', 'review')),
	CONSTRAINT ck_conflicts_binding_id_key CHECK ((get_byte(uuid_send(binding_id), 8) & 192 = 128 AND get_byte(uuid_send(binding_id), 6) >> 4 = 8 AND (get_byte(uuid_send(binding_id), 0) << 4) | (get_byte(uuid_send(binding_id), 1) >> 4) IN (576)) IS true),
	CONSTRAINT ck_conflicts_other_binding_id_key CHECK (other_binding_id IS NULL OR (get_byte(uuid_send(other_binding_id), 8) & 192 = 128 AND get_byte(uuid_send(other_binding_id), 6) >> 4 = 8 AND (get_byte(uuid_send(other_binding_id), 0) << 4) | (get_byte(uuid_send(other_binding_id), 1) >> 4) IN (576)) IS true),
	CONSTRAINT ck_conflicts_kn_id_key CHECK (kn_id IS NULL OR (get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_conflicts_plan_id_key CHECK (plan_id IS NULL OR (get_byte(uuid_send(plan_id), 8) & 192 = 128 AND get_byte(uuid_send(plan_id), 6) >> 4 = 8 AND (get_byte(uuid_send(plan_id), 0) << 4) | (get_byte(uuid_send(plan_id), 1) >> 4) IN (577)) IS true),
	CONSTRAINT ck_conflicts_rights_enum CHECK (rights IN ('forbidden', 'restricted', 'permitted', 'owner_private', 'unknown')),
	CONSTRAINT ck_conflicts_claim_key_key CHECK ((get_byte(uuid_send(claim_key), 8) & 192 = 128 AND get_byte(uuid_send(claim_key), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_key), 0) << 4) | (get_byte(uuid_send(claim_key), 1) >> 4) IN (513, 529, 577, 582)) IS true)
);

CREATE TABLE interchange.field_owners (
	counterpart_id TEXT NOT NULL,
	resource TEXT NOT NULL,
	class_id TEXT NOT NULL,
	field_id TEXT NOT NULL,
	owner TEXT NOT NULL,
	rights TEXT NOT NULL,
	CONSTRAINT pk_field_owners PRIMARY KEY (counterpart_id, resource, field_id),
	CONSTRAINT ck_field_owners_owner_enum CHECK (owner IN ('kn', 'counterpart')),
	CONSTRAINT ck_field_owners_rights_enum CHECK (rights IN ('forbidden', 'restricted', 'permitted', 'owner_private', 'unknown'))
);

CREATE TABLE interchange.field_sync (
	binding_id UUID NOT NULL,
	field_id TEXT NOT NULL,
	owner TEXT NOT NULL,
	sync_state TEXT NOT NULL,
	base_version TEXT NOT NULL,
	base_hash BYTEA NOT NULL,
	base_value TEXT NOT NULL,
	kn_version TEXT NOT NULL,
	kn_hash BYTEA NOT NULL,
	kn_value TEXT NOT NULL,
	counterpart_version TEXT NOT NULL,
	counterpart_hash BYTEA NOT NULL,
	counterpart_value TEXT NOT NULL,
	CONSTRAINT pk_field_sync PRIMARY KEY (binding_id, field_id),
	CONSTRAINT ck_field_sync_binding_id_key CHECK ((get_byte(uuid_send(binding_id), 8) & 192 = 128 AND get_byte(uuid_send(binding_id), 6) >> 4 = 8 AND (get_byte(uuid_send(binding_id), 0) << 4) | (get_byte(uuid_send(binding_id), 1) >> 4) IN (576)) IS true),
	CONSTRAINT ck_field_sync_owner_enum CHECK (owner IN ('kn', 'counterpart')),
	CONSTRAINT ck_field_sync_sync_state_enum CHECK (sync_state IN ('in_sync', 'kn_changed', 'counterpart_changed', 'both_changed')),
	CONSTRAINT ck_field_sync_base_hash_key CHECK ((octet_length(base_hash) = 32) IS true),
	CONSTRAINT ck_field_sync_kn_hash_key CHECK ((octet_length(kn_hash) = 32) IS true),
	CONSTRAINT ck_field_sync_counterpart_hash_key CHECK ((octet_length(counterpart_hash) = 32) IS true)
);

CREATE TABLE interchange.plan_operations (
	idempotency_key UUID NOT NULL,
	plan_id UUID NOT NULL,
	binding_id UUID NOT NULL,
	field_id TEXT NOT NULL,
	action TEXT NOT NULL,
	sequence BIGINT NOT NULL,
	owner TEXT NOT NULL,
	rights TEXT NOT NULL,
	before_version TEXT NOT NULL,
	before_hash BYTEA NOT NULL,
	after_version TEXT NOT NULL,
	after_hash BYTEA NOT NULL,
	CONSTRAINT pk_plan_operations PRIMARY KEY (idempotency_key),
	CONSTRAINT ck_plan_operations_idempotency_key_key CHECK ((get_byte(uuid_send(idempotency_key), 8) & 192 = 128 AND get_byte(uuid_send(idempotency_key), 6) >> 4 = 8 AND (get_byte(uuid_send(idempotency_key), 0) << 4) | (get_byte(uuid_send(idempotency_key), 1) >> 4) IN (578)) IS true),
	CONSTRAINT ck_plan_operations_plan_id_key CHECK ((get_byte(uuid_send(plan_id), 8) & 192 = 128 AND get_byte(uuid_send(plan_id), 6) >> 4 = 8 AND (get_byte(uuid_send(plan_id), 0) << 4) | (get_byte(uuid_send(plan_id), 1) >> 4) IN (577)) IS true),
	CONSTRAINT ck_plan_operations_binding_id_key CHECK ((get_byte(uuid_send(binding_id), 8) & 192 = 128 AND get_byte(uuid_send(binding_id), 6) >> 4 = 8 AND (get_byte(uuid_send(binding_id), 0) << 4) | (get_byte(uuid_send(binding_id), 1) >> 4) IN (576)) IS true),
	CONSTRAINT ck_plan_operations_action_enum CHECK (action IN ('create', 'update')),
	CONSTRAINT ck_plan_operations_owner_enum CHECK (owner IN ('kn', 'counterpart')),
	CONSTRAINT ck_plan_operations_rights_enum CHECK (rights IN ('forbidden', 'restricted', 'permitted', 'owner_private', 'unknown')),
	CONSTRAINT ck_plan_operations_before_hash_key CHECK ((octet_length(before_hash) = 32) IS true),
	CONSTRAINT ck_plan_operations_after_hash_key CHECK ((octet_length(after_hash) = 32) IS true)
);

CREATE TABLE interchange.plans (
	plan_id UUID NOT NULL,
	idempotency_key UUID NOT NULL,
	counterpart_id TEXT NOT NULL,
	plan_version TEXT NOT NULL,
	status TEXT NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	contract_version TEXT NOT NULL,
	contract_digest BYTEA NOT NULL,
	rights TEXT NOT NULL,
	claim_key UUID NOT NULL,
	origin_uri TEXT NOT NULL,
	fetched_at TIMESTAMP WITH TIME ZONE NOT NULL,
	licence TEXT NOT NULL,
	record_version TEXT NOT NULL,
	CONSTRAINT pk_plans PRIMARY KEY (plan_id),
	CONSTRAINT ck_plans_plan_id_key CHECK ((get_byte(uuid_send(plan_id), 8) & 192 = 128 AND get_byte(uuid_send(plan_id), 6) >> 4 = 8 AND (get_byte(uuid_send(plan_id), 0) << 4) | (get_byte(uuid_send(plan_id), 1) >> 4) IN (577)) IS true),
	CONSTRAINT ck_plans_idempotency_key_key CHECK ((get_byte(uuid_send(idempotency_key), 8) & 192 = 128 AND get_byte(uuid_send(idempotency_key), 6) >> 4 = 8 AND (get_byte(uuid_send(idempotency_key), 0) << 4) | (get_byte(uuid_send(idempotency_key), 1) >> 4) IN (577)) IS true),
	CONSTRAINT ck_plans_status_enum CHECK (status IN ('drafted', 'approved', 'applied', 'refused', 'superseded')),
	CONSTRAINT ck_plans_contract_digest_key CHECK ((octet_length(contract_digest) = 32) IS true),
	CONSTRAINT ck_plans_rights_enum CHECK (rights IN ('forbidden', 'restricted', 'permitted', 'owner_private', 'unknown')),
	CONSTRAINT ck_plans_claim_key_key CHECK ((get_byte(uuid_send(claim_key), 8) & 192 = 128 AND get_byte(uuid_send(claim_key), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_key), 0) << 4) | (get_byte(uuid_send(claim_key), 1) >> 4) IN (513, 529, 577, 582)) IS true)
);

CREATE TABLE interchange.receipts (
	receipt_id UUID NOT NULL,
	idempotency_key UUID NOT NULL,
	plan_id UUID NOT NULL,
	approval_id UUID NOT NULL,
	binding_id UUID NOT NULL,
	conflict_id UUID,
	kn_id UUID,
	counterpart_id TEXT NOT NULL,
	resource TEXT NOT NULL,
	class_id TEXT NOT NULL,
	counterpart_key TEXT NOT NULL,
	field_id TEXT NOT NULL,
	owner TEXT NOT NULL,
	action TEXT NOT NULL,
	outcome TEXT NOT NULL,
	sync_state TEXT NOT NULL,
	binding_version TEXT NOT NULL,
	base_version TEXT NOT NULL,
	base_hash BYTEA NOT NULL,
	base_value TEXT NOT NULL,
	kn_version TEXT NOT NULL,
	kn_hash BYTEA NOT NULL,
	kn_value TEXT NOT NULL,
	counterpart_version TEXT NOT NULL,
	counterpart_hash BYTEA NOT NULL,
	counterpart_value TEXT NOT NULL,
	written_version TEXT,
	written_hash BYTEA,
	written_value TEXT,
	read_back_version TEXT,
	read_back_hash BYTEA,
	read_back_value TEXT,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	rights TEXT NOT NULL,
	contract_version TEXT NOT NULL,
	contract_digest BYTEA NOT NULL,
	claim_key UUID NOT NULL,
	origin_uri TEXT NOT NULL,
	fetched_at TIMESTAMP WITH TIME ZONE NOT NULL,
	licence TEXT NOT NULL,
	record_version TEXT NOT NULL,
	verification_ref BYTEA,
	verification_purpose TEXT,
	verification_attribution TEXT,
	loss_kind TEXT,
	CONSTRAINT pk_receipts PRIMARY KEY (receipt_id),
	CONSTRAINT ck_receipts_receipt_id_key CHECK ((get_byte(uuid_send(receipt_id), 8) & 192 = 128 AND get_byte(uuid_send(receipt_id), 6) >> 4 = 8 AND (get_byte(uuid_send(receipt_id), 0) << 4) | (get_byte(uuid_send(receipt_id), 1) >> 4) IN (581)) IS true),
	CONSTRAINT ck_receipts_idempotency_key_key CHECK ((get_byte(uuid_send(idempotency_key), 8) & 192 = 128 AND get_byte(uuid_send(idempotency_key), 6) >> 4 = 8 AND (get_byte(uuid_send(idempotency_key), 0) << 4) | (get_byte(uuid_send(idempotency_key), 1) >> 4) IN (578)) IS true),
	CONSTRAINT ck_receipts_plan_id_key CHECK ((get_byte(uuid_send(plan_id), 8) & 192 = 128 AND get_byte(uuid_send(plan_id), 6) >> 4 = 8 AND (get_byte(uuid_send(plan_id), 0) << 4) | (get_byte(uuid_send(plan_id), 1) >> 4) IN (577)) IS true),
	CONSTRAINT ck_receipts_approval_id_key CHECK ((get_byte(uuid_send(approval_id), 8) & 192 = 128 AND get_byte(uuid_send(approval_id), 6) >> 4 = 8 AND (get_byte(uuid_send(approval_id), 0) << 4) | (get_byte(uuid_send(approval_id), 1) >> 4) IN (579)) IS true),
	CONSTRAINT ck_receipts_binding_id_key CHECK ((get_byte(uuid_send(binding_id), 8) & 192 = 128 AND get_byte(uuid_send(binding_id), 6) >> 4 = 8 AND (get_byte(uuid_send(binding_id), 0) << 4) | (get_byte(uuid_send(binding_id), 1) >> 4) IN (576)) IS true),
	CONSTRAINT ck_receipts_conflict_id_key CHECK (conflict_id IS NULL OR (get_byte(uuid_send(conflict_id), 8) & 192 = 128 AND get_byte(uuid_send(conflict_id), 6) >> 4 = 8 AND (get_byte(uuid_send(conflict_id), 0) << 4) | (get_byte(uuid_send(conflict_id), 1) >> 4) IN (580)) IS true),
	CONSTRAINT ck_receipts_kn_id_key CHECK (kn_id IS NULL OR (get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_receipts_owner_enum CHECK (owner IN ('kn', 'counterpart')),
	CONSTRAINT ck_receipts_action_enum CHECK (action IN ('create', 'update')),
	CONSTRAINT ck_receipts_outcome_enum CHECK (outcome IN ('read_back_equal', 'read_back_differs', 'echo', 'conflict', 'skipped')),
	CONSTRAINT ck_receipts_sync_state_enum CHECK (sync_state IN ('in_sync', 'kn_changed', 'counterpart_changed', 'both_changed')),
	CONSTRAINT ck_receipts_base_hash_key CHECK ((octet_length(base_hash) = 32) IS true),
	CONSTRAINT ck_receipts_kn_hash_key CHECK ((octet_length(kn_hash) = 32) IS true),
	CONSTRAINT ck_receipts_counterpart_hash_key CHECK ((octet_length(counterpart_hash) = 32) IS true),
	CONSTRAINT ck_receipts_written_hash_key CHECK (written_hash IS NULL OR (octet_length(written_hash) = 32) IS true),
	CONSTRAINT ck_receipts_read_back_hash_key CHECK (read_back_hash IS NULL OR (octet_length(read_back_hash) = 32) IS true),
	CONSTRAINT ck_receipts_rights_enum CHECK (rights IN ('forbidden', 'restricted', 'permitted', 'owner_private', 'unknown')),
	CONSTRAINT ck_receipts_contract_digest_key CHECK ((octet_length(contract_digest) = 32) IS true),
	CONSTRAINT ck_receipts_claim_key_key CHECK ((get_byte(uuid_send(claim_key), 8) & 192 = 128 AND get_byte(uuid_send(claim_key), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_key), 0) << 4) | (get_byte(uuid_send(claim_key), 1) >> 4) IN (513, 529, 577, 582)) IS true),
	CONSTRAINT ck_receipts_verification_ref_key CHECK (verification_ref IS NULL OR (octet_length(verification_ref) = 32) IS true),
	CONSTRAINT ck_receipts_verification_purpose_enum CHECK (verification_purpose IN ('factual', 'publication', 'terminology', 'integrity', 'workflow')),
	CONSTRAINT ck_receipts_verification_attribution_enum CHECK (verification_attribution IN ('local', 'external')),
	CONSTRAINT ck_receipts_loss_kind_enum CHECK (loss_kind IN ('rights_excluded', 'unrepresentable', 'verification_unsupported')),
	CONSTRAINT ck_receipts_written_record_presence CHECK (num_nonnulls(written_version, written_hash, written_value) IN (0, 3)),
	CONSTRAINT ck_receipts_read_back_record_presence CHECK (num_nonnulls(read_back_version, read_back_hash, read_back_value) IN (0, 3)),
	CONSTRAINT ck_receipts_verification_ref_presence CHECK (num_nonnulls(verification_ref, verification_purpose, verification_attribution) IN (0, 3))
);

ALTER TABLE interchange.approvals ADD CONSTRAINT fk_approvals_plan_id FOREIGN KEY(plan_id) REFERENCES interchange.plans (plan_id) DEFERRABLE INITIALLY DEFERRED;

CREATE UNIQUE INDEX approvals_plan_idx ON interchange.approvals USING btree (plan_id);

COMMENT ON TABLE interchange.approvals IS 'Approval or rejection of one plan, with the approver and provenance.';

COMMENT ON COLUMN interchange.approvals.approval_id IS 'Deterministic approval id';

COMMENT ON COLUMN interchange.approvals.plan_id IS 'Plan this decision covers';

COMMENT ON COLUMN interchange.approvals.decision IS 'Approval decision';

COMMENT ON COLUMN interchange.approvals.approver IS 'Synthetic approver id';

COMMENT ON COLUMN interchange.approvals.approved_at IS 'UTC instant of the decision';

COMMENT ON COLUMN interchange.approvals.purpose IS 'Review purpose';

COMMENT ON COLUMN interchange.approvals.target_digest IS 'Digest of the exact plan content';

COMMENT ON COLUMN interchange.approvals.rights IS 'Rights profile of the decision';

COMMENT ON COLUMN interchange.approvals.claim_key IS 'Key of the claim or record that this row cites';

COMMENT ON COLUMN interchange.approvals.origin_uri IS 'Redacted origin URI with no userinfo';

COMMENT ON COLUMN interchange.approvals.fetched_at IS 'UTC instant the cited record was fetched';

COMMENT ON COLUMN interchange.approvals.licence IS 'Licence token of the cited record';

COMMENT ON COLUMN interchange.approvals.record_version IS 'Version of the cited record, or the digest of its capture';

CREATE UNIQUE INDEX bindings_active_object_idx ON interchange.bindings USING btree (counterpart_id, resource, counterpart_key) WHERE ended_at IS NULL;

CREATE UNIQUE INDEX bindings_active_subject_idx ON interchange.bindings USING btree (kn_id, counterpart_id, resource, series) NULLS NOT DISTINCT WHERE ended_at IS NULL;

COMMENT ON TABLE interchange.bindings IS 'Counterpart bindings. An active binding leaves ended_at null.';

COMMENT ON COLUMN interchange.bindings.binding_id IS 'Deterministic binding id';

COMMENT ON COLUMN interchange.bindings.counterpart_id IS 'Synthetic counterpart instance id';

COMMENT ON COLUMN interchange.bindings.resource IS 'Counterpart resource name';

COMMENT ON COLUMN interchange.bindings.class_id IS 'Interchange class id of the bound KN object';

COMMENT ON COLUMN interchange.bindings.counterpart_key IS 'Counterpart object key';

COMMENT ON COLUMN interchange.bindings.kn_id IS 'Subject KN ID; null when the binding is a parameter template';

COMMENT ON COLUMN interchange.bindings.series IS 'Digest of the conditions or template field; empty for an object';

COMMENT ON COLUMN interchange.bindings.template_key IS 'Counterpart key of the template that KN gave to an observation; null without one';

COMMENT ON COLUMN interchange.bindings.binding_version IS 'Binding generation';

COMMENT ON COLUMN interchange.bindings.bound_at IS 'UTC instant the binding was recorded';

COMMENT ON COLUMN interchange.bindings.status IS 'Binding status';

COMMENT ON COLUMN interchange.bindings.redirect_state IS 'Redirect state';

COMMENT ON COLUMN interchange.bindings.redirect_kn_id IS 'KN ID the binding redirects to';

COMMENT ON COLUMN interchange.bindings.ended_at IS 'UTC instant the binding closed';

COMMENT ON COLUMN interchange.bindings.rights IS 'Rights profile of the binding';

COMMENT ON COLUMN interchange.bindings.claim_key IS 'Key of the claim or record that this row cites';

COMMENT ON COLUMN interchange.bindings.origin_uri IS 'Redacted origin URI with no userinfo';

COMMENT ON COLUMN interchange.bindings.fetched_at IS 'UTC instant the cited record was fetched';

COMMENT ON COLUMN interchange.bindings.licence IS 'Licence token of the cited record';

COMMENT ON COLUMN interchange.bindings.record_version IS 'Version of the cited record, or the digest of its capture';

ALTER TABLE interchange.conflicts ADD CONSTRAINT fk_conflicts_binding_id FOREIGN KEY(binding_id) REFERENCES interchange.bindings (binding_id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE interchange.conflicts ADD CONSTRAINT fk_conflicts_other_binding_id FOREIGN KEY(other_binding_id) REFERENCES interchange.bindings (binding_id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE interchange.conflicts ADD CONSTRAINT fk_conflicts_plan_id FOREIGN KEY(plan_id) REFERENCES interchange.plans (plan_id) DEFERRABLE INITIALLY DEFERRED;

CREATE UNIQUE INDEX conflicts_open_idx ON interchange.conflicts USING btree (kind, counterpart_id, resource, counterpart_key, field_id) WHERE resolved_at IS NULL;

COMMENT ON TABLE interchange.conflicts IS 'Recorded conflicts. field_id is binding when the conflict names the whole binding.';

COMMENT ON COLUMN interchange.conflicts.conflict_id IS 'Deterministic conflict id';

COMMENT ON COLUMN interchange.conflicts.kind IS 'Conflict kind';

COMMENT ON COLUMN interchange.conflicts.binding_id IS 'Binding this conflict cites';

COMMENT ON COLUMN interchange.conflicts.other_binding_id IS 'Second binding of a duplicate-binding conflict';

COMMENT ON COLUMN interchange.conflicts.field_id IS 'Interchange field ID, or binding';

COMMENT ON COLUMN interchange.conflicts.kn_id IS 'KN ID named by the conflict; null for a parameter template';

COMMENT ON COLUMN interchange.conflicts.counterpart_id IS 'Counterpart instance id';

COMMENT ON COLUMN interchange.conflicts.resource IS 'Counterpart resource name';

COMMENT ON COLUMN interchange.conflicts.class_id IS 'Interchange class id of the bound KN object';

COMMENT ON COLUMN interchange.conflicts.counterpart_key IS 'Counterpart object key';

COMMENT ON COLUMN interchange.conflicts.opened_at IS 'UTC instant the conflict was recorded';

COMMENT ON COLUMN interchange.conflicts.resolved_at IS 'UTC instant the conflict closed';

COMMENT ON COLUMN interchange.conflicts.plan_id IS 'Plan that recorded the conflict';

COMMENT ON COLUMN interchange.conflicts.detail_json IS 'Canonical JSON object with no credentials';

COMMENT ON COLUMN interchange.conflicts.rights IS 'Rights profile of the conflict';

COMMENT ON COLUMN interchange.conflicts.claim_key IS 'Key of the claim or record that this row cites';

COMMENT ON COLUMN interchange.conflicts.origin_uri IS 'Redacted origin URI with no userinfo';

COMMENT ON COLUMN interchange.conflicts.fetched_at IS 'UTC instant the cited record was fetched';

COMMENT ON COLUMN interchange.conflicts.licence IS 'Licence token of the cited record';

COMMENT ON COLUMN interchange.conflicts.record_version IS 'Version of the cited record, or the digest of its capture';

COMMENT ON TABLE interchange.field_owners IS 'One owner for each mapped interchange field of a counterpart resource.';

COMMENT ON COLUMN interchange.field_owners.counterpart_id IS 'Counterpart instance id';

COMMENT ON COLUMN interchange.field_owners.resource IS 'Counterpart resource name';

COMMENT ON COLUMN interchange.field_owners.class_id IS 'Interchange class id of the field';

COMMENT ON COLUMN interchange.field_owners.field_id IS 'Interchange field ID';

COMMENT ON COLUMN interchange.field_owners.owner IS 'Field owner';

COMMENT ON COLUMN interchange.field_owners.rights IS 'Rights profile of the field';

ALTER TABLE interchange.field_sync ADD CONSTRAINT fk_field_sync_binding_id FOREIGN KEY(binding_id) REFERENCES interchange.bindings (binding_id) DEFERRABLE INITIALLY DEFERRED;

COMMENT ON TABLE interchange.field_sync IS 'Base, KN and counterpart versions and hashes for one bound field.';

COMMENT ON COLUMN interchange.field_sync.binding_id IS 'Binding that holds this field';

COMMENT ON COLUMN interchange.field_sync.field_id IS 'Interchange field ID';

COMMENT ON COLUMN interchange.field_sync.owner IS 'Field owner copied from ownership';

COMMENT ON COLUMN interchange.field_sync.sync_state IS 'Stored sync state';

COMMENT ON COLUMN interchange.field_sync.base_version IS 'base version';

COMMENT ON COLUMN interchange.field_sync.base_hash IS 'SHA-256 of the base value';

COMMENT ON COLUMN interchange.field_sync.base_value IS 'Canonical JSON base value';

COMMENT ON COLUMN interchange.field_sync.kn_version IS 'KN version';

COMMENT ON COLUMN interchange.field_sync.kn_hash IS 'SHA-256 of the KN value';

COMMENT ON COLUMN interchange.field_sync.kn_value IS 'Canonical JSON KN value';

COMMENT ON COLUMN interchange.field_sync.counterpart_version IS 'counterpart version';

COMMENT ON COLUMN interchange.field_sync.counterpart_hash IS 'SHA-256 of the counterpart value';

COMMENT ON COLUMN interchange.field_sync.counterpart_value IS 'Canonical JSON counterpart value';

ALTER TABLE interchange.plan_operations ADD CONSTRAINT fk_plan_operations_binding_id FOREIGN KEY(binding_id) REFERENCES interchange.bindings (binding_id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE interchange.plan_operations ADD CONSTRAINT fk_plan_operations_plan_id FOREIGN KEY(plan_id) REFERENCES interchange.plans (plan_id) DEFERRABLE INITIALLY DEFERRED;

CREATE UNIQUE INDEX plan_operations_field_idx ON interchange.plan_operations USING btree (plan_id, binding_id, field_id);

COMMENT ON TABLE interchange.plan_operations IS 'One field action. The primary key is the resumable operation key.';

COMMENT ON COLUMN interchange.plan_operations.idempotency_key IS 'Resumable operation key';

COMMENT ON COLUMN interchange.plan_operations.plan_id IS 'Plan that contains this action';

COMMENT ON COLUMN interchange.plan_operations.binding_id IS 'Binding this action addresses';

COMMENT ON COLUMN interchange.plan_operations.field_id IS 'Interchange field ID';

COMMENT ON COLUMN interchange.plan_operations.action IS 'Create or update. Deletion is absent.';

COMMENT ON COLUMN interchange.plan_operations.sequence IS 'Dependency order within the plan';

COMMENT ON COLUMN interchange.plan_operations.owner IS 'Field owner';

COMMENT ON COLUMN interchange.plan_operations.rights IS 'Rights profile of the action';

COMMENT ON COLUMN interchange.plan_operations.before_version IS 'Version before the action';

COMMENT ON COLUMN interchange.plan_operations.before_hash IS 'Hash before the action';

COMMENT ON COLUMN interchange.plan_operations.after_version IS 'Version the action proposes';

COMMENT ON COLUMN interchange.plan_operations.after_hash IS 'Hash the action proposes';

CREATE UNIQUE INDEX plans_idempotency_idx ON interchange.plans USING btree (idempotency_key);

COMMENT ON TABLE interchange.plans IS 'Exchange plans. idempotency_key resumes the same plan version.';

COMMENT ON COLUMN interchange.plans.plan_id IS 'Deterministic plan id';

COMMENT ON COLUMN interchange.plans.idempotency_key IS 'Resumable plan key';

COMMENT ON COLUMN interchange.plans.counterpart_id IS 'Counterpart instance id';

COMMENT ON COLUMN interchange.plans.plan_version IS 'Plan version';

COMMENT ON COLUMN interchange.plans.status IS 'Plan status';

COMMENT ON COLUMN interchange.plans.created_at IS 'UTC instant the plan was recorded';

COMMENT ON COLUMN interchange.plans.contract_version IS 'Interchange contract version';

COMMENT ON COLUMN interchange.plans.contract_digest IS 'Interchange contract digest';

COMMENT ON COLUMN interchange.plans.rights IS 'Rights profile of the plan';

COMMENT ON COLUMN interchange.plans.claim_key IS 'Key of the claim or record that this row cites';

COMMENT ON COLUMN interchange.plans.origin_uri IS 'Redacted origin URI with no userinfo';

COMMENT ON COLUMN interchange.plans.fetched_at IS 'UTC instant the cited record was fetched';

COMMENT ON COLUMN interchange.plans.licence IS 'Licence token of the cited record';

COMMENT ON COLUMN interchange.plans.record_version IS 'Version of the cited record, or the digest of its capture';

ALTER TABLE interchange.receipts ADD CONSTRAINT fk_receipts_approval_id FOREIGN KEY(approval_id) REFERENCES interchange.approvals (approval_id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE interchange.receipts ADD CONSTRAINT fk_receipts_binding_id FOREIGN KEY(binding_id) REFERENCES interchange.bindings (binding_id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE interchange.receipts ADD CONSTRAINT fk_receipts_conflict_id FOREIGN KEY(conflict_id) REFERENCES interchange.conflicts (conflict_id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE interchange.receipts ADD CONSTRAINT fk_receipts_idempotency_key FOREIGN KEY(idempotency_key) REFERENCES interchange.plan_operations (idempotency_key) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE interchange.receipts ADD CONSTRAINT fk_receipts_plan_id FOREIGN KEY(plan_id) REFERENCES interchange.plans (plan_id) DEFERRABLE INITIALLY DEFERRED;

CREATE UNIQUE INDEX receipts_key_idx ON interchange.receipts USING btree (idempotency_key);

COMMENT ON TABLE interchange.receipts IS 'Read-back receipts. Columns cover later apply, echo, conflict, loss and verification.';

COMMENT ON COLUMN interchange.receipts.receipt_id IS 'Deterministic receipt id';

COMMENT ON COLUMN interchange.receipts.idempotency_key IS 'Operation key this receipt closes';

COMMENT ON COLUMN interchange.receipts.plan_id IS 'Plan the operation belongs to';

COMMENT ON COLUMN interchange.receipts.approval_id IS 'Approval that authorized the plan';

COMMENT ON COLUMN interchange.receipts.binding_id IS 'Binding the receipt addresses';

COMMENT ON COLUMN interchange.receipts.conflict_id IS 'Conflict cited by a conflict outcome';

COMMENT ON COLUMN interchange.receipts.kn_id IS 'Subject KN ID at receipt time; null for a parameter template';

COMMENT ON COLUMN interchange.receipts.counterpart_id IS 'Counterpart instance id';

COMMENT ON COLUMN interchange.receipts.resource IS 'Counterpart resource name';

COMMENT ON COLUMN interchange.receipts.class_id IS 'Interchange class id of the bound KN object';

COMMENT ON COLUMN interchange.receipts.counterpart_key IS 'Counterpart object key';

COMMENT ON COLUMN interchange.receipts.field_id IS 'Interchange field ID';

COMMENT ON COLUMN interchange.receipts.owner IS 'Field owner';

COMMENT ON COLUMN interchange.receipts.action IS 'Planned action';

COMMENT ON COLUMN interchange.receipts.outcome IS 'Receipt outcome';

COMMENT ON COLUMN interchange.receipts.sync_state IS 'Sync state copied onto the receipt';

COMMENT ON COLUMN interchange.receipts.binding_version IS 'Binding generation at receipt time';

COMMENT ON COLUMN interchange.receipts.base_version IS 'base version';

COMMENT ON COLUMN interchange.receipts.base_hash IS 'SHA-256 of the base value';

COMMENT ON COLUMN interchange.receipts.base_value IS 'Canonical JSON base value';

COMMENT ON COLUMN interchange.receipts.kn_version IS 'KN version';

COMMENT ON COLUMN interchange.receipts.kn_hash IS 'SHA-256 of the KN value';

COMMENT ON COLUMN interchange.receipts.kn_value IS 'Canonical JSON KN value';

COMMENT ON COLUMN interchange.receipts.counterpart_version IS 'counterpart version';

COMMENT ON COLUMN interchange.receipts.counterpart_hash IS 'SHA-256 of the counterpart value';

COMMENT ON COLUMN interchange.receipts.counterpart_value IS 'Canonical JSON counterpart value';

COMMENT ON COLUMN interchange.receipts.written_version IS 'written version';

COMMENT ON COLUMN interchange.receipts.written_hash IS 'SHA-256 of the written value';

COMMENT ON COLUMN interchange.receipts.written_value IS 'Canonical JSON written value';

COMMENT ON COLUMN interchange.receipts.read_back_version IS 'read-back version';

COMMENT ON COLUMN interchange.receipts.read_back_hash IS 'SHA-256 of the read-back value';

COMMENT ON COLUMN interchange.receipts.read_back_value IS 'Canonical JSON read-back value';

COMMENT ON COLUMN interchange.receipts.recorded_at IS 'UTC instant the receipt was recorded';

COMMENT ON COLUMN interchange.receipts.rights IS 'Rights profile of the receipt';

COMMENT ON COLUMN interchange.receipts.contract_version IS 'Interchange contract version';

COMMENT ON COLUMN interchange.receipts.contract_digest IS 'Interchange contract digest';

COMMENT ON COLUMN interchange.receipts.claim_key IS 'Key of the claim or record that this row cites';

COMMENT ON COLUMN interchange.receipts.origin_uri IS 'Redacted origin URI with no userinfo';

COMMENT ON COLUMN interchange.receipts.fetched_at IS 'UTC instant the cited record was fetched';

COMMENT ON COLUMN interchange.receipts.licence IS 'Licence token of the cited record';

COMMENT ON COLUMN interchange.receipts.record_version IS 'Version of the cited record, or the digest of its capture';

COMMENT ON COLUMN interchange.receipts.verification_ref IS 'Digest of a referenced review';

COMMENT ON COLUMN interchange.receipts.verification_purpose IS 'Purpose of the referenced review';

COMMENT ON COLUMN interchange.receipts.verification_attribution IS 'Whether the reference is local or external';

COMMENT ON COLUMN interchange.receipts.loss_kind IS 'Loss kind when the field could not be carried';
