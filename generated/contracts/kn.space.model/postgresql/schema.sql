CREATE TABLE space.constellation (
	kn_id UUID NOT NULL,
	native_system_id TEXT,
	system_name TEXT,
	lifecycle TEXT,
	orbit_class TEXT,
	parent_program_kn_id UUID,
	planned_count BIGINT,
	authorized_count BIGINT,
	observed_count BIGINT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_constellation PRIMARY KEY (kn_id),
	CONSTRAINT ck_constellation_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_constellation_parent_program_kn_id_key CHECK (parent_program_kn_id IS NULL OR (get_byte(uuid_send(parent_program_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(parent_program_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_constellation_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.constellation_service_tag (
	kn_id UUID NOT NULL,
	service_tag TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_constellation_service_tag PRIMARY KEY (kn_id, service_tag),
	CONSTRAINT ck_constellation_service_tag_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_constellation_service_tag_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.contract_award (
	kn_id UUID NOT NULL,
	title TEXT,
	party_kn_id UUID,
	counterparty_kn_id UUID,
	stated_value NUMERIC(38, 18),
	currency TEXT,
	financial_basis TEXT,
	milestone TEXT,
	status TEXT,
	binding_status TEXT,
	awarded_on TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_contract_award PRIMARY KEY (kn_id),
	CONSTRAINT ck_contract_award_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_contract_award_party_kn_id_key CHECK (party_kn_id IS NULL OR (get_byte(uuid_send(party_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(party_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_contract_award_counterparty_kn_id_key CHECK (counterparty_kn_id IS NULL OR (get_byte(uuid_send(counterparty_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(counterparty_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_contract_award_financial_basis_enum CHECK (financial_basis IN ('credit_facility', 'contract_value', 'list_price', 'subsidy', 'unknown')),
	CONSTRAINT ck_contract_award_binding_status_enum CHECK (binding_status IN ('contract', 'mou', 'loi', 'unknown')),
	CONSTRAINT ck_contract_award_awarded_on_precision CHECK (awarded_on ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_contract_award_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.coverage_observation (
	observation_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	geometry geometry(MultiPolygon,4326),
	country TEXT,
	coverage_kind TEXT NOT NULL,
	availability_status TEXT NOT NULL,
	source_method TEXT NOT NULL,
	precision BIGINT,
	valid_from TIMESTAMP WITH TIME ZONE,
	valid_to TIMESTAMP WITH TIME ZONE,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_coverage_observation PRIMARY KEY (observation_id),
	CONSTRAINT ck_coverage_observation_observation_id_key CHECK ((get_byte(uuid_send(observation_id), 8) & 192 = 128 AND get_byte(uuid_send(observation_id), 6) >> 4 = 8 AND (get_byte(uuid_send(observation_id), 0) << 4) | (get_byte(uuid_send(observation_id), 1) >> 4) IN (614)) IS true),
	CONSTRAINT ck_coverage_observation_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_coverage_observation_geometry_geometry CHECK (ST_IsValid(geometry)),
	CONSTRAINT ck_coverage_observation_coverage_kind_enum CHECK (coverage_kind IN ('provider_declared_geometric', 'provider_declared_commercial', 'regulatory_authorization', 'derived_model', 'unknown')),
	CONSTRAINT ck_coverage_observation_availability_status_enum CHECK (availability_status IN ('available', 'restricted', 'planned', 'waitlist', 'unavailable', 'unknown')),
	CONSTRAINT ck_coverage_observation_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_coverage_observation_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_coverage_observation_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_coverage_observation_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_coverage_observation_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.delivery_path_segment (
	segment_id UUID NOT NULL,
	path_id TEXT NOT NULL,
	ordinal BIGINT NOT NULL,
	from_role TEXT NOT NULL,
	to_role TEXT NOT NULL,
	direction TEXT NOT NULL,
	protocol TEXT,
	acknowledged BOOLEAN,
	delay_s NUMERIC(38, 18),
	gap BOOLEAN NOT NULL,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_delivery_path_segment PRIMARY KEY (segment_id),
	CONSTRAINT ck_delivery_path_segment_segment_id_key CHECK ((get_byte(uuid_send(segment_id), 8) & 192 = 128 AND get_byte(uuid_send(segment_id), 6) >> 4 = 8 AND (get_byte(uuid_send(segment_id), 0) << 4) | (get_byte(uuid_send(segment_id), 1) >> 4) IN (615)) IS true),
	CONSTRAINT ck_delivery_path_segment_from_role_enum CHECK (from_role IN ('device', 'access_link', 'satellite_payload', 'onboard_store', 'inter_satellite_link', 'gateway', 'network', 'destination')),
	CONSTRAINT ck_delivery_path_segment_to_role_enum CHECK (to_role IN ('device', 'access_link', 'satellite_payload', 'onboard_store', 'inter_satellite_link', 'gateway', 'network', 'destination')),
	CONSTRAINT ck_delivery_path_segment_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_delivery_path_segment_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_delivery_path_segment_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_delivery_path_segment_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_delivery_path_segment_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.facility (
	kn_id UUID NOT NULL,
	facility_class TEXT,
	organization_kn_id UUID,
	country TEXT,
	geometry geometry(Point,4326),
	geometry_precision BIGINT,
	geometry_source TEXT,
	lifecycle TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_facility PRIMARY KEY (kn_id),
	CONSTRAINT ck_facility_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_facility_organization_kn_id_key CHECK (organization_kn_id IS NULL OR (get_byte(uuid_send(organization_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(organization_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_facility_geometry_geometry CHECK (ST_IsValid(geometry)),
	CONSTRAINT ck_facility_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.launch_event (
	kn_id UUID NOT NULL,
	native_event_id TEXT,
	vehicle_kn_id UUID,
	provider_kn_id UUID,
	site_kn_id UUID,
	scheduled_time TIMESTAMP WITH TIME ZONE,
	scheduled_precision TEXT,
	actual_time TIMESTAMP WITH TIME ZONE,
	actual_precision TEXT,
	result TEXT,
	mission_name TEXT,
	last_observed TIMESTAMP WITH TIME ZONE,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_launch_event PRIMARY KEY (kn_id),
	CONSTRAINT ck_launch_event_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_event_vehicle_kn_id_key CHECK (vehicle_kn_id IS NULL OR (get_byte(uuid_send(vehicle_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(vehicle_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_event_provider_kn_id_key CHECK (provider_kn_id IS NULL OR (get_byte(uuid_send(provider_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(provider_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_event_site_kn_id_key CHECK (site_kn_id IS NULL OR (get_byte(uuid_send(site_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(site_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_event_result_enum CHECK (result IN ('success', 'failure', 'partial', 'unknown')),
	CONSTRAINT ck_launch_event_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true),
	CONSTRAINT ck_launch_event_scheduled_pair_presence CHECK (num_nonnulls(scheduled_time, scheduled_precision) IN (0, 2)),
	CONSTRAINT ck_launch_event_actual_pair_presence CHECK (num_nonnulls(actual_time, actual_precision) IN (0, 2))
);

CREATE TABLE space.launch_payload (
	payload_id UUID NOT NULL,
	event_kn_id UUID NOT NULL,
	spacecraft_kn_id UUID,
	manifest_entry TEXT,
	relationship_status TEXT NOT NULL,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_launch_payload PRIMARY KEY (payload_id),
	CONSTRAINT ck_launch_payload_payload_id_key CHECK ((get_byte(uuid_send(payload_id), 8) & 192 = 128 AND get_byte(uuid_send(payload_id), 6) >> 4 = 8 AND (get_byte(uuid_send(payload_id), 0) << 4) | (get_byte(uuid_send(payload_id), 1) >> 4) IN (609)) IS true),
	CONSTRAINT ck_launch_payload_event_kn_id_key CHECK ((get_byte(uuid_send(event_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(event_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_payload_spacecraft_kn_id_key CHECK (spacecraft_kn_id IS NULL OR (get_byte(uuid_send(spacecraft_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(spacecraft_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_payload_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_launch_payload_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_launch_payload_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_launch_payload_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_launch_payload_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported')),
	CONSTRAINT ck_launch_payload_payload_identity_presence CHECK (num_nonnulls(spacecraft_kn_id, manifest_entry) = 1)
);

CREATE TABLE space.launch_performance (
	observation_id UUID NOT NULL,
	vehicle_kn_id UUID NOT NULL,
	target_orbit_class TEXT NOT NULL,
	altitude_m NUMERIC(38, 18),
	perigee_m NUMERIC(38, 18),
	apogee_m NUMERIC(38, 18),
	inclination_deg NUMERIC(38, 18),
	payload_capacity_kg NUMERIC(38, 18),
	recovery_mode TEXT,
	conditions TEXT,
	documented_price NUMERIC(38, 18),
	currency TEXT,
	qualifier TEXT,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_launch_performance PRIMARY KEY (observation_id),
	CONSTRAINT ck_launch_performance_observation_id_key CHECK ((get_byte(uuid_send(observation_id), 8) & 192 = 128 AND get_byte(uuid_send(observation_id), 6) >> 4 = 8 AND (get_byte(uuid_send(observation_id), 0) << 4) | (get_byte(uuid_send(observation_id), 1) >> 4) IN (608)) IS true),
	CONSTRAINT ck_launch_performance_vehicle_kn_id_key CHECK ((get_byte(uuid_send(vehicle_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(vehicle_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_performance_qualifier_enum CHECK (qualifier IN ('exact', 'approx', 'upper_bound', 'lower_bound', 'range', 'min', 'typical', 'max', 'nominal', 'unknown')),
	CONSTRAINT ck_launch_performance_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_launch_performance_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_launch_performance_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_launch_performance_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_launch_performance_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.launch_vehicle (
	kn_id UUID NOT NULL,
	family TEXT,
	variant TEXT,
	manufacturer_kn_id UUID,
	provider_kn_id UUID,
	status TEXT,
	stages BIGINT,
	reuse_capability TEXT,
	length_m NUMERIC(38, 18),
	diameter_m NUMERIC(38, 18),
	launch_mass_kg NUMERIC(38, 18),
	fairing_diameter_m NUMERIC(38, 18),
	fairing_height_m NUMERIC(38, 18),
	first_launch TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_launch_vehicle PRIMARY KEY (kn_id),
	CONSTRAINT ck_launch_vehicle_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_vehicle_manufacturer_kn_id_key CHECK (manufacturer_kn_id IS NULL OR (get_byte(uuid_send(manufacturer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(manufacturer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_vehicle_provider_kn_id_key CHECK (provider_kn_id IS NULL OR (get_byte(uuid_send(provider_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(provider_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_launch_vehicle_first_launch_precision CHECK (first_launch ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_launch_vehicle_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.maturity_assessment (
	assessment_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	configuration TEXT NOT NULL,
	stage TEXT NOT NULL,
	basis TEXT NOT NULL,
	assessed_on TEXT NOT NULL,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_maturity_assessment PRIMARY KEY (assessment_id),
	CONSTRAINT ck_maturity_assessment_assessment_id_key CHECK ((get_byte(uuid_send(assessment_id), 8) & 192 = 128 AND get_byte(uuid_send(assessment_id), 6) >> 4 = 8 AND (get_byte(uuid_send(assessment_id), 0) << 4) | (get_byte(uuid_send(assessment_id), 1) >> 4) IN (616)) IS true),
	CONSTRAINT ck_maturity_assessment_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_maturity_assessment_stage_enum CHECK (stage IN ('simulation', 'bench', 'field', 'orbital_demonstration', 'repeat_operation')),
	CONSTRAINT ck_maturity_assessment_basis_enum CHECK (basis IN ('current', 'historical_peak')),
	CONSTRAINT ck_maturity_assessment_assessed_on_precision CHECK (assessed_on ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_maturity_assessment_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_maturity_assessment_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_maturity_assessment_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_maturity_assessment_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_maturity_assessment_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.orbital_element_set (
	element_set_id UUID NOT NULL,
	catalog_id TEXT NOT NULL,
	spacecraft_kn_id UUID,
	epoch TIMESTAMP WITH TIME ZONE NOT NULL,
	received_at TIMESTAMP WITH TIME ZONE NOT NULL,
	mean_motion NUMERIC(38, 18),
	eccentricity NUMERIC(38, 18),
	inclination_deg NUMERIC(38, 18),
	raan_deg NUMERIC(38, 18),
	arg_perigee_deg NUMERIC(38, 18),
	mean_anomaly_deg NUMERIC(38, 18),
	frame TEXT NOT NULL,
	time_system TEXT NOT NULL,
	theory TEXT NOT NULL,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_orbital_element_set PRIMARY KEY (element_set_id),
	CONSTRAINT ck_orbital_element_set_element_set_id_key CHECK ((get_byte(uuid_send(element_set_id), 8) & 192 = 128 AND get_byte(uuid_send(element_set_id), 6) >> 4 = 8 AND (get_byte(uuid_send(element_set_id), 0) << 4) | (get_byte(uuid_send(element_set_id), 1) >> 4) IN (611)) IS true),
	CONSTRAINT ck_orbital_element_set_spacecraft_kn_id_key CHECK (spacecraft_kn_id IS NULL OR (get_byte(uuid_send(spacecraft_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(spacecraft_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_orbital_element_set_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_orbital_element_set_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_orbital_element_set_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_orbital_element_set_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_orbital_element_set_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.orbital_shell (
	shell_id UUID NOT NULL,
	constellation_kn_id UUID NOT NULL,
	native_shell_id TEXT NOT NULL,
	altitude_m NUMERIC(38, 18),
	inclination_deg NUMERIC(38, 18),
	planned_planes BIGINT,
	spacecraft_per_plane BIGINT,
	basis TEXT NOT NULL,
	valid_from TIMESTAMP WITH TIME ZONE,
	valid_to TIMESTAMP WITH TIME ZONE,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_orbital_shell PRIMARY KEY (shell_id),
	CONSTRAINT ck_orbital_shell_shell_id_key CHECK ((get_byte(uuid_send(shell_id), 8) & 192 = 128 AND get_byte(uuid_send(shell_id), 6) >> 4 = 8 AND (get_byte(uuid_send(shell_id), 0) << 4) | (get_byte(uuid_send(shell_id), 1) >> 4) IN (610)) IS true),
	CONSTRAINT ck_orbital_shell_constellation_kn_id_key CHECK ((get_byte(uuid_send(constellation_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(constellation_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_orbital_shell_basis_enum CHECK (basis IN ('regulatory', 'deployed', 'unknown')),
	CONSTRAINT ck_orbital_shell_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_orbital_shell_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_orbital_shell_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_orbital_shell_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_orbital_shell_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.organization (
	kn_id UUID NOT NULL,
	legal_name TEXT,
	jurisdiction TEXT,
	legal_id_scheme TEXT,
	legal_id_value TEXT,
	website TEXT,
	lifecycle TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_organization PRIMARY KEY (kn_id),
	CONSTRAINT ck_organization_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.organization_alias (
	kn_id UUID NOT NULL,
	alias TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_organization_alias PRIMARY KEY (kn_id, alias),
	CONSTRAINT ck_organization_alias_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_alias_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.organization_role (
	kn_id UUID NOT NULL,
	role TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_organization_role PRIMARY KEY (kn_id, role),
	CONSTRAINT ck_organization_role_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_organization_role_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.program (
	kn_id UUID NOT NULL,
	native_program_id TEXT,
	name TEXT,
	lifecycle TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_program PRIMARY KEY (kn_id),
	CONSTRAINT ck_program_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_program_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.regulatory_record (
	kn_id UUID NOT NULL,
	administration TEXT,
	filing_id TEXT,
	holder_kn_id UUID,
	network TEXT,
	category TEXT,
	status TEXT,
	recorded_on TEXT,
	jurisdiction TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_regulatory_record PRIMARY KEY (kn_id),
	CONSTRAINT ck_regulatory_record_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_regulatory_record_holder_kn_id_key CHECK (holder_kn_id IS NULL OR (get_byte(uuid_send(holder_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(holder_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_regulatory_record_recorded_on_precision CHECK (recorded_on ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_regulatory_record_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.service (
	kn_id UUID NOT NULL,
	provider_kn_id UUID,
	service_type TEXT,
	customer_class TEXT,
	mobility_class TEXT,
	named_offer TEXT,
	lifecycle TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_service PRIMARY KEY (kn_id),
	CONSTRAINT ck_service_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_service_provider_kn_id_key CHECK (provider_kn_id IS NULL OR (get_byte(uuid_send(provider_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(provider_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_service_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.service_constellation (
	kn_id UUID NOT NULL,
	constellation_kn_id UUID NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_service_constellation PRIMARY KEY (kn_id, constellation_kn_id),
	CONSTRAINT ck_service_constellation_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_service_constellation_constellation_kn_id_key CHECK ((get_byte(uuid_send(constellation_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(constellation_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_service_constellation_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.service_metric (
	metric_id UUID NOT NULL,
	subject_kn_id UUID NOT NULL,
	metric TEXT NOT NULL,
	value_min NUMERIC(38, 18),
	value_typical NUMERIC(38, 18),
	value_max NUMERIC(38, 18),
	unit TEXT,
	qualifier TEXT,
	conditions TEXT,
	geography TEXT,
	valid_from TIMESTAMP WITH TIME ZONE,
	valid_to TIMESTAMP WITH TIME ZONE,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_service_metric PRIMARY KEY (metric_id),
	CONSTRAINT ck_service_metric_metric_id_key CHECK ((get_byte(uuid_send(metric_id), 8) & 192 = 128 AND get_byte(uuid_send(metric_id), 6) >> 4 = 8 AND (get_byte(uuid_send(metric_id), 0) << 4) | (get_byte(uuid_send(metric_id), 1) >> 4) IN (613)) IS true),
	CONSTRAINT ck_service_metric_subject_kn_id_key CHECK ((get_byte(uuid_send(subject_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(subject_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_service_metric_qualifier_enum CHECK (qualifier IN ('exact', 'approx', 'upper_bound', 'lower_bound', 'range', 'min', 'typical', 'max', 'nominal', 'unknown')),
	CONSTRAINT ck_service_metric_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_service_metric_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_service_metric_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_service_metric_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_service_metric_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.space_weather_alert (
	alert_id UUID NOT NULL,
	product TEXT NOT NULL,
	message_id TEXT NOT NULL,
	message_type TEXT NOT NULL,
	scale_level TEXT,
	issue_time TIMESTAMP WITH TIME ZONE NOT NULL,
	valid_from TIMESTAMP WITH TIME ZONE,
	valid_to TIMESTAMP WITH TIME ZONE,
	message_text TEXT,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_space_weather_alert PRIMARY KEY (alert_id),
	CONSTRAINT ck_space_weather_alert_alert_id_key CHECK ((get_byte(uuid_send(alert_id), 8) & 192 = 128 AND get_byte(uuid_send(alert_id), 6) >> 4 = 8 AND (get_byte(uuid_send(alert_id), 0) << 4) | (get_byte(uuid_send(alert_id), 1) >> 4) IN (619)) IS true),
	CONSTRAINT ck_space_weather_alert_message_type_enum CHECK (message_type IN ('watch', 'warning', 'alert', 'summary')),
	CONSTRAINT ck_space_weather_alert_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_space_weather_alert_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_space_weather_alert_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_space_weather_alert_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_space_weather_alert_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.space_weather_observation (
	observation_id UUID NOT NULL,
	product TEXT NOT NULL,
	index_or_scale TEXT NOT NULL,
	value_or_level TEXT NOT NULL,
	kind TEXT NOT NULL,
	issue_time TIMESTAMP WITH TIME ZONE NOT NULL,
	valid_from TIMESTAMP WITH TIME ZONE NOT NULL,
	valid_to TIMESTAMP WITH TIME ZONE,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_space_weather_observation PRIMARY KEY (observation_id),
	CONSTRAINT ck_space_weather_observation_observation_id_key CHECK ((get_byte(uuid_send(observation_id), 8) & 192 = 128 AND get_byte(uuid_send(observation_id), 6) >> 4 = 8 AND (get_byte(uuid_send(observation_id), 0) << 4) | (get_byte(uuid_send(observation_id), 1) >> 4) IN (618)) IS true),
	CONSTRAINT ck_space_weather_observation_kind_enum CHECK (kind IN ('observed', 'forecast')),
	CONSTRAINT ck_space_weather_observation_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_space_weather_observation_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_space_weather_observation_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_space_weather_observation_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_space_weather_observation_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

CREATE TABLE space.spacecraft (
	kn_id UUID NOT NULL,
	model_kn_id UUID,
	norad_id TEXT,
	cospar_id TEXT,
	launch_event_kn_id UUID,
	catalog_status TEXT,
	operational_status TEXT,
	lifecycle TEXT,
	commissioning_date TEXT,
	decay_date TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_spacecraft PRIMARY KEY (kn_id),
	CONSTRAINT ck_spacecraft_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_spacecraft_model_kn_id_key CHECK (model_kn_id IS NULL OR (get_byte(uuid_send(model_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(model_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_spacecraft_launch_event_kn_id_key CHECK (launch_event_kn_id IS NULL OR (get_byte(uuid_send(launch_event_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(launch_event_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_spacecraft_catalog_status_enum CHECK (catalog_status IN ('cataloged', 'uncataloged', 'unknown')),
	CONSTRAINT ck_spacecraft_operational_status_enum CHECK (operational_status IN ('operational', 'not_operational', 'unknown')),
	CONSTRAINT ck_spacecraft_commissioning_date_precision CHECK (commissioning_date ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_spacecraft_decay_date_precision CHECK (decay_date ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_spacecraft_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.spacecraft_identifier (
	kn_id UUID NOT NULL,
	scheme TEXT NOT NULL,
	value TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_spacecraft_identifier PRIMARY KEY (kn_id, scheme, value),
	CONSTRAINT ck_spacecraft_identifier_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_spacecraft_identifier_scheme_enum CHECK (scheme IN ('cospar', 'norad', 'manufacturer')),
	CONSTRAINT ck_spacecraft_identifier_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.spacecraft_model (
	kn_id UUID NOT NULL,
	name TEXT,
	manufacturer_kn_id UUID,
	platform TEXT,
	dry_mass_kg NUMERIC(38, 18),
	launch_mass_kg NUMERIC(38, 18),
	dimensions TEXT,
	design_life_s NUMERIC(38, 18),
	payload_type TEXT,
	throughput_basis TEXT,
	propulsion_type TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_spacecraft_model PRIMARY KEY (kn_id),
	CONSTRAINT ck_spacecraft_model_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_spacecraft_model_manufacturer_kn_id_key CHECK (manufacturer_kn_id IS NULL OR (get_byte(uuid_send(manufacturer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(manufacturer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_spacecraft_model_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.spacecraft_model_band (
	kn_id UUID NOT NULL,
	rf_band TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_spacecraft_model_band PRIMARY KEY (kn_id, rf_band),
	CONSTRAINT ck_spacecraft_model_band_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_spacecraft_model_band_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.system_band_assignment (
	assignment_id UUID NOT NULL,
	system_kn_id UUID NOT NULL,
	frequency_low_hz NUMERIC(38, 18),
	frequency_high_hz NUMERIC(38, 18),
	band_concept TEXT,
	medium TEXT NOT NULL,
	role TEXT NOT NULL,
	use_qualifier TEXT,
	status TEXT NOT NULL,
	basis TEXT NOT NULL,
	valid_from TIMESTAMP WITH TIME ZONE,
	valid_to TIMESTAMP WITH TIME ZONE,
	ieee_band TEXT NOT NULL,
	ieee_band_method TEXT NOT NULL,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_system_band_assignment PRIMARY KEY (assignment_id),
	CONSTRAINT ck_system_band_assignment_assignment_id_key CHECK ((get_byte(uuid_send(assignment_id), 8) & 192 = 128 AND get_byte(uuid_send(assignment_id), 6) >> 4 = 8 AND (get_byte(uuid_send(assignment_id), 0) << 4) | (get_byte(uuid_send(assignment_id), 1) >> 4) IN (620)) IS true),
	CONSTRAINT ck_system_band_assignment_system_kn_id_key CHECK ((get_byte(uuid_send(system_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(system_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_system_band_assignment_medium_enum CHECK (medium IN ('radio', 'optical')),
	CONSTRAINT ck_system_band_assignment_role_enum CHECK (role IN ('user_terminal', 'gateway', 'direct_to_device', 'telemetry_tracking_command', 'inter_satellite_link', 'positioning_navigation_timing')),
	CONSTRAINT ck_system_band_assignment_status_enum CHECK (status IN ('used', 'planned', 'unconfirmed')),
	CONSTRAINT ck_system_band_assignment_ieee_band_enum CHECK (ieee_band IN ('HF', 'VHF', 'UHF', 'L', 'S', 'C', 'X', 'Ku', 'K', 'Ka', 'V', 'W', 'optical', 'unknown')),
	CONSTRAINT ck_system_band_assignment_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_system_band_assignment_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_system_band_assignment_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_system_band_assignment_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_system_band_assignment_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported')),
	CONSTRAINT ck_system_band_assignment_frequency_pair_presence CHECK (num_nonnulls(frequency_low_hz, frequency_high_hz) IN (0, 2))
);

CREATE TABLE space.tariff_observation (
	observation_id UUID NOT NULL,
	plan_kn_id UUID NOT NULL,
	service_kn_id UUID NOT NULL,
	market TEXT NOT NULL,
	customer_class TEXT NOT NULL,
	currency TEXT NOT NULL,
	recurring_amount NUMERIC(38, 18),
	recurring_cadence TEXT,
	data_allowance TEXT,
	fair_use_policy TEXT,
	rate_limits TEXT,
	priority_tier TEXT,
	activation_cost NUMERIC(38, 18),
	equipment_cost NUMERIC(38, 18),
	tax_inclusion TEXT,
	promotion TEXT,
	term TEXT,
	availability_conditions TEXT,
	valid_from TIMESTAMP WITH TIME ZONE,
	valid_to TIMESTAMP WITH TIME ZONE,
	financial_basis TEXT,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_tariff_observation PRIMARY KEY (observation_id),
	CONSTRAINT ck_tariff_observation_observation_id_key CHECK ((get_byte(uuid_send(observation_id), 8) & 192 = 128 AND get_byte(uuid_send(observation_id), 6) >> 4 = 8 AND (get_byte(uuid_send(observation_id), 0) << 4) | (get_byte(uuid_send(observation_id), 1) >> 4) IN (612)) IS true),
	CONSTRAINT ck_tariff_observation_plan_kn_id_key CHECK ((get_byte(uuid_send(plan_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(plan_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_tariff_observation_service_kn_id_key CHECK ((get_byte(uuid_send(service_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(service_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_tariff_observation_financial_basis_enum CHECK (financial_basis IN ('credit_facility', 'contract_value', 'list_price', 'subsidy', 'unknown')),
	CONSTRAINT ck_tariff_observation_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_tariff_observation_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_tariff_observation_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_tariff_observation_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_tariff_observation_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported')),
	CONSTRAINT ck_tariff_observation_recurring_pair_presence CHECK (num_nonnulls(recurring_amount, recurring_cadence) IN (0, 2))
);

CREATE TABLE space.tariff_plan (
	kn_id UUID NOT NULL,
	service_kn_id UUID,
	named_offer TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_tariff_plan PRIMARY KEY (kn_id),
	CONSTRAINT ck_tariff_plan_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_tariff_plan_service_kn_id_key CHECK (service_kn_id IS NULL OR (get_byte(uuid_send(service_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(service_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_tariff_plan_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.terminal_model (
	kn_id UUID NOT NULL,
	model_or_mpn TEXT,
	manufacturer_kn_id UUID,
	mobility TEXT,
	antenna_type TEXT,
	peak_power_w NUMERIC(38, 18),
	typical_power_w NUMERIC(38, 18),
	power_conditions TEXT,
	data_rates TEXT,
	dimensions TEXT,
	mass_kg NUMERIC(38, 18),
	mass_basis TEXT,
	environment TEXT,
	lifecycle TEXT,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_terminal_model PRIMARY KEY (kn_id),
	CONSTRAINT ck_terminal_model_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_terminal_model_manufacturer_kn_id_key CHECK (manufacturer_kn_id IS NULL OR (get_byte(uuid_send(manufacturer_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(manufacturer_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_terminal_model_mass_basis_enum CHECK (mass_basis IN ('antenna', 'with_mount', 'device_with_battery', 'idu', 'psu', 'with_mount_cable', 'installed', 'packaged', 'unspecified', 'dry', 'launch')),
	CONSTRAINT ck_terminal_model_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true),
	CONSTRAINT ck_terminal_model_mass_pair_presence CHECK (num_nonnulls(mass_kg, mass_basis) IN (0, 2))
);

CREATE TABLE space.terminal_model_band (
	kn_id UUID NOT NULL,
	rf_band TEXT NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_terminal_model_band PRIMARY KEY (kn_id, rf_band),
	CONSTRAINT ck_terminal_model_band_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_terminal_model_band_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.terminal_model_system (
	kn_id UUID NOT NULL,
	system_kn_id UUID NOT NULL,
	projected_at TIMESTAMP WITH TIME ZONE NOT NULL,
	fact_digest BYTEA NOT NULL,
	CONSTRAINT pk_terminal_model_system PRIMARY KEY (kn_id, system_kn_id),
	CONSTRAINT ck_terminal_model_system_kn_id_key CHECK ((get_byte(uuid_send(kn_id), 8) & 192 = 128 AND get_byte(uuid_send(kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_terminal_model_system_system_kn_id_key CHECK ((get_byte(uuid_send(system_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(system_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_terminal_model_system_fact_digest_key CHECK ((octet_length(fact_digest) = 32) IS true)
);

CREATE TABLE space.visibility_statistic (
	statistic_id UUID NOT NULL,
	system_kn_id UUID NOT NULL,
	market TEXT NOT NULL,
	statistic_date TEXT NOT NULL,
	elevation_mask_deg NUMERIC(38, 18) NOT NULL,
	grid_spacing_deg NUMERIC(38, 18) NOT NULL,
	time_step_s NUMERIC(38, 18) NOT NULL,
	share_min NUMERIC(38, 18),
	share_median NUMERIC(38, 18),
	sats_min BIGINT,
	sats_median NUMERIC(38, 18),
	sats_max BIGINT,
	element_set_epochs TEXT,
	element_set_count BIGINT,
	natural_earth_edition TEXT NOT NULL,
	method_version TEXT NOT NULL,
	claim_id UUID,
	missing_reason TEXT,
	source_id TEXT NOT NULL,
	source_version_id BYTEA NOT NULL,
	evidence_id UUID NOT NULL,
	assertion_type TEXT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	CONSTRAINT pk_visibility_statistic PRIMARY KEY (statistic_id),
	CONSTRAINT ck_visibility_statistic_statistic_id_key CHECK ((get_byte(uuid_send(statistic_id), 8) & 192 = 128 AND get_byte(uuid_send(statistic_id), 6) >> 4 = 8 AND (get_byte(uuid_send(statistic_id), 0) << 4) | (get_byte(uuid_send(statistic_id), 1) >> 4) IN (617)) IS true),
	CONSTRAINT ck_visibility_statistic_system_kn_id_key CHECK ((get_byte(uuid_send(system_kn_id), 8) & 192 = 128 AND get_byte(uuid_send(system_kn_id), 6) >> 4 = 7) IS true),
	CONSTRAINT ck_visibility_statistic_statistic_date_precision CHECK (statistic_date ~ '^(?:(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)(?:-(?:(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?|(?:0[13-9]|1[0-2])-(?:29|30)|(?:0[13578]|1[02])-31))?|(?:[0-9]{2}(?:0[48]|[2468][048]|[13579][26])|(?:0[48]|[2468][048]|[13579][26])00)-02-29)$'),
	CONSTRAINT ck_visibility_statistic_claim_id_key CHECK (claim_id IS NULL OR (get_byte(uuid_send(claim_id), 8) & 192 = 128 AND get_byte(uuid_send(claim_id), 6) >> 4 = 8 AND (get_byte(uuid_send(claim_id), 0) << 4) | (get_byte(uuid_send(claim_id), 1) >> 4) IN (529)) IS true),
	CONSTRAINT ck_visibility_statistic_missing_reason_enum CHECK (missing_reason IN ('source_empty', 'not_found', 'not_disclosed', 'requires_vendor_quote', 'cannot_verify', 'not_applicable', 'stale_elements', 'login', 'country_not_offered', 'no_advertised_value', 'source_blocked')),
	CONSTRAINT ck_visibility_statistic_source_version_id_key CHECK ((octet_length(source_version_id) = 32) IS true),
	CONSTRAINT ck_visibility_statistic_evidence_id_key CHECK ((get_byte(uuid_send(evidence_id), 8) & 192 = 128 AND get_byte(uuid_send(evidence_id), 6) >> 4 = 8 AND (get_byte(uuid_send(evidence_id), 0) << 4) | (get_byte(uuid_send(evidence_id), 1) >> 4) IN (528)) IS true),
	CONSTRAINT ck_visibility_statistic_assertion_type_enum CHECK (assertion_type IN ('declared', 'observed', 'derived', 'reported'))
);

COMMENT ON TABLE space.constellation IS 'Constellation or fleet; planned, authorized and observed counts stay separate.';

COMMENT ON COLUMN space.constellation.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.constellation.native_system_id IS 'native_system_id';

COMMENT ON COLUMN space.constellation.system_name IS 'system_name';

COMMENT ON COLUMN space.constellation.lifecycle IS 'lifecycle';

COMMENT ON COLUMN space.constellation.orbit_class IS 'orbit_class';

COMMENT ON COLUMN space.constellation.parent_program_kn_id IS 'parent_program_kn_id';

COMMENT ON COLUMN space.constellation.planned_count IS 'planned_count';

COMMENT ON COLUMN space.constellation.authorized_count IS 'authorized_count';

COMMENT ON COLUMN space.constellation.observed_count IS 'observed_count';

COMMENT ON COLUMN space.constellation.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.constellation.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.constellation_service_tag IS 'Service tags of a constellation, one row per stated tag.';

COMMENT ON COLUMN space.constellation_service_tag.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.constellation_service_tag.service_tag IS 'service_tag';

COMMENT ON COLUMN space.constellation_service_tag.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.constellation_service_tag.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.contract_award IS 'Award, MoU or LoI; binding status stays explicit.';

COMMENT ON COLUMN space.contract_award.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.contract_award.title IS 'title';

COMMENT ON COLUMN space.contract_award.party_kn_id IS 'party_kn_id';

COMMENT ON COLUMN space.contract_award.counterparty_kn_id IS 'counterparty_kn_id';

COMMENT ON COLUMN space.contract_award.stated_value IS 'stated_value';

COMMENT ON COLUMN space.contract_award.currency IS 'currency';

COMMENT ON COLUMN space.contract_award.financial_basis IS 'financial_basis';

COMMENT ON COLUMN space.contract_award.milestone IS 'milestone';

COMMENT ON COLUMN space.contract_award.status IS 'status';

COMMENT ON COLUMN space.contract_award.binding_status IS 'binding_status';

COMMENT ON COLUMN space.contract_award.awarded_on IS 'awarded_on';

COMMENT ON COLUMN space.contract_award.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.contract_award.fact_digest IS 'SHA-256 of selected fact versions';

CREATE INDEX coverage_observation_version_idx ON space.coverage_observation USING btree (source_version_id);

COMMENT ON TABLE space.coverage_observation IS 'Reported coverage or availability; never filled from visibility geometry.';

COMMENT ON COLUMN space.coverage_observation.observation_id IS 'observation_id';

COMMENT ON COLUMN space.coverage_observation.subject_kn_id IS 'subject_kn_id';

COMMENT ON COLUMN space.coverage_observation.geometry IS 'geometry';

COMMENT ON COLUMN space.coverage_observation.country IS 'country';

COMMENT ON COLUMN space.coverage_observation.coverage_kind IS 'coverage_kind';

COMMENT ON COLUMN space.coverage_observation.availability_status IS 'availability_status';

COMMENT ON COLUMN space.coverage_observation.source_method IS 'source_method';

COMMENT ON COLUMN space.coverage_observation.precision IS 'precision';

COMMENT ON COLUMN space.coverage_observation.valid_from IS 'valid_from';

COMMENT ON COLUMN space.coverage_observation.valid_to IS 'valid_to';

COMMENT ON COLUMN space.coverage_observation.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.coverage_observation.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.coverage_observation.source_id IS 'source_id';

COMMENT ON COLUMN space.coverage_observation.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.coverage_observation.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.coverage_observation.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.coverage_observation.observed_at IS 'observed_at';

COMMENT ON COLUMN space.coverage_observation.recorded_at IS 'recorded_at';

CREATE INDEX delivery_path_segment_path_ordinal_idx ON space.delivery_path_segment USING btree (path_id, ordinal);

CREATE INDEX delivery_path_segment_version_idx ON space.delivery_path_segment USING btree (source_version_id);

COMMENT ON TABLE space.delivery_path_segment IS 'One hop of a delivery path; a missing hop is an explicit gap row.';

COMMENT ON COLUMN space.delivery_path_segment.segment_id IS 'segment_id';

COMMENT ON COLUMN space.delivery_path_segment.path_id IS 'path_id';

COMMENT ON COLUMN space.delivery_path_segment.ordinal IS 'ordinal';

COMMENT ON COLUMN space.delivery_path_segment.from_role IS 'from_role';

COMMENT ON COLUMN space.delivery_path_segment.to_role IS 'to_role';

COMMENT ON COLUMN space.delivery_path_segment.direction IS 'direction';

COMMENT ON COLUMN space.delivery_path_segment.protocol IS 'protocol';

COMMENT ON COLUMN space.delivery_path_segment.acknowledged IS 'acknowledged';

COMMENT ON COLUMN space.delivery_path_segment.delay_s IS 'delay_s';

COMMENT ON COLUMN space.delivery_path_segment.gap IS 'gap';

COMMENT ON COLUMN space.delivery_path_segment.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.delivery_path_segment.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.delivery_path_segment.source_id IS 'source_id';

COMMENT ON COLUMN space.delivery_path_segment.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.delivery_path_segment.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.delivery_path_segment.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.delivery_path_segment.observed_at IS 'observed_at';

COMMENT ON COLUMN space.delivery_path_segment.recorded_at IS 'recorded_at';

COMMENT ON TABLE space.facility IS 'Spaceport, pad, teleport, ground station or AIT facility.';

COMMENT ON COLUMN space.facility.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.facility.facility_class IS 'facility_class';

COMMENT ON COLUMN space.facility.organization_kn_id IS 'organization_kn_id';

COMMENT ON COLUMN space.facility.country IS 'country';

COMMENT ON COLUMN space.facility.geometry IS 'geometry';

COMMENT ON COLUMN space.facility.geometry_precision IS 'geometry_precision';

COMMENT ON COLUMN space.facility.geometry_source IS 'geometry_source';

COMMENT ON COLUMN space.facility.lifecycle IS 'lifecycle';

COMMENT ON COLUMN space.facility.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.facility.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.launch_event IS 'Launch event with planned and actual times in separate fields.';

COMMENT ON COLUMN space.launch_event.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.launch_event.native_event_id IS 'native_event_id';

COMMENT ON COLUMN space.launch_event.vehicle_kn_id IS 'vehicle_kn_id';

COMMENT ON COLUMN space.launch_event.provider_kn_id IS 'provider_kn_id';

COMMENT ON COLUMN space.launch_event.site_kn_id IS 'site_kn_id';

COMMENT ON COLUMN space.launch_event.scheduled_time IS 'scheduled_time';

COMMENT ON COLUMN space.launch_event.scheduled_precision IS 'scheduled_precision';

COMMENT ON COLUMN space.launch_event.actual_time IS 'actual_time';

COMMENT ON COLUMN space.launch_event.actual_precision IS 'actual_precision';

COMMENT ON COLUMN space.launch_event.result IS 'result';

COMMENT ON COLUMN space.launch_event.mission_name IS 'mission_name';

COMMENT ON COLUMN space.launch_event.last_observed IS 'last_observed';

COMMENT ON COLUMN space.launch_event.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.launch_event.fact_digest IS 'SHA-256 of selected fact versions';

CREATE INDEX launch_payload_version_idx ON space.launch_payload USING btree (source_version_id);

COMMENT ON TABLE space.launch_payload IS 'Manifest entry; spacecraft identity stays empty until evidenced.';

COMMENT ON COLUMN space.launch_payload.payload_id IS 'payload_id';

COMMENT ON COLUMN space.launch_payload.event_kn_id IS 'event_kn_id';

COMMENT ON COLUMN space.launch_payload.spacecraft_kn_id IS 'spacecraft_kn_id';

COMMENT ON COLUMN space.launch_payload.manifest_entry IS 'manifest_entry';

COMMENT ON COLUMN space.launch_payload.relationship_status IS 'relationship_status';

COMMENT ON COLUMN space.launch_payload.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.launch_payload.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.launch_payload.source_id IS 'source_id';

COMMENT ON COLUMN space.launch_payload.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.launch_payload.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.launch_payload.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.launch_payload.observed_at IS 'observed_at';

COMMENT ON COLUMN space.launch_payload.recorded_at IS 'recorded_at';

CREATE INDEX launch_performance_scenario_idx ON space.launch_performance USING btree (vehicle_kn_id, target_orbit_class, recovery_mode, observed_at);

CREATE INDEX launch_performance_version_idx ON space.launch_performance USING btree (source_version_id);

COMMENT ON TABLE space.launch_performance IS 'One payload-capacity observation per vehicle, orbit and recovery scenario.';

COMMENT ON COLUMN space.launch_performance.observation_id IS 'observation_id';

COMMENT ON COLUMN space.launch_performance.vehicle_kn_id IS 'vehicle_kn_id';

COMMENT ON COLUMN space.launch_performance.target_orbit_class IS 'target_orbit_class';

COMMENT ON COLUMN space.launch_performance.altitude_m IS 'altitude_m';

COMMENT ON COLUMN space.launch_performance.perigee_m IS 'perigee_m';

COMMENT ON COLUMN space.launch_performance.apogee_m IS 'apogee_m';

COMMENT ON COLUMN space.launch_performance.inclination_deg IS 'inclination_deg';

COMMENT ON COLUMN space.launch_performance.payload_capacity_kg IS 'payload_capacity_kg';

COMMENT ON COLUMN space.launch_performance.recovery_mode IS 'recovery_mode';

COMMENT ON COLUMN space.launch_performance.conditions IS 'conditions';

COMMENT ON COLUMN space.launch_performance.documented_price IS 'documented_price';

COMMENT ON COLUMN space.launch_performance.currency IS 'currency';

COMMENT ON COLUMN space.launch_performance.qualifier IS 'qualifier';

COMMENT ON COLUMN space.launch_performance.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.launch_performance.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.launch_performance.source_id IS 'source_id';

COMMENT ON COLUMN space.launch_performance.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.launch_performance.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.launch_performance.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.launch_performance.observed_at IS 'observed_at';

COMMENT ON COLUMN space.launch_performance.recorded_at IS 'recorded_at';

COMMENT ON TABLE space.launch_vehicle IS 'Launch vehicle family or configuration.';

COMMENT ON COLUMN space.launch_vehicle.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.launch_vehicle.family IS 'family';

COMMENT ON COLUMN space.launch_vehicle.variant IS 'variant';

COMMENT ON COLUMN space.launch_vehicle.manufacturer_kn_id IS 'manufacturer_kn_id';

COMMENT ON COLUMN space.launch_vehicle.provider_kn_id IS 'provider_kn_id';

COMMENT ON COLUMN space.launch_vehicle.status IS 'status';

COMMENT ON COLUMN space.launch_vehicle.stages IS 'stages';

COMMENT ON COLUMN space.launch_vehicle.reuse_capability IS 'reuse_capability';

COMMENT ON COLUMN space.launch_vehicle.length_m IS 'length_m';

COMMENT ON COLUMN space.launch_vehicle.diameter_m IS 'diameter_m';

COMMENT ON COLUMN space.launch_vehicle.launch_mass_kg IS 'launch_mass_kg';

COMMENT ON COLUMN space.launch_vehicle.fairing_diameter_m IS 'fairing_diameter_m';

COMMENT ON COLUMN space.launch_vehicle.fairing_height_m IS 'fairing_height_m';

COMMENT ON COLUMN space.launch_vehicle.first_launch IS 'first_launch';

COMMENT ON COLUMN space.launch_vehicle.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.launch_vehicle.fact_digest IS 'SHA-256 of selected fact versions';

CREATE INDEX maturity_assessment_subject_basis_idx ON space.maturity_assessment USING btree (subject_kn_id, configuration, basis, assessed_on);

CREATE INDEX maturity_assessment_version_idx ON space.maturity_assessment USING btree (source_version_id);

COMMENT ON TABLE space.maturity_assessment IS 'Configuration-bound maturity; current and historical peak stay separate.';

COMMENT ON COLUMN space.maturity_assessment.assessment_id IS 'assessment_id';

COMMENT ON COLUMN space.maturity_assessment.subject_kn_id IS 'subject_kn_id';

COMMENT ON COLUMN space.maturity_assessment.configuration IS 'configuration';

COMMENT ON COLUMN space.maturity_assessment.stage IS 'stage';

COMMENT ON COLUMN space.maturity_assessment.basis IS 'basis';

COMMENT ON COLUMN space.maturity_assessment.assessed_on IS 'assessed_on';

COMMENT ON COLUMN space.maturity_assessment.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.maturity_assessment.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.maturity_assessment.source_id IS 'source_id';

COMMENT ON COLUMN space.maturity_assessment.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.maturity_assessment.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.maturity_assessment.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.maturity_assessment.observed_at IS 'observed_at';

COMMENT ON COLUMN space.maturity_assessment.recorded_at IS 'recorded_at';

CREATE INDEX orbital_element_set_catalog_epoch_idx ON space.orbital_element_set USING btree (catalog_id, epoch, source_id);

CREATE INDEX orbital_element_set_version_idx ON space.orbital_element_set USING btree (source_version_id);

COMMENT ON TABLE space.orbital_element_set IS 'Append-only OMM element set; never an ephemeris or coverage.';

COMMENT ON COLUMN space.orbital_element_set.element_set_id IS 'element_set_id';

COMMENT ON COLUMN space.orbital_element_set.catalog_id IS 'catalog_id';

COMMENT ON COLUMN space.orbital_element_set.spacecraft_kn_id IS 'spacecraft_kn_id';

COMMENT ON COLUMN space.orbital_element_set.epoch IS 'epoch';

COMMENT ON COLUMN space.orbital_element_set.received_at IS 'received_at';

COMMENT ON COLUMN space.orbital_element_set.mean_motion IS 'mean_motion';

COMMENT ON COLUMN space.orbital_element_set.eccentricity IS 'eccentricity';

COMMENT ON COLUMN space.orbital_element_set.inclination_deg IS 'inclination_deg';

COMMENT ON COLUMN space.orbital_element_set.raan_deg IS 'raan_deg';

COMMENT ON COLUMN space.orbital_element_set.arg_perigee_deg IS 'arg_perigee_deg';

COMMENT ON COLUMN space.orbital_element_set.mean_anomaly_deg IS 'mean_anomaly_deg';

COMMENT ON COLUMN space.orbital_element_set.frame IS 'frame';

COMMENT ON COLUMN space.orbital_element_set.time_system IS 'time_system';

COMMENT ON COLUMN space.orbital_element_set.theory IS 'theory';

COMMENT ON COLUMN space.orbital_element_set.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.orbital_element_set.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.orbital_element_set.source_id IS 'source_id';

COMMENT ON COLUMN space.orbital_element_set.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.orbital_element_set.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.orbital_element_set.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.orbital_element_set.observed_at IS 'observed_at';

COMMENT ON COLUMN space.orbital_element_set.recorded_at IS 'recorded_at';

CREATE INDEX orbital_shell_version_idx ON space.orbital_shell USING btree (source_version_id);

COMMENT ON TABLE space.orbital_shell IS 'Orbital shell of a constellation, with regulatory or deployed basis.';

COMMENT ON COLUMN space.orbital_shell.shell_id IS 'shell_id';

COMMENT ON COLUMN space.orbital_shell.constellation_kn_id IS 'constellation_kn_id';

COMMENT ON COLUMN space.orbital_shell.native_shell_id IS 'native_shell_id';

COMMENT ON COLUMN space.orbital_shell.altitude_m IS 'altitude_m';

COMMENT ON COLUMN space.orbital_shell.inclination_deg IS 'inclination_deg';

COMMENT ON COLUMN space.orbital_shell.planned_planes IS 'planned_planes';

COMMENT ON COLUMN space.orbital_shell.spacecraft_per_plane IS 'spacecraft_per_plane';

COMMENT ON COLUMN space.orbital_shell.basis IS 'basis';

COMMENT ON COLUMN space.orbital_shell.valid_from IS 'valid_from';

COMMENT ON COLUMN space.orbital_shell.valid_to IS 'valid_to';

COMMENT ON COLUMN space.orbital_shell.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.orbital_shell.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.orbital_shell.source_id IS 'source_id';

COMMENT ON COLUMN space.orbital_shell.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.orbital_shell.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.orbital_shell.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.orbital_shell.observed_at IS 'observed_at';

COMMENT ON COLUMN space.orbital_shell.recorded_at IS 'recorded_at';

COMMENT ON TABLE space.organization IS 'Canonical space organization; SATCOM organizations stay a source snapshot.';

COMMENT ON COLUMN space.organization.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.organization.legal_name IS 'legal_name';

COMMENT ON COLUMN space.organization.jurisdiction IS 'jurisdiction';

COMMENT ON COLUMN space.organization.legal_id_scheme IS 'legal_id_scheme';

COMMENT ON COLUMN space.organization.legal_id_value IS 'legal_id_value';

COMMENT ON COLUMN space.organization.website IS 'website';

COMMENT ON COLUMN space.organization.lifecycle IS 'lifecycle';

COMMENT ON COLUMN space.organization.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.organization.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.organization_alias IS 'Organization aliases accumulate; they never mint a second organization.';

COMMENT ON COLUMN space.organization_alias.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.organization_alias.alias IS 'alias';

COMMENT ON COLUMN space.organization_alias.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.organization_alias.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.organization_role IS 'Actor roles of a space organization.';

COMMENT ON COLUMN space.organization_role.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.organization_role.role IS 'role';

COMMENT ON COLUMN space.organization_role.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.organization_role.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.program IS 'Program identity, distinct from constellation and service.';

COMMENT ON COLUMN space.program.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.program.native_program_id IS 'native_program_id';

COMMENT ON COLUMN space.program.name IS 'name';

COMMENT ON COLUMN space.program.lifecycle IS 'lifecycle';

COMMENT ON COLUMN space.program.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.program.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.regulatory_record IS 'Filing or licence; never a deployed capability.';

COMMENT ON COLUMN space.regulatory_record.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.regulatory_record.administration IS 'administration';

COMMENT ON COLUMN space.regulatory_record.filing_id IS 'filing_id';

COMMENT ON COLUMN space.regulatory_record.holder_kn_id IS 'holder_kn_id';

COMMENT ON COLUMN space.regulatory_record.network IS 'network';

COMMENT ON COLUMN space.regulatory_record.category IS 'category';

COMMENT ON COLUMN space.regulatory_record.status IS 'status';

COMMENT ON COLUMN space.regulatory_record.recorded_on IS 'recorded_on';

COMMENT ON COLUMN space.regulatory_record.jurisdiction IS 'jurisdiction';

COMMENT ON COLUMN space.regulatory_record.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.regulatory_record.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.service IS 'Named service offer, distinct from constellation and program.';

COMMENT ON COLUMN space.service.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.service.provider_kn_id IS 'provider_kn_id';

COMMENT ON COLUMN space.service.service_type IS 'service_type';

COMMENT ON COLUMN space.service.customer_class IS 'customer_class';

COMMENT ON COLUMN space.service.mobility_class IS 'mobility_class';

COMMENT ON COLUMN space.service.named_offer IS 'named_offer';

COMMENT ON COLUMN space.service.lifecycle IS 'lifecycle';

COMMENT ON COLUMN space.service.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.service.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.service_constellation IS 'Constellations that enable a service, one row per constellation.';

COMMENT ON COLUMN space.service_constellation.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.service_constellation.constellation_kn_id IS 'constellation_kn_id';

COMMENT ON COLUMN space.service_constellation.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.service_constellation.fact_digest IS 'SHA-256 of selected fact versions';

CREATE INDEX service_metric_version_idx ON space.service_metric USING btree (source_version_id);

COMMENT ON TABLE space.service_metric IS 'Contextual service metric with qualifier and conditions.';

COMMENT ON COLUMN space.service_metric.metric_id IS 'metric_id';

COMMENT ON COLUMN space.service_metric.subject_kn_id IS 'subject_kn_id';

COMMENT ON COLUMN space.service_metric.metric IS 'metric';

COMMENT ON COLUMN space.service_metric.value_min IS 'value_min';

COMMENT ON COLUMN space.service_metric.value_typical IS 'value_typical';

COMMENT ON COLUMN space.service_metric.value_max IS 'value_max';

COMMENT ON COLUMN space.service_metric.unit IS 'unit';

COMMENT ON COLUMN space.service_metric.qualifier IS 'qualifier';

COMMENT ON COLUMN space.service_metric.conditions IS 'conditions';

COMMENT ON COLUMN space.service_metric.geography IS 'geography';

COMMENT ON COLUMN space.service_metric.valid_from IS 'valid_from';

COMMENT ON COLUMN space.service_metric.valid_to IS 'valid_to';

COMMENT ON COLUMN space.service_metric.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.service_metric.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.service_metric.source_id IS 'source_id';

COMMENT ON COLUMN space.service_metric.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.service_metric.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.service_metric.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.service_metric.observed_at IS 'observed_at';

COMMENT ON COLUMN space.service_metric.recorded_at IS 'recorded_at';

CREATE INDEX space_weather_alert_message_idx ON space.space_weather_alert USING btree (product, message_id);

CREATE INDEX space_weather_alert_version_idx ON space.space_weather_alert USING btree (source_version_id);

COMMENT ON TABLE space.space_weather_alert IS 'Issued watch, warning, alert or summary; never a system outage claim.';

COMMENT ON COLUMN space.space_weather_alert.alert_id IS 'alert_id';

COMMENT ON COLUMN space.space_weather_alert.product IS 'product';

COMMENT ON COLUMN space.space_weather_alert.message_id IS 'message_id';

COMMENT ON COLUMN space.space_weather_alert.message_type IS 'message_type';

COMMENT ON COLUMN space.space_weather_alert.scale_level IS 'scale_level';

COMMENT ON COLUMN space.space_weather_alert.issue_time IS 'issue_time';

COMMENT ON COLUMN space.space_weather_alert.valid_from IS 'valid_from';

COMMENT ON COLUMN space.space_weather_alert.valid_to IS 'valid_to';

COMMENT ON COLUMN space.space_weather_alert.message_text IS 'message_text';

COMMENT ON COLUMN space.space_weather_alert.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.space_weather_alert.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.space_weather_alert.source_id IS 'source_id';

COMMENT ON COLUMN space.space_weather_alert.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.space_weather_alert.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.space_weather_alert.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.space_weather_alert.observed_at IS 'observed_at';

COMMENT ON COLUMN space.space_weather_alert.recorded_at IS 'recorded_at';

CREATE INDEX space_weather_observation_issue_idx ON space.space_weather_observation USING btree (product, index_or_scale, kind, issue_time, valid_from);

CREATE INDEX space_weather_observation_version_idx ON space.space_weather_observation USING btree (source_version_id);

COMMENT ON TABLE space.space_weather_observation IS 'Issued space-weather index or scale; forecasts keep issue time.';

COMMENT ON COLUMN space.space_weather_observation.observation_id IS 'observation_id';

COMMENT ON COLUMN space.space_weather_observation.product IS 'product';

COMMENT ON COLUMN space.space_weather_observation.index_or_scale IS 'index_or_scale';

COMMENT ON COLUMN space.space_weather_observation.value_or_level IS 'value_or_level';

COMMENT ON COLUMN space.space_weather_observation.kind IS 'kind';

COMMENT ON COLUMN space.space_weather_observation.issue_time IS 'issue_time';

COMMENT ON COLUMN space.space_weather_observation.valid_from IS 'valid_from';

COMMENT ON COLUMN space.space_weather_observation.valid_to IS 'valid_to';

COMMENT ON COLUMN space.space_weather_observation.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.space_weather_observation.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.space_weather_observation.source_id IS 'source_id';

COMMENT ON COLUMN space.space_weather_observation.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.space_weather_observation.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.space_weather_observation.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.space_weather_observation.observed_at IS 'observed_at';

COMMENT ON COLUMN space.space_weather_observation.recorded_at IS 'recorded_at';

COMMENT ON TABLE space.spacecraft IS 'Individual spacecraft; cataloged and operational status stay separate.';

COMMENT ON COLUMN space.spacecraft.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.spacecraft.model_kn_id IS 'model_kn_id';

COMMENT ON COLUMN space.spacecraft.norad_id IS 'norad_id';

COMMENT ON COLUMN space.spacecraft.cospar_id IS 'cospar_id';

COMMENT ON COLUMN space.spacecraft.launch_event_kn_id IS 'launch_event_kn_id';

COMMENT ON COLUMN space.spacecraft.catalog_status IS 'catalog_status';

COMMENT ON COLUMN space.spacecraft.operational_status IS 'operational_status';

COMMENT ON COLUMN space.spacecraft.lifecycle IS 'lifecycle';

COMMENT ON COLUMN space.spacecraft.commissioning_date IS 'commissioning_date';

COMMENT ON COLUMN space.spacecraft.decay_date IS 'decay_date';

COMMENT ON COLUMN space.spacecraft.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.spacecraft.fact_digest IS 'SHA-256 of selected fact versions';

CREATE INDEX spacecraft_identifier_scheme_value_idx ON space.spacecraft_identifier USING btree (scheme, value);

COMMENT ON TABLE space.spacecraft_identifier IS 'Qualified spacecraft identifiers; COSPAR, NORAD and manufacturer IDs stay distinct.';

COMMENT ON COLUMN space.spacecraft_identifier.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.spacecraft_identifier.scheme IS 'scheme';

COMMENT ON COLUMN space.spacecraft_identifier.value IS 'value';

COMMENT ON COLUMN space.spacecraft_identifier.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.spacecraft_identifier.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.spacecraft_model IS 'Spacecraft design; catalog identifiers belong to individual spacecraft.';

COMMENT ON COLUMN space.spacecraft_model.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.spacecraft_model.name IS 'name';

COMMENT ON COLUMN space.spacecraft_model.manufacturer_kn_id IS 'manufacturer_kn_id';

COMMENT ON COLUMN space.spacecraft_model.platform IS 'platform';

COMMENT ON COLUMN space.spacecraft_model.dry_mass_kg IS 'dry_mass_kg';

COMMENT ON COLUMN space.spacecraft_model.launch_mass_kg IS 'launch_mass_kg';

COMMENT ON COLUMN space.spacecraft_model.dimensions IS 'dimensions';

COMMENT ON COLUMN space.spacecraft_model.design_life_s IS 'design_life_s';

COMMENT ON COLUMN space.spacecraft_model.payload_type IS 'payload_type';

COMMENT ON COLUMN space.spacecraft_model.throughput_basis IS 'throughput_basis';

COMMENT ON COLUMN space.spacecraft_model.propulsion_type IS 'propulsion_type';

COMMENT ON COLUMN space.spacecraft_model.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.spacecraft_model.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.spacecraft_model_band IS 'RF bands of a spacecraft model, one row per stated band.';

COMMENT ON COLUMN space.spacecraft_model_band.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.spacecraft_model_band.rf_band IS 'rf_band';

COMMENT ON COLUMN space.spacecraft_model_band.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.spacecraft_model_band.fact_digest IS 'SHA-256 of selected fact versions';

CREATE INDEX system_band_assignment_version_idx ON space.system_band_assignment USING btree (source_version_id);

COMMENT ON TABLE space.system_band_assignment IS 'One frequency assignment; the derived IEEE band fills exactly one matrix cell.';

COMMENT ON COLUMN space.system_band_assignment.assignment_id IS 'assignment_id';

COMMENT ON COLUMN space.system_band_assignment.system_kn_id IS 'system_kn_id';

COMMENT ON COLUMN space.system_band_assignment.frequency_low_hz IS 'frequency_low_hz';

COMMENT ON COLUMN space.system_band_assignment.frequency_high_hz IS 'frequency_high_hz';

COMMENT ON COLUMN space.system_band_assignment.band_concept IS 'band_concept';

COMMENT ON COLUMN space.system_band_assignment.medium IS 'medium';

COMMENT ON COLUMN space.system_band_assignment.role IS 'role';

COMMENT ON COLUMN space.system_band_assignment.use_qualifier IS 'use_qualifier';

COMMENT ON COLUMN space.system_band_assignment.status IS 'status';

COMMENT ON COLUMN space.system_band_assignment.basis IS 'basis';

COMMENT ON COLUMN space.system_band_assignment.valid_from IS 'valid_from';

COMMENT ON COLUMN space.system_band_assignment.valid_to IS 'valid_to';

COMMENT ON COLUMN space.system_band_assignment.ieee_band IS 'ieee_band';

COMMENT ON COLUMN space.system_band_assignment.ieee_band_method IS 'ieee_band_method';

COMMENT ON COLUMN space.system_band_assignment.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.system_band_assignment.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.system_band_assignment.source_id IS 'source_id';

COMMENT ON COLUMN space.system_band_assignment.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.system_band_assignment.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.system_band_assignment.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.system_band_assignment.observed_at IS 'observed_at';

COMMENT ON COLUMN space.system_band_assignment.recorded_at IS 'recorded_at';

CREATE INDEX tariff_observation_version_idx ON space.tariff_observation USING btree (source_version_id);

COMMENT ON TABLE space.tariff_observation IS 'Tariff reading; recurring and one-time amounts stay in separate fields.';

COMMENT ON COLUMN space.tariff_observation.observation_id IS 'observation_id';

COMMENT ON COLUMN space.tariff_observation.plan_kn_id IS 'plan_kn_id';

COMMENT ON COLUMN space.tariff_observation.service_kn_id IS 'service_kn_id';

COMMENT ON COLUMN space.tariff_observation.market IS 'market';

COMMENT ON COLUMN space.tariff_observation.customer_class IS 'customer_class';

COMMENT ON COLUMN space.tariff_observation.currency IS 'currency';

COMMENT ON COLUMN space.tariff_observation.recurring_amount IS 'recurring_amount';

COMMENT ON COLUMN space.tariff_observation.recurring_cadence IS 'recurring_cadence';

COMMENT ON COLUMN space.tariff_observation.data_allowance IS 'data_allowance';

COMMENT ON COLUMN space.tariff_observation.fair_use_policy IS 'fair_use_policy';

COMMENT ON COLUMN space.tariff_observation.rate_limits IS 'rate_limits';

COMMENT ON COLUMN space.tariff_observation.priority_tier IS 'priority_tier';

COMMENT ON COLUMN space.tariff_observation.activation_cost IS 'activation_cost';

COMMENT ON COLUMN space.tariff_observation.equipment_cost IS 'equipment_cost';

COMMENT ON COLUMN space.tariff_observation.tax_inclusion IS 'tax_inclusion';

COMMENT ON COLUMN space.tariff_observation.promotion IS 'promotion';

COMMENT ON COLUMN space.tariff_observation.term IS 'term';

COMMENT ON COLUMN space.tariff_observation.availability_conditions IS 'availability_conditions';

COMMENT ON COLUMN space.tariff_observation.valid_from IS 'valid_from';

COMMENT ON COLUMN space.tariff_observation.valid_to IS 'valid_to';

COMMENT ON COLUMN space.tariff_observation.financial_basis IS 'financial_basis';

COMMENT ON COLUMN space.tariff_observation.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.tariff_observation.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.tariff_observation.source_id IS 'source_id';

COMMENT ON COLUMN space.tariff_observation.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.tariff_observation.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.tariff_observation.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.tariff_observation.observed_at IS 'observed_at';

COMMENT ON COLUMN space.tariff_observation.recorded_at IS 'recorded_at';

COMMENT ON TABLE space.tariff_plan IS 'Named tariff offer with immutable identity across price changes.';

COMMENT ON COLUMN space.tariff_plan.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.tariff_plan.service_kn_id IS 'service_kn_id';

COMMENT ON COLUMN space.tariff_plan.named_offer IS 'named_offer';

COMMENT ON COLUMN space.tariff_plan.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.tariff_plan.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.terminal_model IS 'User terminal model; each mass keeps its basis.';

COMMENT ON COLUMN space.terminal_model.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.terminal_model.model_or_mpn IS 'model_or_mpn';

COMMENT ON COLUMN space.terminal_model.manufacturer_kn_id IS 'manufacturer_kn_id';

COMMENT ON COLUMN space.terminal_model.mobility IS 'mobility';

COMMENT ON COLUMN space.terminal_model.antenna_type IS 'antenna_type';

COMMENT ON COLUMN space.terminal_model.peak_power_w IS 'peak_power_w';

COMMENT ON COLUMN space.terminal_model.typical_power_w IS 'typical_power_w';

COMMENT ON COLUMN space.terminal_model.power_conditions IS 'power_conditions';

COMMENT ON COLUMN space.terminal_model.data_rates IS 'data_rates';

COMMENT ON COLUMN space.terminal_model.dimensions IS 'dimensions';

COMMENT ON COLUMN space.terminal_model.mass_kg IS 'mass_kg';

COMMENT ON COLUMN space.terminal_model.mass_basis IS 'mass_basis';

COMMENT ON COLUMN space.terminal_model.environment IS 'environment';

COMMENT ON COLUMN space.terminal_model.lifecycle IS 'lifecycle';

COMMENT ON COLUMN space.terminal_model.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.terminal_model.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.terminal_model_band IS 'RF bands of a terminal model, one row per stated band.';

COMMENT ON COLUMN space.terminal_model_band.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.terminal_model_band.rf_band IS 'rf_band';

COMMENT ON COLUMN space.terminal_model_band.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.terminal_model_band.fact_digest IS 'SHA-256 of selected fact versions';

COMMENT ON TABLE space.terminal_model_system IS 'Systems that a terminal model works with, one row per system.';

COMMENT ON COLUMN space.terminal_model_system.kn_id IS 'KN ID of the object';

COMMENT ON COLUMN space.terminal_model_system.system_kn_id IS 'system_kn_id';

COMMENT ON COLUMN space.terminal_model_system.projected_at IS 'UTC knowledge time';

COMMENT ON COLUMN space.terminal_model_system.fact_digest IS 'SHA-256 of selected fact versions';

CREATE INDEX visibility_statistic_grain_idx ON space.visibility_statistic USING btree (system_kn_id, market, statistic_date, elevation_mask_deg, method_version);

CREATE INDEX visibility_statistic_version_idx ON space.visibility_statistic USING btree (source_version_id);

COMMENT ON TABLE space.visibility_statistic IS 'Geometric visibility over a market; never a coverage observation.';

COMMENT ON COLUMN space.visibility_statistic.statistic_id IS 'statistic_id';

COMMENT ON COLUMN space.visibility_statistic.system_kn_id IS 'system_kn_id';

COMMENT ON COLUMN space.visibility_statistic.market IS 'market';

COMMENT ON COLUMN space.visibility_statistic.statistic_date IS 'statistic_date';

COMMENT ON COLUMN space.visibility_statistic.elevation_mask_deg IS 'elevation_mask_deg';

COMMENT ON COLUMN space.visibility_statistic.grid_spacing_deg IS 'grid_spacing_deg';

COMMENT ON COLUMN space.visibility_statistic.time_step_s IS 'time_step_s';

COMMENT ON COLUMN space.visibility_statistic.share_min IS 'share_min';

COMMENT ON COLUMN space.visibility_statistic.share_median IS 'share_median';

COMMENT ON COLUMN space.visibility_statistic.sats_min IS 'sats_min';

COMMENT ON COLUMN space.visibility_statistic.sats_median IS 'sats_median';

COMMENT ON COLUMN space.visibility_statistic.sats_max IS 'sats_max';

COMMENT ON COLUMN space.visibility_statistic.element_set_epochs IS 'element_set_epochs';

COMMENT ON COLUMN space.visibility_statistic.element_set_count IS 'element_set_count';

COMMENT ON COLUMN space.visibility_statistic.natural_earth_edition IS 'natural_earth_edition';

COMMENT ON COLUMN space.visibility_statistic.method_version IS 'method_version';

COMMENT ON COLUMN space.visibility_statistic.claim_id IS 'Opening claim; engines check the KN claim key';

COMMENT ON COLUMN space.visibility_statistic.missing_reason IS 'Unknown is never stored as zero';

COMMENT ON COLUMN space.visibility_statistic.source_id IS 'source_id';

COMMENT ON COLUMN space.visibility_statistic.source_version_id IS 'source_version_id';

COMMENT ON COLUMN space.visibility_statistic.evidence_id IS 'evidence_id';

COMMENT ON COLUMN space.visibility_statistic.assertion_type IS 'assertion_type';

COMMENT ON COLUMN space.visibility_statistic.observed_at IS 'observed_at';

COMMENT ON COLUMN space.visibility_statistic.recorded_at IS 'recorded_at';
