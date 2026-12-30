CREATE TABLE supply.compliance_declarations (
	declaration_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	jurisdiction TEXT,
	rohs_status TEXT,
	rohs_directive TEXT,
	reach_svhc TEXT,
	halogen_free BOOLEAN,
	lead_free BOOLEAN,
	conflict_minerals_report TEXT,
	material_declaration TEXT,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_compliance_declarations PRIMARY KEY (declaration_id),
	CONSTRAINT ck_compliance_declarations_declaration_id_key CHECK ((get_byte(uuid_send(declaration_id), 8) & 192 = 128 AND get_byte(uuid_send(declaration_id), 6) >> 4 = 8 AND (get_byte(uuid_send(declaration_id), 0) << 4) | (get_byte(uuid_send(declaration_id), 1) >> 4) IN (549)) IS true),
	CONSTRAINT ck_compliance_declarations_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_compliance_declarations_rohs_status_enum CHECK (rohs_status IN ('compliant', 'compliant_with_exemption', 'not_compliant', 'unknown')),
	CONSTRAINT ck_compliance_declarations_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_compliance_declarations_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_compliance_declarations_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed')),
	CONSTRAINT ck_compliance_declarations_one_declaration_presence CHECK (num_nonnulls(rohs_status, reach_svhc, halogen_free, lead_free, conflict_minerals_report, material_declaration) = 1)
);

CREATE TABLE supply.document_links (
	link_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	document_kn_id UUID NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_document_links PRIMARY KEY (link_id),
	CONSTRAINT ck_document_links_link_id_key CHECK ((get_byte(uuid_send(link_id), 8) & 192 = 128 AND get_byte(uuid_send(link_id), 6) >> 4 = 8 AND (get_byte(uuid_send(link_id), 0) << 4) | (get_byte(uuid_send(link_id), 1) >> 4) IN (552)) IS true),
	CONSTRAINT ck_document_links_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_document_links_document_kn_id_key CHECK ((get_byte(uuid_send(document_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(document_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_document_links_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_document_links_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_document_links_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE supply.document_references (
	kn_id UUID NOT NULL,
	kind TEXT NOT NULL,
	uri TEXT NOT NULL,
	title TEXT,
	number TEXT,
	revision TEXT,
	published_on TEXT,
	sha256 BYTEA,
	rights TEXT,
	notice_id TEXT,
	notice_kind TEXT,
	notice_published_on TEXT,
	notice_effective_on TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_document_references PRIMARY KEY (kn_id),
	CONSTRAINT ck_document_references_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_document_references_kind_enum CHECK (kind IN ('datasheet', 'errata', 'application_note', 'reference_manual', 'user_manual', 'pcn', 'pdn', 'cad_symbol', 'footprint', 'model_3d', 'compliance_declaration', 'certificate', 'handling_instructions', 'product_page', 'flyer', 'other')),
	CONSTRAINT ck_document_references_published_on_precision CHECK (published_on ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_document_references_sha256_key CHECK (sha256 IS NULL OR (octet_length(sha256) = 32) IS true),
	CONSTRAINT ck_document_references_notice_kind_enum CHECK (notice_kind IN ('pcn', 'pdn', 'eol')),
	CONSTRAINT ck_document_references_notice_published_on_precision CHECK (notice_published_on ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_document_references_notice_effective_on_precision CHECK (notice_effective_on ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_document_references_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true),
	CONSTRAINT ck_document_references_notice_presence CHECK (num_nonnulls(notice_id, notice_kind) IN (0, 2))
);

CREATE TABLE supply.leadtime_observations (
	leadtime_id UUID NOT NULL,
	offer_kn_id UUID NOT NULL,
	factory_days BIGINT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_leadtime_observations PRIMARY KEY (leadtime_id),
	CONSTRAINT ck_leadtime_observations_leadtime_id_key CHECK ((get_byte(uuid_send(leadtime_id), 8) & 192 = 128 AND get_byte(uuid_send(leadtime_id), 6) >> 4 = 8 AND (get_byte(uuid_send(leadtime_id), 0) << 4) | (get_byte(uuid_send(leadtime_id), 1) >> 4) IN (546)) IS true),
	CONSTRAINT ck_leadtime_observations_offer_kn_id_key CHECK ((get_byte(uuid_send(offer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(offer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_leadtime_observations_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_leadtime_observations_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_leadtime_observations_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE supply.lifecycle_declarations (
	declaration_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	status TEXT NOT NULL,
	effective_date TEXT,
	last_time_buy_date TEXT,
	last_ship_date TEXT,
	longevity_end_date TEXT,
	notice_kn_id UUID,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_lifecycle_declarations PRIMARY KEY (declaration_id),
	CONSTRAINT ck_lifecycle_declarations_declaration_id_key CHECK ((get_byte(uuid_send(declaration_id), 8) & 192 = 128 AND get_byte(uuid_send(declaration_id), 6) >> 4 = 8 AND (get_byte(uuid_send(declaration_id), 0) << 4) | (get_byte(uuid_send(declaration_id), 1) >> 4) IN (548)) IS true),
	CONSTRAINT ck_lifecycle_declarations_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_lifecycle_declarations_status_enum CHECK (status IN ('research', 'announced', 'preview', 'sampling', 'active', 'nrnd', 'last_time_buy', 'end_of_life', 'obsolete')),
	CONSTRAINT ck_lifecycle_declarations_effective_date_precision CHECK (effective_date ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_lifecycle_declarations_last_time_buy_date_precision CHECK (last_time_buy_date ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_lifecycle_declarations_last_ship_date_precision CHECK (last_ship_date ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_lifecycle_declarations_longevity_end_date_precision CHECK (longevity_end_date ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_lifecycle_declarations_notice_kn_id_key CHECK (notice_kn_id IS NULL OR (get_byte(uuid_send(notice_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(notice_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_lifecycle_declarations_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_lifecycle_declarations_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_lifecycle_declarations_assertion_type_enum CHECK (assertion_type IN ('declared', 'reported'))
);

CREATE TABLE supply.manufacturer_parts (
	kn_id UUID NOT NULL,
	manufacturer_kn_id UUID NOT NULL,
	mpn TEXT NOT NULL,
	mpn_normalized TEXT NOT NULL,
	model_kn_id UUID,
	series TEXT,
	revision TEXT,
	package_code TEXT,
	packaging_suffix TEXT,
	gtin TEXT,
	description_short TEXT,
	description_long TEXT,
	description_language TEXT,
	keywords TEXT,
	vendor_updated_at TIMESTAMP WITH TIME ZONE,
	package_type TEXT,
	pin_count BIGINT,
	length NUMERIC(38, 18),
	width NUMERIC(38, 18),
	height NUMERIC(38, 18),
	weight NUMERIC(38, 18),
	msl TEXT,
	peak_reflow_temp NUMERIC(38, 18),
	peak_reflow_time NUMERIC(38, 18),
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_manufacturer_parts PRIMARY KEY (kn_id),
	CONSTRAINT ck_manufacturer_parts_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_manufacturer_parts_manufacturer_kn_id_key CHECK ((get_byte(uuid_send(manufacturer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(manufacturer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_manufacturer_parts_model_kn_id_key CHECK (model_kn_id IS NULL OR (get_byte(uuid_send(model_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(model_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_manufacturer_parts_msl_enum CHECK (msl IN ('1', '2', '2a', '3', '4', '5', '5a', '6')),
	CONSTRAINT ck_manufacturer_parts_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.media_references (
	media_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	kind TEXT NOT NULL,
	uri TEXT NOT NULL,
	sha256 BYTEA,
	credit TEXT,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_media_references PRIMARY KEY (media_id),
	CONSTRAINT ck_media_references_media_id_key CHECK ((get_byte(uuid_send(media_id), 8) & 192 = 128 AND get_byte(uuid_send(media_id), 6) >> 4 = 8 AND (get_byte(uuid_send(media_id), 0) << 4) | (get_byte(uuid_send(media_id), 1) >> 4) IN (553)) IS true),
	CONSTRAINT ck_media_references_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_media_references_kind_enum CHECK (kind IN ('image', 'diagram', 'video')),
	CONSTRAINT ck_media_references_sha256_key CHECK (sha256 IS NULL OR (octet_length(sha256) = 32) IS true),
	CONSTRAINT ck_media_references_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_media_references_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_media_references_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE supply.orderable_variants (
	kn_id UUID NOT NULL,
	part_kn_id UUID NOT NULL,
	ordering_suffix TEXT,
	manufacturer_code TEXT,
	gtin TEXT,
	packaging TEXT,
	standard_pack_quantity BIGINT,
	minimum_order_quantity BIGINT,
	order_multiple BIGINT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_orderable_variants PRIMARY KEY (kn_id),
	CONSTRAINT ck_orderable_variants_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_orderable_variants_part_kn_id_key CHECK ((get_byte(uuid_send(part_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(part_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_orderable_variants_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.organization_aliases (
	kn_id UUID NOT NULL,
	alias TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_organization_aliases PRIMARY KEY (kn_id, alias),
	CONSTRAINT ck_organization_aliases_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_aliases_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.organization_brands (
	kn_id UUID NOT NULL,
	brand TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_organization_brands PRIMARY KEY (kn_id, brand),
	CONSTRAINT ck_organization_brands_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_brands_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.organization_control (
	control_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	parent_kn_id UUID NOT NULL,
	control_type TEXT NOT NULL,
	as_of TEXT,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_organization_control PRIMARY KEY (control_id),
	CONSTRAINT ck_organization_control_control_id_key CHECK ((get_byte(uuid_send(control_id), 8) & 192 = 128 AND get_byte(uuid_send(control_id), 6) >> 4 = 8 AND (get_byte(uuid_send(control_id), 0) << 4) | (get_byte(uuid_send(control_id), 1) >> 4) IN (551)) IS true),
	CONSTRAINT ck_organization_control_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_control_parent_kn_id_key CHECK ((get_byte(uuid_send(parent_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(parent_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_control_control_type_enum CHECK (control_type IN ('direct_parent', 'ultimate_parent', 'controlling_interest')),
	CONSTRAINT ck_organization_control_as_of_precision CHECK (as_of ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_organization_control_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_organization_control_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_organization_control_assertion_type_enum CHECK (assertion_type IN ('declared'))
);

CREATE TABLE supply.organization_roles (
	kn_id UUID NOT NULL,
	role TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_organization_roles PRIMARY KEY (kn_id, role),
	CONSTRAINT ck_organization_roles_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_roles_role_enum CHECK (role IN ('manufacturer', 'brand_owner', 'distributor', 'authorized_reseller', 'contract_manufacturer')),
	CONSTRAINT ck_organization_roles_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.organization_tax_ids (
	kn_id UUID NOT NULL,
	jurisdiction TEXT NOT NULL,
	tax_id TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_organization_tax_ids PRIMARY KEY (kn_id, jurisdiction, tax_id),
	CONSTRAINT ck_organization_tax_ids_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_tax_ids_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.organizations (
	kn_id UUID NOT NULL,
	name TEXT,
	lei TEXT,
	website TEXT,
	domain TEXT,
	country TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_organizations PRIMARY KEY (kn_id),
	CONSTRAINT ck_organizations_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organizations_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.parameter_observations (
	observation_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	field_id TEXT NOT NULL,
	native_name TEXT,
	native_code TEXT,
	raw_value TEXT NOT NULL,
	unit TEXT,
	value_min NUMERIC(38, 18),
	value_typ NUMERIC(38, 18),
	value_max NUMERIC(38, 18),
	normalized_unit TEXT,
	conversion_rule TEXT,
	value_text TEXT,
	qualifier TEXT NOT NULL,
	conditions_json TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_parameter_observations PRIMARY KEY (observation_id),
	CONSTRAINT ck_parameter_observations_observation_id_key CHECK ((get_byte(uuid_send(observation_id), 8) & 192 = 128 AND get_byte(uuid_send(observation_id), 6) >> 4 = 8 AND (get_byte(uuid_send(observation_id), 0) << 4) | (get_byte(uuid_send(observation_id), 1) >> 4) IN (547)) IS true),
	CONSTRAINT ck_parameter_observations_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_parameter_observations_qualifier_enum CHECK (qualifier IN ('measured', 'declared', 'derived', 'absolute_maximum', 'recommended_operating')),
	CONSTRAINT ck_parameter_observations_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_parameter_observations_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_parameter_observations_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported')),
	CONSTRAINT ck_parameter_observations_unit_conversion_presence CHECK (num_nonnulls(normalized_unit, conversion_rule) IN (0, 2))
);

CREATE TABLE supply.part_aliases (
	kn_id UUID NOT NULL,
	alias TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_part_aliases PRIMARY KEY (kn_id, alias),
	CONSTRAINT ck_part_aliases_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_part_aliases_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.price_observations (
	price_id UUID NOT NULL,
	offer_kn_id UUID NOT NULL,
	quantity BIGINT NOT NULL,
	unit_price NUMERIC(38, 18) NOT NULL,
	currency TEXT NOT NULL,
	customer_class TEXT NOT NULL,
	tax_basis TEXT,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_price_observations PRIMARY KEY (price_id),
	CONSTRAINT ck_price_observations_price_id_key CHECK ((get_byte(uuid_send(price_id), 8) & 192 = 128 AND get_byte(uuid_send(price_id), 6) >> 4 = 8 AND (get_byte(uuid_send(price_id), 0) << 4) | (get_byte(uuid_send(price_id), 1) >> 4) IN (544)) IS true),
	CONSTRAINT ck_price_observations_offer_kn_id_key CHECK ((get_byte(uuid_send(offer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(offer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_price_observations_customer_class_enum CHECK (customer_class IN ('list', 'account', 'contract')),
	CONSTRAINT ck_price_observations_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_price_observations_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_price_observations_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE supply.product_families (
	kn_id UUID NOT NULL,
	manufacturer_kn_id UUID NOT NULL,
	name TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_product_families PRIMARY KEY (kn_id),
	CONSTRAINT ck_product_families_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_product_families_manufacturer_kn_id_key CHECK ((get_byte(uuid_send(manufacturer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(manufacturer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_product_families_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.product_models (
	kn_id UUID NOT NULL,
	manufacturer_kn_id UUID NOT NULL,
	family_kn_id UUID,
	name TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_product_models PRIMARY KEY (kn_id),
	CONSTRAINT ck_product_models_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_product_models_manufacturer_kn_id_key CHECK ((get_byte(uuid_send(manufacturer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(manufacturer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_product_models_family_kn_id_key CHECK (family_kn_id IS NULL OR (get_byte(uuid_send(family_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(family_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_product_models_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.stock_observations (
	stock_id UUID NOT NULL,
	offer_kn_id UUID NOT NULL,
	kind TEXT NOT NULL,
	quantity BIGINT NOT NULL,
	expected_on TEXT,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_stock_observations PRIMARY KEY (stock_id),
	CONSTRAINT ck_stock_observations_stock_id_key CHECK ((get_byte(uuid_send(stock_id), 8) & 192 = 128 AND get_byte(uuid_send(stock_id), 6) >> 4 = 8 AND (get_byte(uuid_send(stock_id), 0) << 4) | (get_byte(uuid_send(stock_id), 1) >> 4) IN (545)) IS true),
	CONSTRAINT ck_stock_observations_offer_kn_id_key CHECK ((get_byte(uuid_send(offer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(offer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_stock_observations_kind_enum CHECK (kind IN ('on_hand', 'factory', 'on_order')),
	CONSTRAINT ck_stock_observations_expected_on_precision CHECK (expected_on ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_stock_observations_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_stock_observations_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_stock_observations_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE supply.substitute_relations (
	relation_id UUID NOT NULL,
	source_part_kn_id UUID NOT NULL,
	target_part_kn_id UUID NOT NULL,
	declared_by TEXT NOT NULL,
	kind TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_substitute_relations PRIMARY KEY (relation_id),
	CONSTRAINT ck_substitute_relations_relation_id_key CHECK ((get_byte(uuid_send(relation_id), 8) & 192 = 128 AND get_byte(uuid_send(relation_id), 6) >> 4 = 8 AND (get_byte(uuid_send(relation_id), 0) << 4) | (get_byte(uuid_send(relation_id), 1) >> 4) IN (555)) IS true),
	CONSTRAINT ck_substitute_relations_source_part_kn_id_key CHECK ((get_byte(uuid_send(source_part_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(source_part_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_substitute_relations_target_part_kn_id_key CHECK ((get_byte(uuid_send(target_part_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(target_part_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_substitute_relations_declared_by_enum CHECK (declared_by IN ('manufacturer', 'distributor', 'aggregator', 'analyst')),
	CONSTRAINT ck_substitute_relations_kind_enum CHECK (kind IN ('drop_in', 'functional_equivalent', 'upgrade', 'cross_reference')),
	CONSTRAINT ck_substitute_relations_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_substitute_relations_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_substitute_relations_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE supply.supplier_offers (
	kn_id UUID NOT NULL,
	supplier_kn_id UUID NOT NULL,
	sku TEXT NOT NULL,
	variant_kn_id UUID NOT NULL,
	packaging TEXT,
	pack_quantity BIGINT,
	minimum_order_quantity BIGINT,
	order_multiple BIGINT,
	maximum_order_quantity BIGINT,
	ship_from_region TEXT,
	authorized BOOLEAN,
	product_uri TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_supplier_offers PRIMARY KEY (kn_id),
	CONSTRAINT ck_supplier_offers_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_supplier_offers_supplier_kn_id_key CHECK ((get_byte(uuid_send(supplier_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(supplier_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_supplier_offers_variant_kn_id_key CHECK ((get_byte(uuid_send(variant_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(variant_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_supplier_offers_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE supply.trade_declarations (
	declaration_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	jurisdiction TEXT NOT NULL,
	country_of_origin TEXT,
	export_classification TEXT,
	tariff_code TEXT,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_trade_declarations PRIMARY KEY (declaration_id),
	CONSTRAINT ck_trade_declarations_declaration_id_key CHECK ((get_byte(uuid_send(declaration_id), 8) & 192 = 128 AND get_byte(uuid_send(declaration_id), 6) >> 4 = 8 AND (get_byte(uuid_send(declaration_id), 0) << 4) | (get_byte(uuid_send(declaration_id), 1) >> 4) IN (550)) IS true),
	CONSTRAINT ck_trade_declarations_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_trade_declarations_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_trade_declarations_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_trade_declarations_assertion_type_enum CHECK (assertion_type IN ('declared')),
	CONSTRAINT ck_trade_declarations_one_declaration_presence CHECK (num_nonnulls(country_of_origin, export_classification, tariff_code) = 1)
);

CREATE TABLE supply.vendor_categories (
	category_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	label TEXT NOT NULL,
	code TEXT,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_vendor_categories PRIMARY KEY (category_id),
	CONSTRAINT ck_vendor_categories_category_id_key CHECK ((get_byte(uuid_send(category_id), 8) & 192 = 128 AND get_byte(uuid_send(category_id), 6) >> 4 = 8 AND (get_byte(uuid_send(category_id), 0) << 4) | (get_byte(uuid_send(category_id), 1) >> 4) IN (554)) IS true),
	CONSTRAINT ck_vendor_categories_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_vendor_categories_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_vendor_categories_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_vendor_categories_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE INDEX compliance_declarations_subject_idx ON supply.compliance_declarations USING btree (subject_kn_id);

COMMENT ON TABLE supply.compliance_declarations IS 'Cited compliance declarations of a part; one declaration per row.';

COMMENT ON COLUMN supply.compliance_declarations.declaration_id IS 'Key derived from the declaration and its source version';

COMMENT ON COLUMN supply.compliance_declarations.subject_kn_id IS 'Manufacturer part or orderable variant KN ID';

COMMENT ON COLUMN supply.compliance_declarations.jurisdiction IS 'ISO 3166-1 alpha-2 code or EU the declaration applies in; null when not jurisdictional';

COMMENT ON COLUMN supply.compliance_declarations.rohs_status IS 'compliance.rohs_status';

COMMENT ON COLUMN supply.compliance_declarations.rohs_directive IS 'Directive version such as 2011/65/EU with 2015/863.';

COMMENT ON COLUMN supply.compliance_declarations.reach_svhc IS 'SVHC status or substance list with the candidate-list date.';

COMMENT ON COLUMN supply.compliance_declarations.halogen_free IS 'compliance.halogen_free';

COMMENT ON COLUMN supply.compliance_declarations.lead_free IS 'compliance.lead_free';

COMMENT ON COLUMN supply.compliance_declarations.conflict_minerals_report IS 'Cited CMRT or report URI; the document itself is a link-and-hash reference.';

COMMENT ON COLUMN supply.compliance_declarations.material_declaration IS 'compliance.material_declaration';

COMMENT ON COLUMN supply.compliance_declarations.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.compliance_declarations.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.compliance_declarations.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.compliance_declarations.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.compliance_declarations.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.compliance_declarations.recorded_at IS 'UTC knowledge time KN recorded the row';

CREATE INDEX document_links_subject_idx ON supply.document_links USING btree (subject_kn_id);

COMMENT ON TABLE supply.document_links IS 'Cited links from a part, variant, model or organization to a document reference.';

COMMENT ON COLUMN supply.document_links.link_id IS 'Key derived from the link and its source version';

COMMENT ON COLUMN supply.document_links.subject_kn_id IS 'KN ID of the object the document describes';

COMMENT ON COLUMN supply.document_links.document_kn_id IS 'Document reference KN ID';

COMMENT ON COLUMN supply.document_links.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.document_links.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.document_links.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.document_links.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.document_links.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.document_links.recorded_at IS 'UTC knowledge time KN recorded the row';

CREATE INDEX document_references_uri_idx ON supply.document_references USING btree (uri);

COMMENT ON TABLE supply.document_references IS 'Documents and notices as link-and-hash references; bytes only where the licence permits.';

COMMENT ON COLUMN supply.document_references.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN supply.document_references.kind IS 'document.kind';

COMMENT ON COLUMN supply.document_references.uri IS 'document.uri';

COMMENT ON COLUMN supply.document_references.title IS 'document.title';

COMMENT ON COLUMN supply.document_references.number IS 'Publisher document number such as BST-BMI270-DS000.';

COMMENT ON COLUMN supply.document_references.revision IS 'document.revision';

COMMENT ON COLUMN supply.document_references.published_on IS 'Partial ISO publication date';

COMMENT ON COLUMN supply.document_references.sha256 IS 'Computed by KN when the bytes are fetched under a permitting licence.';

COMMENT ON COLUMN supply.document_references.rights IS 'Copy permission and access condition, such as account required.';

COMMENT ON COLUMN supply.document_references.notice_id IS 'notice.id';

COMMENT ON COLUMN supply.document_references.notice_kind IS 'notice.kind';

COMMENT ON COLUMN supply.document_references.notice_published_on IS 'Partial ISO notice date';

COMMENT ON COLUMN supply.document_references.notice_effective_on IS 'Partial ISO effective date';

COMMENT ON COLUMN supply.document_references.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.document_references.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

CREATE INDEX leadtime_observations_offer_idx ON supply.leadtime_observations USING btree (offer_kn_id, observed_at);

COMMENT ON TABLE supply.leadtime_observations IS 'Factory lead times of an offer: a time series.';

COMMENT ON COLUMN supply.leadtime_observations.leadtime_id IS 'Key derived from the lead time and its source version';

COMMENT ON COLUMN supply.leadtime_observations.offer_kn_id IS 'Supplier offer KN ID';

COMMENT ON COLUMN supply.leadtime_observations.factory_days IS 'Factory lead time in days';

COMMENT ON COLUMN supply.leadtime_observations.observed_at IS 'UTC time the lead time was observed';

COMMENT ON COLUMN supply.leadtime_observations.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.leadtime_observations.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.leadtime_observations.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.leadtime_observations.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.leadtime_observations.recorded_at IS 'UTC knowledge time KN recorded the row';

CREATE INDEX lifecycle_declarations_subject_idx ON supply.lifecycle_declarations USING btree (subject_kn_id, observed_at);

COMMENT ON TABLE supply.lifecycle_declarations IS 'Declared lifecycle statuses: cited claims, separate from identity lifecycle.';

COMMENT ON COLUMN supply.lifecycle_declarations.declaration_id IS 'Key derived from the declaration and its source version';

COMMENT ON COLUMN supply.lifecycle_declarations.subject_kn_id IS 'Manufacturer part or orderable variant KN ID';

COMMENT ON COLUMN supply.lifecycle_declarations.status IS 'Cited claim of the declaring source; separate from identity lifecycle. Research, announced and sampling come from the attribute dictionary.';

COMMENT ON COLUMN supply.lifecycle_declarations.effective_date IS 'Partial ISO date the status takes effect';

COMMENT ON COLUMN supply.lifecycle_declarations.last_time_buy_date IS 'Partial ISO last-time-buy date';

COMMENT ON COLUMN supply.lifecycle_declarations.last_ship_date IS 'Partial ISO last-ship date';

COMMENT ON COLUMN supply.lifecycle_declarations.longevity_end_date IS 'Partial ISO end of the longevity commitment';

COMMENT ON COLUMN supply.lifecycle_declarations.notice_kn_id IS 'Change or discontinuation notice document KN ID';

COMMENT ON COLUMN supply.lifecycle_declarations.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.lifecycle_declarations.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.lifecycle_declarations.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.lifecycle_declarations.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.lifecycle_declarations.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.lifecycle_declarations.recorded_at IS 'UTC knowledge time KN recorded the row';

CREATE UNIQUE INDEX manufacturer_parts_identity_idx ON supply.manufacturer_parts USING btree (manufacturer_kn_id, mpn_normalized);

CREATE INDEX manufacturer_parts_mpn_idx ON supply.manufacturer_parts USING btree (mpn_normalized);

COMMENT ON TABLE supply.manufacturer_parts IS 'Manufacturer parts: a legal manufacturer plus an exact MPN.';

COMMENT ON COLUMN supply.manufacturer_parts.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN supply.manufacturer_parts.manufacturer_kn_id IS 'Legal manufacturer organization.';

COMMENT ON COLUMN supply.manufacturer_parts.mpn IS 'Exact MPN as published.';

COMMENT ON COLUMN supply.manufacturer_parts.mpn_normalized IS 'mpn-v1 normalization; derived, never published by a channel.';

COMMENT ON COLUMN supply.manufacturer_parts.model_kn_id IS 'Product model that the manufacturer part orders.';

COMMENT ON COLUMN supply.manufacturer_parts.series IS 'part.series';

COMMENT ON COLUMN supply.manufacturer_parts.revision IS 'part.revision';

COMMENT ON COLUMN supply.manufacturer_parts.package_code IS 'part.package_code';

COMMENT ON COLUMN supply.manufacturer_parts.packaging_suffix IS 'Suffix seen on an MPN; identity profile hint, resolved to a variant.';

COMMENT ON COLUMN supply.manufacturer_parts.gtin IS 'part.gtin';

COMMENT ON COLUMN supply.manufacturer_parts.description_short IS 'part.description_short';

COMMENT ON COLUMN supply.manufacturer_parts.description_long IS 'part.description_long';

COMMENT ON COLUMN supply.manufacturer_parts.description_language IS 'BCP 47 tag of the description as delivered.';

COMMENT ON COLUMN supply.manufacturer_parts.keywords IS 'part.keywords';

COMMENT ON COLUMN supply.manufacturer_parts.vendor_updated_at IS 'part.vendor_updated_at';

COMMENT ON COLUMN supply.manufacturer_parts.package_type IS 'physical.package_type';

COMMENT ON COLUMN supply.manufacturer_parts.pin_count IS 'physical.pin_count';

COMMENT ON COLUMN supply.manufacturer_parts.length IS 'physical.length';

COMMENT ON COLUMN supply.manufacturer_parts.width IS 'physical.width';

COMMENT ON COLUMN supply.manufacturer_parts.height IS 'physical.height';

COMMENT ON COLUMN supply.manufacturer_parts.weight IS 'physical.weight';

COMMENT ON COLUMN supply.manufacturer_parts.msl IS 'IPC/JEDEC J-STD-020 level.';

COMMENT ON COLUMN supply.manufacturer_parts.peak_reflow_temp IS 'physical.peak_reflow_temp';

COMMENT ON COLUMN supply.manufacturer_parts.peak_reflow_time IS 'physical.peak_reflow_time';

COMMENT ON COLUMN supply.manufacturer_parts.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.manufacturer_parts.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

CREATE INDEX media_references_subject_idx ON supply.media_references USING btree (subject_kn_id);

COMMENT ON TABLE supply.media_references IS 'Product images and diagrams as link-and-hash references.';

COMMENT ON COLUMN supply.media_references.media_id IS 'Key derived from the media reference and its source version';

COMMENT ON COLUMN supply.media_references.subject_kn_id IS 'KN ID of the object the media shows';

COMMENT ON COLUMN supply.media_references.kind IS 'media.kind';

COMMENT ON COLUMN supply.media_references.uri IS 'media.uri';

COMMENT ON COLUMN supply.media_references.sha256 IS 'media.sha256';

COMMENT ON COLUMN supply.media_references.credit IS 'Credit text and link that a licence requires to be shown.';

COMMENT ON COLUMN supply.media_references.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.media_references.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.media_references.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.media_references.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.media_references.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.media_references.recorded_at IS 'UTC knowledge time KN recorded the row';

CREATE INDEX orderable_variants_part_idx ON supply.orderable_variants USING btree (part_kn_id);

COMMENT ON TABLE supply.orderable_variants IS 'Orderable variants: one packaging or ordering suffix of a manufacturer part.';

COMMENT ON COLUMN supply.orderable_variants.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN supply.orderable_variants.part_kn_id IS 'variant.part';

COMMENT ON COLUMN supply.orderable_variants.ordering_suffix IS 'variant.ordering_suffix';

COMMENT ON COLUMN supply.orderable_variants.manufacturer_code IS 'Manufacturer item number of an orderable variant, such as an NXP 12NC or a Bosch sales part number.';

COMMENT ON COLUMN supply.orderable_variants.gtin IS 'variant.gtin';

COMMENT ON COLUMN supply.orderable_variants.packaging IS 'Manufacturer packaging type such as tape and reel or tray.';

COMMENT ON COLUMN supply.orderable_variants.standard_pack_quantity IS 'variant.standard_pack_quantity';

COMMENT ON COLUMN supply.orderable_variants.minimum_order_quantity IS 'variant.minimum_order_quantity';

COMMENT ON COLUMN supply.orderable_variants.order_multiple IS 'variant.order_multiple';

COMMENT ON COLUMN supply.orderable_variants.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.orderable_variants.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

COMMENT ON TABLE supply.organization_aliases IS 'Other published names of an organization; never an identity key.';

COMMENT ON COLUMN supply.organization_aliases.kn_id IS 'Organization KN ID';

COMMENT ON COLUMN supply.organization_aliases.alias IS 'Alternative spelling or channel-native display name.';

COMMENT ON COLUMN supply.organization_aliases.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.organization_aliases.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

COMMENT ON TABLE supply.organization_brands IS 'Brands an organization owns; a brand is never a legal manufacturer.';

COMMENT ON COLUMN supply.organization_brands.kn_id IS 'Brand owner KN ID';

COMMENT ON COLUMN supply.organization_brands.brand IS 'Brand owned by the organization; a brand is never a legal manufacturer.';

COMMENT ON COLUMN supply.organization_brands.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.organization_brands.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

CREATE INDEX organization_control_subject_idx ON supply.organization_control USING btree (subject_kn_id);

COMMENT ON TABLE supply.organization_control IS 'Cited parent or control relations between organizations; never inferred from names.';

COMMENT ON COLUMN supply.organization_control.control_id IS 'Key derived from the relation content and its source version';

COMMENT ON COLUMN supply.organization_control.subject_kn_id IS 'Controlled organization KN ID';

COMMENT ON COLUMN supply.organization_control.parent_kn_id IS 'Parent or controlling organization with control type and as-of date.';

COMMENT ON COLUMN supply.organization_control.control_type IS 'Kind of control the source declares';

COMMENT ON COLUMN supply.organization_control.as_of IS 'Partial ISO date the control was stated for';

COMMENT ON COLUMN supply.organization_control.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.organization_control.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.organization_control.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.organization_control.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.organization_control.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.organization_control.recorded_at IS 'UTC knowledge time KN recorded the row';

COMMENT ON TABLE supply.organization_roles IS 'Selected supply roles of an organization.';

COMMENT ON COLUMN supply.organization_roles.kn_id IS 'Organization KN ID';

COMMENT ON COLUMN supply.organization_roles.role IS 'organization.role';

COMMENT ON COLUMN supply.organization_roles.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.organization_roles.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

COMMENT ON TABLE supply.organization_tax_ids IS 'Tax or VAT identifiers of an organization, each per jurisdiction.';

COMMENT ON COLUMN supply.organization_tax_ids.kn_id IS 'Organization KN ID';

COMMENT ON COLUMN supply.organization_tax_ids.jurisdiction IS 'ISO 3166-1 alpha-2 code or EU of the issuing jurisdiction';

COMMENT ON COLUMN supply.organization_tax_ids.tax_id IS 'organization.tax_id';

COMMENT ON COLUMN supply.organization_tax_ids.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.organization_tax_ids.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

CREATE INDEX organizations_domain_idx ON supply.organizations USING btree (domain);

CREATE INDEX organizations_lei_idx ON supply.organizations USING btree (lei);

COMMENT ON TABLE supply.organizations IS 'Organizations in any supply role, as selected from claims.';

COMMENT ON COLUMN supply.organizations.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN supply.organizations.name IS 'Legal name as registered.';

COMMENT ON COLUMN supply.organizations.lei IS 'organization.lei';

COMMENT ON COLUMN supply.organizations.website IS 'organization.website';

COMMENT ON COLUMN supply.organizations.domain IS 'Registrable domain derived from the website; identity profile key.';

COMMENT ON COLUMN supply.organizations.country IS 'Legal seat; never a production origin.';

COMMENT ON COLUMN supply.organizations.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.organizations.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

CREATE INDEX parameter_observations_subject_idx ON supply.parameter_observations USING btree (subject_kn_id, field_id);

COMMENT ON TABLE supply.parameter_observations IS 'Technical parameters keyed by the attribute dictionary, with unit and condition set.';

COMMENT ON COLUMN supply.parameter_observations.observation_id IS 'Key derived from the observation and its source version';

COMMENT ON COLUMN supply.parameter_observations.subject_kn_id IS 'Manufacturer part, orderable variant or product model KN ID';

COMMENT ON COLUMN supply.parameter_observations.field_id IS 'Attribute dictionary parameter ID';

COMMENT ON COLUMN supply.parameter_observations.native_name IS 'Channel-native attribute label, kept for crosswalk review.';

COMMENT ON COLUMN supply.parameter_observations.native_code IS 'parameter.native_code';

COMMENT ON COLUMN supply.parameter_observations.raw_value IS 'Value text exactly as published.';

COMMENT ON COLUMN supply.parameter_observations.unit IS 'Unit symbol exactly as published.';

COMMENT ON COLUMN supply.parameter_observations.value_min IS 'Expressed in parameter.normalized_unit.';

COMMENT ON COLUMN supply.parameter_observations.value_typ IS 'Expressed in parameter.normalized_unit.';

COMMENT ON COLUMN supply.parameter_observations.value_max IS 'Expressed in parameter.normalized_unit.';

COMMENT ON COLUMN supply.parameter_observations.normalized_unit IS 'Registry unit of min, typ and max after conversion.';

COMMENT ON COLUMN supply.parameter_observations.conversion_rule IS 'parameter.conversion_rule';

COMMENT ON COLUMN supply.parameter_observations.value_text IS 'Normalized token, canonical JSON list, or canonical JSON curve points for non-numeric value types.';

COMMENT ON COLUMN supply.parameter_observations.qualifier IS 'parameter.qualifier';

COMMENT ON COLUMN supply.parameter_observations.conditions_json IS 'Canonical JSON condition set keyed by the dictionary row''s condition names; {} when none.';

COMMENT ON COLUMN supply.parameter_observations.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.parameter_observations.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.parameter_observations.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.parameter_observations.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.parameter_observations.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.parameter_observations.recorded_at IS 'UTC knowledge time KN recorded the row';

COMMENT ON TABLE supply.part_aliases IS 'Other published names of a manufacturer part; never an identity key.';

COMMENT ON COLUMN supply.part_aliases.kn_id IS 'Manufacturer part KN ID';

COMMENT ON COLUMN supply.part_aliases.alias IS 'Other published names of the same part; never an identity key.';

COMMENT ON COLUMN supply.part_aliases.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.part_aliases.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

CREATE INDEX price_observations_offer_idx ON supply.price_observations USING btree (offer_kn_id, observed_at);

COMMENT ON TABLE supply.price_observations IS 'Price breaks of an offer: a time series that never overwrites itself.';

COMMENT ON COLUMN supply.price_observations.price_id IS 'Key derived from the price break and its source version';

COMMENT ON COLUMN supply.price_observations.offer_kn_id IS 'Supplier offer KN ID';

COMMENT ON COLUMN supply.price_observations.quantity IS 'Break quantity, at least one';

COMMENT ON COLUMN supply.price_observations.unit_price IS 'Exact unit price at the break quantity';

COMMENT ON COLUMN supply.price_observations.currency IS 'ISO 4217 currency code';

COMMENT ON COLUMN supply.price_observations.customer_class IS 'price.customer_class';

COMMENT ON COLUMN supply.price_observations.tax_basis IS 'Duties, tariffs and taxes included or excluded.';

COMMENT ON COLUMN supply.price_observations.observed_at IS 'UTC time the price was observed';

COMMENT ON COLUMN supply.price_observations.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.price_observations.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.price_observations.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.price_observations.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.price_observations.recorded_at IS 'UTC knowledge time KN recorded the row';

COMMENT ON TABLE supply.product_families IS 'Product families a manufacturer names.';

COMMENT ON COLUMN supply.product_families.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN supply.product_families.manufacturer_kn_id IS 'Manufacturer organization that names the family.';

COMMENT ON COLUMN supply.product_families.name IS 'family.name';

COMMENT ON COLUMN supply.product_families.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.product_families.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

COMMENT ON TABLE supply.product_models IS 'Product models: the design that one or more manufacturer parts order.';

COMMENT ON COLUMN supply.product_models.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN supply.product_models.manufacturer_kn_id IS 'model.manufacturer';

COMMENT ON COLUMN supply.product_models.family_kn_id IS 'model.family';

COMMENT ON COLUMN supply.product_models.name IS 'model.name';

COMMENT ON COLUMN supply.product_models.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.product_models.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

CREATE INDEX stock_observations_offer_idx ON supply.stock_observations USING btree (offer_kn_id, observed_at);

COMMENT ON TABLE supply.stock_observations IS 'Stock of an offer: a time series labelled stale past its freshness threshold.';

COMMENT ON COLUMN supply.stock_observations.stock_id IS 'Key derived from the stock reading and its source version';

COMMENT ON COLUMN supply.stock_observations.offer_kn_id IS 'Supplier offer KN ID';

COMMENT ON COLUMN supply.stock_observations.kind IS 'stock.kind';

COMMENT ON COLUMN supply.stock_observations.quantity IS 'Units in stock; zero is a stated value';

COMMENT ON COLUMN supply.stock_observations.expected_on IS 'Partial ISO date expected stock arrives';

COMMENT ON COLUMN supply.stock_observations.observed_at IS 'UTC time the stock was observed';

COMMENT ON COLUMN supply.stock_observations.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.stock_observations.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.stock_observations.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.stock_observations.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.stock_observations.recorded_at IS 'UTC knowledge time KN recorded the row';

CREATE INDEX substitute_relations_source_idx ON supply.substitute_relations USING btree (source_part_kn_id);

COMMENT ON TABLE supply.substitute_relations IS 'Typed substitutes with their declaring source; a substitute never merges identities.';

COMMENT ON COLUMN supply.substitute_relations.relation_id IS 'Key derived from the relation and its source version';

COMMENT ON COLUMN supply.substitute_relations.source_part_kn_id IS 'substitute.source_part';

COMMENT ON COLUMN supply.substitute_relations.target_part_kn_id IS 'substitute.target_part';

COMMENT ON COLUMN supply.substitute_relations.declared_by IS 'substitute.declared_by';

COMMENT ON COLUMN supply.substitute_relations.kind IS 'substitute.kind';

COMMENT ON COLUMN supply.substitute_relations.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.substitute_relations.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.substitute_relations.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.substitute_relations.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.substitute_relations.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.substitute_relations.recorded_at IS 'UTC knowledge time KN recorded the row';

CREATE UNIQUE INDEX supplier_offers_sku_idx ON supply.supplier_offers USING btree (supplier_kn_id, sku);

CREATE INDEX supplier_offers_variant_idx ON supply.supplier_offers USING btree (variant_kn_id);

COMMENT ON TABLE supply.supplier_offers IS 'Supplier offers: one supplier SKU for one orderable variant.';

COMMENT ON COLUMN supply.supplier_offers.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN supply.supplier_offers.supplier_kn_id IS 'offer.supplier';

COMMENT ON COLUMN supply.supplier_offers.sku IS 'offer.sku';

COMMENT ON COLUMN supply.supplier_offers.variant_kn_id IS 'offer.variant';

COMMENT ON COLUMN supply.supplier_offers.packaging IS 'offer.packaging';

COMMENT ON COLUMN supply.supplier_offers.pack_quantity IS 'offer.pack_quantity';

COMMENT ON COLUMN supply.supplier_offers.minimum_order_quantity IS 'offer.minimum_order_quantity';

COMMENT ON COLUMN supply.supplier_offers.order_multiple IS 'offer.order_multiple';

COMMENT ON COLUMN supply.supplier_offers.maximum_order_quantity IS 'offer.maximum_order_quantity';

COMMENT ON COLUMN supply.supplier_offers.ship_from_region IS 'offer.ship_from_region';

COMMENT ON COLUMN supply.supplier_offers.authorized IS 'offer.authorized';

COMMENT ON COLUMN supply.supplier_offers.product_uri IS 'offer.product_uri';

COMMENT ON COLUMN supply.supplier_offers.projected_at IS 'UTC knowledge time of the selected facts';

COMMENT ON COLUMN supply.supplier_offers.fact_digest IS 'SHA-256 over the canonical fact versions the row reflects';

CREATE INDEX trade_declarations_subject_idx ON supply.trade_declarations USING btree (subject_kn_id, jurisdiction);

COMMENT ON TABLE supply.trade_declarations IS 'Declared origin and trade classifications, each per jurisdiction and never inferred.';

COMMENT ON COLUMN supply.trade_declarations.declaration_id IS 'Key derived from the declaration and its source version';

COMMENT ON COLUMN supply.trade_declarations.subject_kn_id IS 'Manufacturer part or orderable variant KN ID';

COMMENT ON COLUMN supply.trade_declarations.jurisdiction IS 'ISO 3166-1 alpha-2 code or EU of the jurisdiction';

COMMENT ON COLUMN supply.trade_declarations.country_of_origin IS 'Declared only; never inferred from headquarters or brand.';

COMMENT ON COLUMN supply.trade_declarations.export_classification IS 'ECCN or a national control-list entry.';

COMMENT ON COLUMN supply.trade_declarations.tariff_code IS 'HTS, TARIC, CN HS or another customs code.';

COMMENT ON COLUMN supply.trade_declarations.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.trade_declarations.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.trade_declarations.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.trade_declarations.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.trade_declarations.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.trade_declarations.recorded_at IS 'UTC knowledge time KN recorded the row';

CREATE INDEX vendor_categories_subject_idx ON supply.vendor_categories USING btree (subject_kn_id);

COMMENT ON TABLE supply.vendor_categories IS 'Vendor category labels with native codes; crosswalked to KN schemes, never a KN class.';

COMMENT ON COLUMN supply.vendor_categories.category_id IS 'Key derived from the category and its source version';

COMMENT ON COLUMN supply.vendor_categories.subject_kn_id IS 'Manufacturer part KN ID';

COMMENT ON COLUMN supply.vendor_categories.label IS 'Vendor category label; crosswalked to KN schemes, never a KN class.';

COMMENT ON COLUMN supply.vendor_categories.code IS 'part.vendor_category_code';

COMMENT ON COLUMN supply.vendor_categories.observed_at IS 'UTC time the value was observed';

COMMENT ON COLUMN supply.vendor_categories.source_id IS 'Qualified source catalogue ID';

COMMENT ON COLUMN supply.vendor_categories.source_version_id IS 'Identity source record version that stated the row';

COMMENT ON COLUMN supply.vendor_categories.evidence_id IS 'Evidence record carrying the full provenance';

COMMENT ON COLUMN supply.vendor_categories.assertion_type IS 'How the source asserts the row';

COMMENT ON COLUMN supply.vendor_categories.recorded_at IS 'UTC knowledge time KN recorded the row';
