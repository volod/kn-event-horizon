CREATE TABLE system.source_catalogue (
	source_id TEXT NOT NULL,
	domain TEXT NOT NULL,
	original_id TEXT,
	label TEXT NOT NULL,
	priority TEXT NOT NULL,
	cadence TEXT NOT NULL,
	access_notes_json TEXT NOT NULL,
	access_verification TEXT NOT NULL,
	lifecycle_state TEXT NOT NULL,
	proposal_workbook TEXT,
	proposal_sheet TEXT,
	proposal_sha256 BYTEA,
	proposal_row BIGINT,
	proposal_values_json TEXT,
	registration_json TEXT,
	lifecycle_decisions_json TEXT NOT NULL,
	CONSTRAINT pk_source_catalogue PRIMARY KEY (source_id),
	CONSTRAINT ck_source_catalogue_domain_enum CHECK (domain IN ('space', 'microelectronics', 'gdelt')),
	CONSTRAINT ck_source_catalogue_priority_enum CHECK (priority IN ('P0', 'P1', 'P2')),
	CONSTRAINT ck_source_catalogue_access_verification_enum CHECK (access_verification IN ('unverified')),
	CONSTRAINT ck_source_catalogue_lifecycle_state_enum CHECK (lifecycle_state IN ('candidate', 'investigating', 'sampling_authorized', 'approved', 'enabled', 'paused', 'retired', 'rejected')),
	CONSTRAINT ck_source_catalogue_proposal_sha256_key CHECK (proposal_sha256 IS NULL OR (octet_length(proposal_sha256) = 32) IS true)
);

COMMENT ON TABLE system.source_catalogue IS 'Source discovery and lifecycle catalogue. Catalogue rows confer no execution authority.';

COMMENT ON COLUMN system.source_catalogue.source_id IS 'The stable domain-qualified catalogue identifier';

COMMENT ON COLUMN system.source_catalogue.domain IS 'The owning knowledge domain';

COMMENT ON COLUMN system.source_catalogue.original_id IS 'Native proposal identifier when the sheet supplies one';

COMMENT ON COLUMN system.source_catalogue.label IS 'Original proposal resource name or reviewed registration label';

COMMENT ON COLUMN system.source_catalogue.priority IS 'Proposal or registration priority for investigation';

COMMENT ON COLUMN system.source_catalogue.cadence IS 'Cadence stated in the proposal or reviewed registration';

COMMENT ON COLUMN system.source_catalogue.access_notes_json IS 'Canonical JSON of provisional access notes';

COMMENT ON COLUMN system.source_catalogue.access_verification IS 'Verification status of the provisional access notes';

COMMENT ON COLUMN system.source_catalogue.lifecycle_state IS 'Current reviewed lifecycle state, independent of crawler execution approval';

COMMENT ON COLUMN system.source_catalogue.proposal_workbook IS 'Original workbook file name';

COMMENT ON COLUMN system.source_catalogue.proposal_sheet IS 'Original workbook sheet name';

COMMENT ON COLUMN system.source_catalogue.proposal_sha256 IS 'SHA-256 of the original proposal workbook';

COMMENT ON COLUMN system.source_catalogue.proposal_row IS 'One-based row number in the original workbook';

COMMENT ON COLUMN system.source_catalogue.proposal_values_json IS 'All proposal cells as canonical JSON including source text and nulls';

COMMENT ON COLUMN system.source_catalogue.registration_json IS 'Canonical JSON with the approver, reference and date for non-proposal sources';

COMMENT ON COLUMN system.source_catalogue.lifecycle_decisions_json IS 'Canonical JSON array of reviewed lifecycle decisions in order, empty for an undecided candidate';
