# Data Contracts and Space Example Import

The owner-supplied SATCOM example is a prefetched dataset in the space domain. Its
[package adapter](ingestion-engine.md#local-prefetched-packages) uses the shared local ingestion
path alongside its existing operator commands. A [development rebuild](data-contracts/rebuild.md)
restores committed packages from archived blobs. The
[integrated baseline](data-contracts/model-baseline.md) describes which models have replay fixtures
and what remains for release.

## One definition for each model

`src/kn/contracts/resources/satcom/1.0.0.json` is the ODCS source of truth for the example dataset.
It declares `domain: space` and storage schema `space`. It contains all 28 CSV tables and three
compatibility tables: `satcom_imports`, `satcom_files`, and `satcom_rows`. The registered
`kn.system.dataset_imports` contract provides source-scoped bookkeeping for the shared loader.
Both contracts ship in the wheel.

## Deployment set

`src/kn/contracts/resources/registry.json` is the reviewed list of deployed storage contracts, in
deployment order, with paths relative to the registry and an optional reference catalog per entry:

```json
{
  "contracts": [
    {"path": "system/1.0.0.json"},
    {"path": "system/source-catalogue/1.0.0.json"},
    {"path": "system/ingestion-state/1.0.0.json"},
    {"path": "system/dataset-imports/1.0.0.json"},
    {"path": "satcom/1.0.0.json"},
    {"path": "space/1.0.0.json", "references": "space/references.json"},
    {"path": "semantic/1.0.0.json"},
    {"path": "evidence/1.0.0.json"},
    {"path": "identity/1.0.0.json", "references": "identity/references.json"},
    {"path": "evidence/claims/1.0.0.json"},
    {"path": "supply/1.0.0.json", "references": "supply/references.json"},
    {"path": "interchange/1.0.0.json"}
  ]
}
```

The identity entry deploys the [identity registry and replay model](object-identity.md).
The space entry deploys the [canonical space model](space-domain.md#storage-contract) with its
own reference catalog, beside the SATCOM snapshot in the same schema.
The supply entry deploys the [part and supply model](part-supply-model.md#storage-contract) with
its own reference catalog.
The interchange entry deploys the [exchange ledger](data-interchange.md#exchange-ledger).
The semantic entry deploys the [ontology meta-model](ontology-taxonomy.md), with no content import.
The first entry is the governance contract `kn.system.governance`. Its table
`system.installed_contracts` is the installed-contract marker: one row per registered contract with
version, digest, [key registry digest](data-contracts/keys.md#text-forms-at-each-boundary), storage schema
and table names. The next entry deploys the
[source catalogue](source-management.md) beside it. `kn.contracts.registry.registered_contracts()`
loads and validates every entry without touching a database. It refuses a file outside the registry
directory, a registry that does not start with the governance contract, a repeated contract ID, a
field ID used by two contracts, and a table, primary key or index name used twice in one schema.
Several contracts can share a schema; the SATCOM dataset and later prefetched datasets share
`space`. The loader refuses a `kn.storageSchema` outside the ten platform schemas before it resolves
any reference, and `kn db upgrade|verify|rebuild` load the registry before opening a connection.

`kn db upgrade` and `kn db rebuild` create every registered contract as its schema owner through the
Alembic baseline and record each marker row. `kn db verify`, every upgrade and rebuild, and the standalone
SATCOM importer check that the marker rows equal the registry, that the structure of every
registered table matches its contract, and that every table in a KN schema
belongs to a registered contract or is one of the internal tables, `system.alembic_version` and
`identity.projection_checkpoint`. Partitions count with their parent. To register a contract, add
its file and entry, run `make contract-compile`, and rebuild the development database.

Contracts refer to each other only by stable field IDs, which the registry keeps unique, and by KN
IDs that the owning engines check. SQL foreign keys stay within one contract. A cross-schema
foreign key would need `REFERENCES` grants and `USAGE` on another schema for its owner role, which
the least-privilege policy refuses and verifies, and it would couple the drop and migration order of
contracts. A capability whose integrity rule needs database-enforced references across schemas
amends this decision together with the grants it needs.

The official ODCS 3.1.0 JSON Schema is vendored with upstream and local checksums in `pins.json`.
The local copy only escapes non-ASCII characters as JSON escapes. Both standard and extension
schema checksums are mandatory and verified offline on every lint and compile.

## Contract lint and toolchain

`kn contract lint <file.yaml>` validates YAML or JSON against ODCS 3.1.0 and the closed schemas for
every `kn.*` family in the specification. Omitting the file validates every registered contract.
Lint checks types, required members, allowed locations, duplicate extensions and unknown names.
It does not resolve ontology, policy, vocabulary, mapping or dataset references. The
[toolchain reference](data-contracts/toolchain.md) lists extension shapes, diagnostics, parser
limits, and the pinned external tool's verification command.

The human lines of `kn contract lint` and `kn contract compile` name each contract and its version,
such as `Contract kn.system.governance 1.0.0`, without its digest, so a contract edit does not
change them. `--json` output, manifests and the installed contract record keep the full 64-character
digest ([record 0129](../records/0129-data-contracts-digest-display-policy.md)).

The compiler accepts supplied JSON or YAML contracts and resolves local reference catalogs before
producing SQLAlchemy metadata, generated PostgreSQL DDL, strict Pydantic models, JSON Schema, Avro,
Elasticsearch mappings, dbt sources and contract documentation. The
[compiler reference](data-contracts/compiler.md) describes the supported profile, reference catalog,
PostGIS and partition templates, output paths, and exact-byte drift checks.

`make contract-check` validates every registered contract and compares the committed
`generated/contracts/<contract-id>/` of each (SATCOM: 100 artifacts plus a manifest, including
physical mappings and generated DDL) byte for byte with a fresh compile; a directory of an
unregistered contract is drift. `make contract-compile` refreshes them. `kn contract compile` with a
source defaults to `generated/contracts/<contract-id>/`, and `--output <directory>` selects another
destination. Without a source, `--output <root>` receives one directory per registered contract.
Normal upgrades and the explicit development rebuild both run the Alembic baseline over the
contracts' SQLAlchemy metadata. No SQL text reaches the database:
schema objects come from SQLAlchemy metadata, and the platform policy from typed statements.

## Keys and identity roles

Each key, digest and identifier column declares its role, its registered kind and its target, and
`kn contract lint` names a column that does not. kn-ontology `3.1.0` owns every key form. The
[key reference](data-contracts/keys.md) describes the registry of 53 KN kinds, the roles, the native
forms, how each boundary refuses another form, and the inventory of the hashes that are not keys. The
[identifier design](../../design/identifiers.md#corner-cases) lists the corner cases, and
[record 0187](../records/0187-data-contracts-compact-keys-implementation-audit.md) maps each to its test.

## Human verification metadata

The [shared human verification protocol](evidence-model.md) adds a registered decision-log contract
and typed record/field targets, UTC/null semantics, authenticated reviewer context, durable history
and transactional application. The registry defines 143 tables and 1,605 fields, including the
[ingestion state](ingestion-engine.md),
[prefetched dataset](ingestion-engine.md#local-prefetched-packages),
[canonical space model](space-domain.md#storage-contract),
[supply](part-supply-model.md#storage-contract) and
[exchange ledger](data-interchange.md#exchange-ledger) contracts.
Every table declares coverage for its record
and fields. The registry validates this at registration, and
[the shared read projection](evidence-model.md#current-verification-reads) exposes the current
metadata with audience filtering.

## Stated timestamps

`kn.instants` is the one rule for a timestamp that an input states: it has an explicit UTC offset of
whole minutes below 60, at most six fraction digits, and a UTC value between the first instant of
year 1 and the last of year 9999. `TIMESTAMP_PATTERN` is the text form in every contract, and typed
rows, package cells, generated models and JSON Schema accept exactly this form. Source records, the
`updated` fields of InvenTree and `kn raw` options may use another ISO 8601 form, which `read` accepts
under the same limits. A seventh fraction digit is refused, also when it is zero, because Python,
Pydantic and PostgreSQL would drop or round it without an error. PostgreSQL also
stores times outside that range, but psycopg cannot load them, so each input refuses them first:

| Input | Refusal |
| --- | --- |
| Timestamp cell of a CSV source package | `PackageError` with reason `dataset_rows`, before the archive commit |
| `valid_from` and `valid_to` of a semantic snapshot | `ContractError` with rule `format` at the field |
| `date-time` value of a source configuration | `E_SOURCE_CONFIG` with rule `format` at the property |
| `kn raw` options and archive documents | [Archive errors](raw-archive.md#rebuild-and-query-the-fetch-ledger) |
| Checkpoint position and time | `ValueError` before the revision is written |
| Generated Pydantic row model | Validation error; the module holds its own copy of the rule, because it imports nothing from KN |

Review, identity, evidence and interchange inputs use the same rule
([evidence model](evidence-model.md), [data interchange](data-interchange.md)). The first and last
instants of the range are accepted, and KN reads both back: `engine_from_env` in
`src/kn/db/connection.py` opens every KN session and sets its zone to UTC, whatever zone `PGTZ`, the
server, the database or the role sets. In another zone psycopg cannot load a time whose local value
is outside the calendar, so an SQL client outside KN chooses its own zone. Package cells, archive
documents and row models keep the stated offset. JSON Schema cannot express the range, so a consumer
that validates only with the generated schema checks it separately.

## Stated values in every layer

`tests/contracts/stored_values.py` lists values with their one answer. `tests/contracts/test_stored_values.py`
checks it for the typed rows, package cells, readers, generated models and JSON Schema, and
`tests/integration/test_stored_values.py` for rows that SQL writes without the typed rows.

- `kn.partial_dates.PARTIAL_DATE` is the rule for a partial date: a year, a year and month, or a full
  date that the calendar has, without year 0000. It is one pattern, so the PostgreSQL check, the JSON
  Schema, the Pydantic model and the Python readers cannot differ.
- The `kn.enum` of a column is the rule for its values. The typed supply declarations read their admitted
  assertion types from it.

## Identifying decimals

`kn.contracts.model.decimal_text` is the one text of an identifying decimal, in kn-ontology
`3.1.0`'s exact grammar `-?(0|[1-9][0-9]*)(\.[0-9]*[1-9])?`. It reads the digits and never uses a
decimal context, so it never rounds: `1.50`, `1.5` and `1.500` give `1.5`, `100.000` gives `100`,
every zero gives `0`, and a non-finite value is refused. A value that would write more than
`DECIMAL_TEXT_DIGITS` (1000) digits, such as `1e999999999` in an InvenTree page, is refused with
`ValueError` before its digits are written, so the InvenTree reader ignores and reports it. Row keys
and review content versions (`content_version`), typed number review keys, supply conditions and
parameter value texts, lineage values, interchange decimal values, InvenTree wire values and import
content tokens use it. `ExactDecimal` gives a pydantic field the same text in JSON mode, so
tracking field hashes and set item keys (`NumberValue.number`), interchange field versions, and
`policy_digest` (`UpdatePolicy.value_tolerance`) hash one text for equal values. Keys, journal
hashes and review versions derived under the earlier rules were not mapped to the new values; the
golden tracking journal was regenerated
([record 0132](../records/0132-data-contracts-exact-decimal-key-input.md)).

SATCOM `verification_status` is imported source data; semantic `verification_state`, publication
`reviewed_on` dates and label `review_reference` values retain their specialized meanings. None sets
a universal human verification time. Existing data is not backfilled as human-verified from those
values. A
[verification decision](../../design/human-verification.md#durable-decisions-and-version-binding)
binds the reviewer and time to the exact version reviewed.

## Development baseline and release evolution

The [contract workflow](../../guide/schema-first-development.md) pairs each contract with its
first consumer. `make model-baseline` checks the registered subset and preserves evidence.
The [baseline reference](data-contracts/model-baseline.md) describes its current coverage.
The full integrated check and its audit remain release prerequisites.

Development keeps contract version `1.0.0` and an editable Python Alembic baseline,
`0001_baseline`, that creates every registered contract. Revision `0002_identity_checkpoint`
adds the internal identity prefix checkpoint and its invalidation trigger to existing and fresh
identity deployments. A contract edit changes its digest. Refresh the committed `generated/`
output after reviewing it. Normal `make db-upgrade` verifies the
installed digest and structure; it does not silently alter an existing projection to match edited
development definitions.

For a development model edit:

1. Edit the `1.0.0` contract, baseline if needed, and regression fixtures.
2. Run `make contract-compile`, review the `generated/` diff, and run `make ci`.
3. Set `KN_ENVIRONMENT=development` and run `make db-rebuild`.
4. For a legacy SATCOM snapshot absent from the raw archive, rerun the legacy import or
   backfill its preserved package through the enabled source profile.

Rebuild now recreates all ten KN schemas, removes obsolete KN tables, loads registered reviewed
seeds and verifies the compiled catalog. It preserves external schemas and durable files. External
dependencies and unsupported non-table objects refuse without cascade. The
[development rebuild reference](data-contracts/rebuild.md) describes its transaction boundary,
[order of locks](data-contracts/rebuild.md#order-of-locks), seed hook, safeguards and tests. Without
explicit development mode, including when `KN_ENVIRONMENT=released`, rebuild fails before database
access.

At first release, freeze the baseline and contract `1.0.0`. Subsequent releases add contract
snapshots and Python Alembic revisions. `evolution.py` supplies conservative diff validation and
additive operations for new tables and nullable fields. It refuses removals, renames, type,
identity, nullability, enum, reference and precision changes, and new constrained fields that need
backfill. Changes to table metadata or reference definitions and new fields with semantic
extensions require reviewed migrations instead of silently losing new compiler behavior.
Additive evolution adds new fields with their comments, applies changed table and field
descriptions, and updates the contract's row in `system.installed_contracts`. A revision calls this
helper
with reviewed old and new contracts; deployment never autogenerates or applies arbitrary drift.
Destructive downgrades are refused. The full-model release gate remains `release-migration-mode`.

## Source preservation and import

The source owner enabled [`space:satcom`](../../../domains/space/sources/satcom.yaml) for
operator-initiated private local import and replay. The
[terms dossier](../../../domains/space/sources/dossiers/satcom.md) records the supplied edition,
3,650-day raw retention, owner-private export and forbidden redistribution. The
[approval record](../records/0072-source-management-approve-satcom-source.md) identifies the
reviewed profile, registry decision and first verified capture.

From the checkout, configure the governed database and `KN_RAW_ARCHIVE_DIR`, then apply the
lifecycle registry and run the source. For the supplied ZIP in the data directory, use
`KN_SATCOM_SOURCE` to select it explicitly.
The database must have the current contract baseline. A development database that predates
the shared dataset tables needs the [development rebuild workflow](data-contracts/rebuild.md).

```bash
kn db upgrade
KN_SATCOM_SOURCE="$DATA_DIR/satcom_enriched_package.zip" \
  kn --json source run domains/space/sources/satcom.yaml
kn --json raw verify
```

The runner records one capture under `$KN_RAW_ARCHIVE_DIR/captures/space/space:satcom/` and
the source-scoped bookkeeping alongside the existing `space` projection.
`make satcom-validate` checks a directory or ZIP. The legacy `make satcom-import` and
`kn space satcom import <location>` remain available for standalone local imports.

The adapter reads exactly the 28 contracted CSV files under `reference_tables_enriched/` and
checks their ordered headers. It rejects
missing or extra CSV files, malformed row widths, duplicate primary keys, broken references,
required blanks, invalid calendar dates, enum errors, non-finite or excessive decimals, malformed
booleans, and out-of-range integers. Missing numeric values remain null; zero and false survive.
Partial dates retain their original precision. Source labels and quotations remain Unicode data;
JSON artifacts and fixtures use ASCII escapes without changing those values.

All CSV fields are preserved, including provenance quotes and locators, original and normalized
values, qualifier/ranges, canonical selection flags and rules, formula text and input claim IDs,
mass and throughput bases, verification states, aliases, contextual observations, and gaps with
missing reasons. No unit, reference or semicolon-separated source expression is silently rewritten.
Source verification labels are preserved assertions, not a new verification of public websites.

Each snapshot is identified by a SHA-256 over ordered relative file names, lengths and content
hashes. Every domain row adds `import_id` to its source primary key, and references include it.
Different source snapshots coexist, including conflicting assertions; identical bytes are a no-op.
The same snapshot under a different contract digest is refused until an explicit development replay
or reviewed migration. The import manifest records contract version, digest and adapter profile.

The human lines of `kn space satcom fetch`, `validate` and `import` show the first 12 characters
of the snapshot's `import_id`, such as `SATCOM 4f0c2a9e71d3: imported; archive PATH`. A printed
staging or archive path keeps its full form, even where the archive directory is named by the full
identity. `--json` output, manifests and stored rows keep the full 64-character value, and no
command takes a package identity as input. `tests/i18n/test_package_identity_display.py` holds the
regressions ([record 0130](../records/0130-data-contracts-package-identity-display.md)).

The source runner preserves every declared member byte for byte in the committed raw
archive. The profile includes the workbook, PDF, dictionaries, validation report and
supplied `schema.sql`. Source formulas, SQL and scripts stay inert. An unchanged
package reuses its capture. A failed load leaves the blob available for replay.

The standalone command keeps its immutable copy in
`$DATA_DIR/satcom-import/<digest>/package/` with a manifest beside it. To bring a
legacy snapshot into the raw archive, point `KN_SATCOM_SOURCE` at its preserved
`package/` directory and run the enabled profile. The shared loader preserves the
snapshot ID, old table keys and verification targets. The new source-scoped rows
include file digests and every CSV cell, including empty strings and lexical decimals.

## SATCOM package locations and staging

Set `KN_SATCOM_SOURCE` in `.env` to a local directory or `.zip` path. The
default is `$DATA_DIR/satcom_enriched_package`. Set `KN_RAW_ARCHIVE_DIR` for staging, then run
`make satcom-fetch satcom-import`. The fetch reads the supplied package and publishes a complete
run under `$KN_RAW_ARCHIVE_DIR/staging/space/satcom/<run-id>/`. The versioned `manifest.json`
records the unpacked snapshot hash, sizes and counts, location hash, and ZIP checksum when
applicable. A completed run holds the files in `package/` and retains the ZIP as `archive.zip`
when the location supplied one.

The paired Make targets import the verified staged bytes, including for the default directory.
Standalone import reads the configured local package or the default directory directly. After
fetching an explicit location with `kn space satcom fetch <location>`, use
`kn space satcom import <location> --staged` to select its verified stage. A failed fetch leaves
the previous stage available and stops the paired Make invocation before import.

Repacking a ZIP with the same unpacked files preserves its snapshot identity.

## Observed package

The supplied package has 12,755 rows, 5,392 claims, 1,590 gaps, 807 source entity IDs, and 618 source
records across 28 tables. The workbook has 36 sheets, 28 reference tables, 18,230 formulas and seven
native charts. Independent OOXML extraction found matching CSV headers and source values after
Excel date decoding and allowance for ten binary floating-point representation differences.
The original workbook remains the authority for formula, chart and layout preservation; formulas
are not recalculated or promoted into typed facts by this import.

These are source projections, not canonical KN UUID entities, reviewed ontology seeds, or complete
space-domain models. Regulatory versus deployed status, planned versus observed counts, launch
scenario conditions, finance bases, and terminal mass boundaries remain explicit source fields.
Canonical identity matching, rights review and source onboarding remain required before publication
or exchange. The importer does not fetch URLs or treat a local file as permission to crawl them.

The compiler supports flat scalar models and bounded WKT/PostGIS geometry templates. PostgreSQL
numeric bounds hold this dataset exactly; oversized new values fail and keep their original input
file available.
Structural drift checking covers tables, columns, types including PostGIS geometry, nullability,
comments and references through Alembic; it does not prove equivalence of arbitrary manually
altered check expressions. The pinned standard and storage ODCS profile remain bounded. Ontology
content and runtime semantic policies remain separately planned. Interchange version `0.1.0`
compiles through `kn.interchange` to JSON Schema only, as described in
[Data interchange](data-interchange.md).

## Known limitations

Each entry names the open task that owns it.

- `kn db verify`, `kn db upgrade` and the catalog check of a rebuild compare check constraints by name.
  When the compiler changes the expression of a check and the contract stays the same, an installed
  database keeps the old check and still verifies. A development rebuild replaces it. The planned task
  `release-migration-mode` owns this.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- PostgreSQL rounds a text literal with more than six fraction digits while it becomes a `timestamptz`,
  before any check runs. KN sends datetimes and refuses such text at each input, so only a SQL client
  outside KN meets this. The owner chose this over timestamps stored as text
  ([record 0194](../records/0194-data-contracts-stored-value-guards.md)).
- Registered contracts are package resources under `src/kn/contracts/resources/`, so source
  installations and wheels deploy the same bytes. Reviewed space copies under
  `domains/space/contracts/` stay identical to those packaged bytes. The registry still loads
  only files beside `registry.json`. A reviewed path rule for files outside that directory
  reopens if a later contract is deployed only from `contracts/core/` or
  `domains/<domain>/contracts/`.
- The digest covers the source document as written. Reordering tables or `customProperties`
  entries changes the digest and `contract.json`, though every other artifact is byte-identical
  after masking the digest, so a reorder costs a development rebuild or a release version bump.
  This is kept so that the digest names exactly the reviewed text. Reopen it if reorders cause
  review churn or when contracts are assembled from several files.
- A development database created before the registry has revision `0001_satcom` and no
  `system.installed_contracts`, so `make db-up` and `make db-verify` fail until
  `KN_ENVIRONMENT=development make db-rebuild` and `make satcom-import` restore it.

## Verification

- `make ci`: required quality gates, digest drift check and deterministic unit tests.
- `make test-integration`: exact real-mixture PostgreSQL round trips, deferred-constraint rollback,
  additive release-style evolution, concurrent platform bootstrap and existing role isolation.
- `make db-verify`: Alembic head, installed contract digest, structural drift, role attributes,
  schema isolation, grants, memberships and PostGIS. The
  [catalog checks](runtime-platform.md#schemas-and-roles) run as the reader.
- `tests/engine/test_package_staging.py` covers local staging, snapshot identity and failed refreshes.
  A PostGIS acceptance run with the owner-supplied enriched ZIP reproduced the original
  `7ec6001f...` snapshot and returned `already_imported` after the directory import.
  [Staging and import evidence](../records/0070-ingestion-engine-dataset-package-locations.md#owner-supplied-enriched-zip).
- `make model-baseline`: compile all registered contracts, rebuild and replay combined fixtures
  twice, and compare every stored value and complete marker. This covers the registered subset;
  the remaining shared/domain models and the integrated checkpoint remain open acceptance work.
- `tests/domains/space/satcom/real_sample.json`: 168 reference-closed rows selected from the owner
  package. Tests mix snapshots and plant missing references, duplicate keys, bad dates, enums and
  numeric values.
- `tests/contracts/test_contracts.py`: deterministic exports, invalid contracts, PostgreSQL DDL
  compilation, independent fastavro schema parsing and exact decimal/date/null round trips.
- `tests/contracts/test_physical.py`, `test_type_mapping.py`, `test_diagnostics.py` and
  `test_generated.py`: derived names, value ranges, located refusals and the committed output.
- `tests/contracts/test_templates.py`, `tests/engine/test_instants.py`, `tests/archive/test_instants.py`,
  `tests/semantic/test_policies.py` and `tests/sources/test_config_enablement.py`: both ends of the
  calendar for stated timestamps. `tests/integration/test_ingestion_state.py` reads them back from
  PostgreSQL.
- `tests/integration/test_session_time_zone.py`: a KN session reads both ends of the calendar with
  `PGTZ` east and west of UTC. `tests/contracts/test_statements.py` finds a session that another
  module opens.
- `tests/contracts/test_statements.py`: typed platform statements, and no SQL string in production
  code.
- `tests/contracts/test_lint.py` and `test_document.py`: every extension family, invalid fixtures,
  schema tampering, compiler refusal of lint-only metadata, and safe YAML/JSON failure paths.
- `make contract-toolchain-check`: isolated pinned external linter and export probe, separate from
  runtime dependencies and the deterministic network-free CI suite.
