# Identifier Design

This page is normative for KN. It applies the kn-ontology `3.1.0` identifier specification
(`docs/design/identifiers.md` in the kn-ontology repository) to KN's tables, exports, journals, and
lake files. The [data contracts](spec.md#data-contracts) section owns the promise; this page fixes
the details. [Record 0124](../impl/records/0124-adhoc-compact-key-study.md) holds the measurements,
the comparison with serial numbers, and both second-model reviews with their dispositions.

## Values and their roles

| KN value | Role | Stored as | Text form |
| --- | --- | --- | --- |
| Evidence, claim, confirmation, alias, translation, relation, fact, selection, review item, supply, and canonical domain record keys | Content key of a KN kind, `0x200` to `0x3FF` | `uuid` | `<label>-<32 hex>` |
| Exchange plan and operation keys | Operation key: a content key over the natural operation identity, never the payload | `uuid` | `<label>-<32 hex>` |
| Keys read from kn-ontology and book-ocr records | Content key of the producer's kind | `uuid` | `<label>-<32 hex>` |
| KN object IDs | Opaque UUIDv7, minted by the deployment's identity journal | `uuid` | `kn:<uuid>` |
| Identity journal event IDs, and the version, match, and change-set IDs that projections copy from them | Journal hash link, over the event projection that `src/kn/identity/events.py` defines, unchanged | 32 bytes | 64 lowercase hex, as today |
| Human verification and review decision IDs and predecessors | Journal hash link | 32 bytes | 64 lowercase hex |
| Archive record and fetch IDs | Archive identity, name-based UUIDv5 | `uuid` | `urn:uuid:<uuid>` |
| Staged book import fetch references, today `book-package:<identity>` | Content key of a registered staged-fetch kind, keyed by the package snapshot identity | `uuid` | `<label>-<32 hex>` |
| Review target versions and policy digests | Version digest | 32 bytes | 64 lowercase hex |
| Payload, member, code, contract, profile, configuration, approval target, and seed file digests, and pinned producer contract digests | Integrity digest | 32 bytes | 64 lowercase hex |
| Identity digests kept beside keys whose identifying fields are not stored | Identity digest `D` | 32 bytes | 64 lowercase hex |
| Source, field, contract, and dataset IDs | Logical identifier | text | unchanged |
| SATCOM row IDs, InvenTree primary keys, book-ocr native IDs, DOIs, part numbers | Producer-native identifier, qualified by source | native type | unchanged |

A fetch reference column accepts exactly two forms: an RFC-variant UUIDv5 archive fetch ID, or an
RFC-variant UUIDv8 of the staged-fetch kind. Its generated check names both. In a lake it is
unannotated `fixed[16]` with the same union validation.

## KN kinds and recipes

KN registers one kind per content-keyed record type in its range. It does so through a registry
extension that kn-ontology validates together with every other allocation, and the result is
pinned as a registry snapshot. Each recipe registers the complete mapping from `kn.fieldId` to a
canonical member name. A field ID such as `evidence.aliases.claim_key` is not a canonical name. The
compiler refuses duplicate canonical names and missing or ambiguous field bindings. Each recipe also
declares types, normalizers, collection kinds, references with their scope, and the attribute
policy.

A recipe that embeds a fetch reference declares a discriminated union of two alternatives:
kn-ontology's `archive` type with the prefix `urn:uuid:` for an archive fetch ID, and a reference to
the staged-fetch kind. The `archive` type accepts only the lowercase `urn:uuid:<uuid>` form of an
RFC-variant UUIDv5 and refuses every other spelling, version, or variant as `type.union`, so KN adds
no check of its own. A recipe that embeds an archive record ID uses the same type. A registry with an
`archive` recipe declares schema `kn-ontology.key-registry` `1.1.0`, which kn-ontology `3.1.0` and
later read.

`Record.key` in `src/kn/evidence/records.py` currently hashes every column except the `FIRST_SEEN`,
`MUTABLE`, and omitted-null sets. That rule is replaced, because a new or renamed column would change
keys. The [reviewed recipe list](../impl/current/data-contracts/keys.md#key-registry) has one entry per
kind.

A kind uses layout T only under the specification's eligibility rule. Its recipe must hold a
required, independently identifying instant, such as `fetched_at`, whose exact value is retained and
immutable. Replay reuses it, and a correction creates a new key with a correction relation. The
registration records peak-day volume and a lifetime collision budget. Processing time never stands
in for the instant. Every other kind uses layout P. A key input names an embedded KN ID as
`kn:<uuid>`, a content key by its text form, and a digest as hex. A record that embeds another key
is derived after it, in dependency order, within one transaction.

Identifying decimals use the specification's exact grammar through one formatter that never
rounds, described under [identifying decimals](../impl/current/data-contracts.md#identifying-decimals).

## Meaning independent of keys

No KN decision compares keys, directly or indirectly. A key only fixes the order of output. Evidence,
supply, review and identity code decide ties by these rules:

| Decision | Rule |
| --- | --- |
| Correction successors of one claim | Every branch head counts, and the earliest start retires the predecessor |
| Claims of equal rank, review and data time | The declared tie-break over what the claims state, then journal position, in `src/kn/evidence/ties.py` |
| Supply readings or declared origins at one observed time | Equal content agrees, and different content is a conflict |
| Preceding claim of a record version | The version's only claim for the field or set member; several are refused |
| Record versions at one time | The version text where the source declares an order, then journal position |
| Exported statements of one field and condition set at one time | A value, then a missing reason, then an empty statement; different values, or different reasons without a value, are a reported conflict |
| Readings of one object field under several condition sets | The reading without conditions, otherwise none; those left out are reported |
| Statements of one field and fetch time in one package | The strongest is current; different values, or different reasons without a value, are refused |
| Captures of one instant | Batch key, then the order of the commit in the batch |
| Equally scored views of one match candidate | A view that disagrees on a discriminating attribute, then the compared values without KN IDs, then the record journaled first |

The fixtures in the `test_*key_independence.py` files and `test_capture_order.py` give the
same outcomes under any key scheme. Those outcomes are the key-independent baseline that
`compact-key-adoption` compares against.

## PostgreSQL

The contract compiler generates these structures from the declared roles:

- `uuid` for content keys, operation keys, opaque IDs, and archive IDs. Digests and hash links are
  `bytea` with a length check of 32.
- A B-tree primary key or unique index on every content key. The unique constraint that
  `ON CONFLICT` uses is not deferrable.
- Key checks over `uuid_send` bytes, which test the kind code `(byte0 << 4) | (byte1 >> 4)`, the
  exact version, and the RFC variant:
  - a required column is `NOT NULL` with `CHECK ((valid_key(value)) IS TRUE)`;
  - an optional column has `CHECK (value IS NULL OR (valid_key(value)) IS TRUE)`, as
    `evidence.canonical_facts.claim_key` needs;
  - opaque IDs require version 7, and mixed columns accept exactly their declared union.
- Foreign keys for references within one contract. The generated DDL already has them on 64-hex
  text, for example from `evidence.aliases.claim_key` to `evidence.claims`. Every reference gets one
  unless the contract records why its target can be absent, such as a reference into the raw
  archive or a journal.
- No key inside free JSON. Review candidates and identity projection payloads hold candidate keys in
  canonical JSON today. Each such reference moves to a typed association table, or its recipe
  declares the nested reference and ingestion validates it recursively.

Writes stay idempotent. A writer validates and derives the canonical identity before inserting, and
runs `INSERT ... ON CONFLICT DO NOTHING`. It reads the visible authoritative row under its declared
isolation protocol and protects that row from concurrent replacement until the comparison finishes.
It then compares canonical identities, never raw column spelling. Different identities raise the key
conflict and fail the batch atomically. Equal identities apply the kind's attribute policy. A
serialization failure or a vanished conflicting row retries the whole transaction. Set-based batch
writes replace the per-row insert and select of `write_row` where the evaluation shows the gain.
They keep the check, including for duplicates within one batch.

Physical choices beyond that are gated by measurement:

- An authoritative table is unpartitioned, or partitioned directly on its key column, so its primary
  key contains the partition key.
- A layout T table that passes a declared size gate is range-partitioned on its own key by month.
  Bounds come from `B(k, d) = ((k << 16) + d) << 100`, and partitions cover every admitted
  late-arrival day. Lookups and foreign keys then use the key alone and prune to one partition. A
  cold partition can be reindexed to repack pages that random inserts within a day leave half full.
- A history table may be partitioned by time while it references an unpartitioned identity table.
- A table referenced by many rows may add an internal `bigint` identity for those references when
  `internal-surrogate-evaluation` admits it. The surrogate never leaves the contract, and the
  content key stays unique.
- A full rebuild may load a table before creating its indexes, since building an index from sorted
  input avoids the random-insert cost of hash keys.

## Lake files

- **Fetch ledger.** The Parquet fetch ledger stores record and fetch IDs as unannotated 16-byte
  fixed values and digests as 32-byte fixed values. They replace the text columns, and
  `kn raw reindex` rebuilds the ledger from the archive. Archive-only and ledger-backed replay agree.
- **Replay order.** Archive and ledger replay order by capture time, then batch key, then the order
  of the commit in the batch. A rebuild
  replays batches of different sources in the order in which the identity journal recorded their
  loads, and batches of one source at one instant too. It reports such batches when the journal does
  not name them. Archive IDs never decide precedence, partition ranges, or winners.
- **Iceberg.** An Iceberg table, when KN adopts one, follows the specification's storage profile and
  lake publication protocol. Keys use `uuid` once the engine matrix passes, otherwise unannotated
  `fixed[16]`. Archive IDs are `fixed[16]`, digests are `fixed[32]`, and the content key is the
  identifier field. A layout T table is partitioned by `day()` or `month()` of the kind's time
  field. A lookup that needs pruning supplies that time predicate as well as the key. A large
  layout P table uses `bucket(N, key)` with Iceberg's own Murmur3. Files are sorted by key, with
  bloom filters on looked-up key columns where readers support them.
- **Publication.** Lake publication pins its base and reference, rights, and suppression snapshots,
  and stages per writer. It collapses identical duplicates, rejects conflicting ones, and commits
  through a serialized writer or a conditional commit on the validated base. No two live
  authoritative rows share a key. Before publishing, validation reports:
  - conflicting duplicate keys;
  - references to missing keys;
  - keys of a kind the column does not accept;
  - layout T keys whose day disagrees with their time field.
- **dbt marts.** A dbt mart may add build-local integer surrogates for joins. They are never stored
  outside the build, and dashboards filter by text-form keys or labels.

## Interfaces

- JSON exports, API payloads, and logs carry the text forms. JSON Schema generates one alternative
  per accepted kind, which fixes the label, length, kind digits, version digit, and variant digit,
  never `format: uuid`.
- Elasticsearch uses `keyword` fields holding the text form.
- Avro uses a named `fixed` of 16 per kind for keys and a named `fixed` of 32 for digests.
- The interchange contract carries claim provenance as a reference with the producer instance, the
  claim key and the record version. Import keeps another producer's key as that producer's, and
  never derives it from the receiving node's local claim.
- Commands accept the text form only. A 64-hex key or a displayed abbreviation is refused as input.
  Human lines drop informational digests and show a 12-character prefix where an operator
  compares a snapshot by eye; `--json` keeps the full value. See
  [data contracts](../impl/current/data-contracts.md#contract-lint-and-toolchain) and
  [InvenTree exchange](../impl/current/inventree-exchange.md#api-schema-registry).

## Identity writers

The deployment's identity journal is the single minting authority for KN IDs. It computes UUIDv7
milliseconds by exact integer arithmetic from the declared UTC minting instant and refuses negative
or unrepresentable values. It never reuses an issued ID and keeps IDs from one millisecond distinct.
No order or decision depends on UUIDv7 order; the journal's durable sequence defines event order.
Every minted ID keeps its value. See
[durable journal and minting](../impl/current/object-identity.md#durable-journal-and-minting).

Two KN nodes derive equal content keys only when the full canonical identifying input is equal,
including embedded KN IDs, source identities, provenance, and identifying instants. Independently
minted KN IDs or separate captures can give different keys to observations of the same underlying
content until identity resolution binds them.

## Durable inputs

KN has no release and no data to keep, so it changes its identifiers in place:

- One key scheme exists at a time. No crosswalk, migration tool, codec or reader of the 64-hex keys
  is written, and no stored decision is translated.
- A journal, exchange ledger or package that cites a 64-hex key is refused with an error that names
  it. A development deployment starts new journals, exports its packages again, and rebuilds its
  database.
- Archive objects keep their bytes, and archive record and fetch IDs keep their values, because the
  switch does not change their format. KN IDs keep their form.
- Book packages are read at schema `3.0.0` only. The owner writes any other package again from its
  recovery run. Its concepts, terms, mappings, and documents have new keys, so it is imported as a
  new package and every proposal is classified again.
- The scheme namespace in `src/kn/books/schemes.py` uses the first 16 hex digits of the source
  checksum. book-ocr registers no kind for a source, so it changes to the key of a KN kind.
- A withdrawn claim kept by `src/kn/engine/claim_withdrawals.py` without its full content keeps its
  stored key. Suppression works on that key, and no other key is derived from it.
- The registry snapshot digest is recorded with the installed contracts. KN's registry extends the
  core registry and book-ocr's kinds, so it is a verified superset of a book package's snapshot. A
  package carries only that snapshot's digest. KN therefore keeps the reviewed manifest, which
  book-ocr publishes as `registry/key-registry.json`, in its own resources, reads it by the pinned
  digest, and refuses any other digest until it is reviewed.

This holds until the first release. After it, a change of key scheme is a reviewed migration under
the [release phase](spec.md#development-and-release-phases) rules.

## Corner cases

The coverage matrix in `compact-keys-implementation-audit` maps these rows, and the shared rows of
the specification that KN owns, to tests.

| Case | Required behavior |
| --- | --- |
| Two rebuilds from the same archive and journals | Identical keys, rows, and decisions |
| A rebuild under an incompatible registry snapshot | Refused, never a silent difference |
| A book package under another registry snapshot | Refused until KN reviews and keeps that manifest; a compatible one is then accepted |
| A book document whose key does not derive from its part and text | Refused before staging |
| Two `NUMERIC(38,18)` values that differ in the 38th digit | Different keys |
| Two corrections recorded at the same instant | The declared rule or an explicit conflict decides, never the key |
| Values `0, 1, 2` with tolerance 1 in candidate grouping | Grouping invariant under key substitution |
| Several claims of one record version for one field | Refused by name; no key order picks one |
| Two KN IDs merged | Claim keys keep the KN ID they were derived with; reads follow the redirect |
| Evidence withdrawn, then the same content captured again | The new capture derives its own keys and stays ineligible until every applicable suppression scope allows it |
| A purged claim without full content | Keeps its stored key; no other key is derived from it |
| A claim key from another producer in an interchange package | Kept as that producer's reference |
| A `local-only` book claim and an unrestricted export | Neither the claim nor its key is exported |
| An exchange operation retried unchanged | Same operation key; the ledger resumes it |
| An exchange operation with a corrected payload | Same operation key, new payload version; the old approval is stale |
| An InvenTree part bound to a KN object | The binding holds the KN ID and the native InvenTree key, never a derived key of the part |
| A SATCOM table row | Native textual IDs and composite keys stay as imported |
| An optional key column holding NULL | Accepted |
| A reference column given a key of another kind | Refused by the generated check, or by validation in a lake |
| A staged book import and an archive-backed import | Two fetch reference forms, both accepted by the column check |
| A 64-hex key in a journal, ledger, package, or command input | Refused with a named error |
| A review whose target text changed | Stale |
| A layout T table partitioned by month | Primary key and foreign keys on the key alone; the last day routes without wraparound |
| Archive IDs in the fetch ledger | Equality only; no precedence rule uses them |
| Two sources with one native ID | Distinct qualified IDs and distinct content keys |
| A book package of another schema version | Refused; written again from its run |
| An archive fetch ID in upper case or of another UUID version, in key input | Refused by the recipe's `archive` type (`type.union`) |
| Two concurrent writers of conflicting records | One row and one reported conflict |
