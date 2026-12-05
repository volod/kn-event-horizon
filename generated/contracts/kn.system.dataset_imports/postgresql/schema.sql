CREATE TABLE system.dataset_files (
	source_id TEXT NOT NULL,
	import_id TEXT NOT NULL,
	path TEXT NOT NULL,
	sha256 TEXT NOT NULL,
	size_bytes BIGINT NOT NULL,
	CONSTRAINT pk_dataset_files PRIMARY KEY (source_id, import_id, path)
);

CREATE TABLE system.dataset_imports (
	source_id TEXT NOT NULL,
	import_id TEXT NOT NULL,
	contract_id TEXT NOT NULL,
	contract_version TEXT NOT NULL,
	contract_digest TEXT NOT NULL,
	adapter_version TEXT NOT NULL,
	archive_record_id TEXT NOT NULL,
	CONSTRAINT pk_dataset_imports PRIMARY KEY (source_id, import_id)
);

CREATE TABLE system.dataset_rows (
	source_id TEXT NOT NULL,
	import_id TEXT NOT NULL,
	table_name TEXT NOT NULL,
	row_number BIGINT NOT NULL,
	cells_json TEXT NOT NULL,
	CONSTRAINT pk_dataset_rows PRIMARY KEY (source_id, import_id, table_name, row_number)
);

ALTER TABLE system.dataset_files ADD CONSTRAINT fk_dataset_files_source_id_import_id FOREIGN KEY(source_id, import_id) REFERENCES system.dataset_imports (source_id, import_id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE system.dataset_rows ADD CONSTRAINT fk_dataset_rows_source_id_import_id FOREIGN KEY(source_id, import_id) REFERENCES system.dataset_imports (source_id, import_id) DEFERRABLE INITIALLY DEFERRED;
