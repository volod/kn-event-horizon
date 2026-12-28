CREATE TABLE system.dataset_files (
	source_id TEXT NOT NULL,
	import_id BYTEA NOT NULL,
	path TEXT NOT NULL,
	sha256 BYTEA NOT NULL,
	size_bytes BIGINT NOT NULL,
	CONSTRAINT pk_dataset_files PRIMARY KEY (source_id, import_id, path),
	CONSTRAINT ck_dataset_files_import_id_key CHECK ((octet_length(import_id) = 32) IS true),
	CONSTRAINT ck_dataset_files_sha256_key CHECK ((octet_length(sha256) = 32) IS true)
);

CREATE TABLE system.dataset_imports (
	source_id TEXT NOT NULL,
	import_id BYTEA NOT NULL,
	contract_id TEXT NOT NULL,
	contract_version TEXT NOT NULL,
	contract_digest BYTEA NOT NULL,
	adapter_version TEXT NOT NULL,
	archive_record_id UUID NOT NULL,
	CONSTRAINT pk_dataset_imports PRIMARY KEY (source_id, import_id),
	CONSTRAINT ck_dataset_imports_import_id_key CHECK ((octet_length(import_id) = 32) IS true),
	CONSTRAINT ck_dataset_imports_contract_digest_key CHECK ((octet_length(contract_digest) = 32) IS true),
	CONSTRAINT ck_dataset_imports_archive_record_id_key CHECK ((get_byte(uuid_send(archive_record_id), 8) & 192 = 128 AND get_byte(uuid_send(archive_record_id), 6) >> 4 = 5) IS true)
);

CREATE TABLE system.dataset_rows (
	source_id TEXT NOT NULL,
	import_id BYTEA NOT NULL,
	table_name TEXT NOT NULL,
	row_number BIGINT NOT NULL,
	cells_json TEXT NOT NULL,
	CONSTRAINT pk_dataset_rows PRIMARY KEY (source_id, import_id, table_name, row_number),
	CONSTRAINT ck_dataset_rows_import_id_key CHECK ((octet_length(import_id) = 32) IS true)
);

ALTER TABLE system.dataset_files ADD CONSTRAINT fk_dataset_files_source_id_import_id FOREIGN KEY(source_id, import_id) REFERENCES system.dataset_imports (source_id, import_id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE system.dataset_rows ADD CONSTRAINT fk_dataset_rows_source_id_import_id FOREIGN KEY(source_id, import_id) REFERENCES system.dataset_imports (source_id, import_id) DEFERRABLE INITIALLY DEFERRED;
