# Identifier Design

This page is normative for KN. It applies the kn-ontology `3.0.0` identifier specification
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

`Record.key` in `src/kn/evidence/records.py` currently hashes every column except the `FIRST_SEEN`,
`MUTABLE`, and omitted-null sets. That rule is replaced, because a new or renamed column would change
keys. `compact-key-contract` produces the reviewed recipe list, one entry per kind.

A kind uses layout T only under the specification's eligibility rule. Its recipe must hold a
required, independently identifying instant, such as `fetched_at`, whose exact value is retained and
immutable. Replay reuses it, and a correction creates a new key with a correction relation. The
registration records peak-day volume and a lifetime collision budget. Processing time never stands
in for the instant. Every other kind uses layout P. A key input names an embedded KN ID as
`kn:<uuid>`, a content key by its text form, and a digest as hex. A record that embeds another key
is derived after it, in dependency order, within one transaction.

Identifying decimals use the specification's exact grammar. `decimal_text` in
`src/kn/supply/rows.py`, `src/kn/interchange/export/render.py`, and `src/kn/evidence/lineage.py`
call `Decimal.normalize()`. It rounds at the context precision of 28 digits, so two distinct
`NUMERIC(38,18)` values can share a key. `exact-decimal-key-input` freezes the current codecs for
history first, then adds one exact formatter.

## Meaning independent of keys

No KN decision compares keys, directly or indirectly. These current uses decide meaning from keys
and are replaced by `key-independent-tie-breaks`:

| Code | Use of the key |
| --- | --- |
| `src/kn/evidence/supersession.py` | Correction successor by `(recorded_at, key)` |
| `src/kn/supply/series.py`, `src/kn/supply/declarations.py` | Current reading and declaration by `(observed_at, key)` |
| `src/kn/evidence/candidates.py` | Candidate order ending in the claim key, used while building tolerance groups |
| `src/kn/identity/tracking/writer.py` | Preceding claim by `ORDER BY claim_key LIMIT 1` |
| `src/kn/identity/tracking/changes.py`, `src/kn/identity/tracking/delivery.py` | Version order by text, with the fetch ID as the fallback version |

Historical outcomes that depended on these orders are inventoried before re-keying. A verified
decision is kept through its recorded order or a migration binding. An outcome without independent
evidence becomes an unresolved historical conflict. Migration equivalence compares against the
reviewed key-independent baseline and reports departures from the original outcomes separately.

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
  fixed values and digests as 32-byte fixed values, in a new ledger version. The reader keeps reading
  the current text version. Archive-only and ledger-backed replay agree before and after the
  upgrade.
- **Replay order.** Archive and ledger replay order by `(fetched_at, fetch_id)` today. Archive IDs
  never decide precedence, partition ranges, or winners. The historical codec may reproduce that
  enumeration for compatibility, and new replay order uses a declared capture order with explicit
  tie handling.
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
- Interchange `0.2.0` carries claim provenance as a discriminated reference with these fields:
  - the producer instance;
  - the identifier codec, legacy or registered;
  - the identifier;
  - the record version.

  The `0.1.0` upgrade keeps a legacy provenance reference losslessly and unresolved. A verified
  producer-scoped crosswalk may translate it. Import never derives an originating producer's claim
  key from the receiving node's local claim.
- Commands accept the text form. During migration they also accept a legacy 64-hex key that the
  crosswalk resolves; any other legacy input is refused with an error code that names it as legacy.
  Human output follows `digest-display-policy`, and a displayed abbreviation is refused as input.

## Identity writers

The deployment's identity journal is the single minting authority for KN IDs. It computes UUIDv7
milliseconds by exact integer arithmetic from the declared UTC minting instant and refuses negative
or unrepresentable values. It never reuses an issued ID and keeps IDs from one millisecond distinct.
No order or decision depends on UUIDv7 order; the journal's durable sequence defines event order.
`new_id` in `src/kn/identity/journal.py` multiplies a float, which turns 1.001 s into 1000 ms and a
pre-1970 instant into 0. `uuid7-integer-timestamp` fixes it, and every minted ID keeps its value.

Two KN nodes derive equal content keys only when the full canonical identifying input is equal,
including embedded KN IDs, source identities, provenance, and identifying instants. Independently
minted KN IDs or separate captures can give different keys to observations of the same underlying
content until identity resolution binds them.

## Journals and migration

KN migrates by the specification's stages, and keeps every historical record verifiable:

- Trusted journals and archive objects keep their bytes, identifiers, and codecs. Each journal is
  verified with its historical codec before any record is translated, and new entries cite new keys.
- Embedded legacy identifiers are inventoried, including withdrawal receipts, set-item hashes,
  source-record identities, and journal payload references. Each is translated through a scoped
  crosswalk or interpreted by a historical adapter.
- The first rebuild under the new registry derives each record's legacy and new keys from the same
  content where the original identifying material exists. Records whose input embeds a changed key
  are re-derived along the whole chain.
- Each crosswalk entry has the specification's fields and status, and a verified key where it
  resolves. Some identities cannot be reconstructed: a purged claim kept by
  `src/kn/engine/claim_withdrawals.py` without its full content, a set-item key in historical identity
  events whose values are gone, and a foreign interchange claim key without its identifying fields.
  Each such identity keeps its legacy representation with a status, and an unresolved dependency
  blocks every new key that needs it. Suppression and reference resolution work on those legacy
  identities without recovering purged content.
- Decisions keep their effect only through migration bindings with a registered equivalence
  verifier. That covers reviews, human verification decisions, exchange approvals, and bindings.
  Anything else turns stale; no approval is recomputed. A corrected exchange payload keeps its
  operation key but gets a new payload version, so an approval bound to the old payload is stale.
  Receipts are accepted only for the exact payload version attempted.
- Migration acceptance compares claims, selections, winners, conflicts, supersession paths, review
  outcomes, lineage, identity assignments, and exchange bindings against the reviewed
  key-independent baseline.
- Book packages are read by their own pins under a historical compatibility matrix: schema `2.0.0`
  from book-ocr `1.0.0` with kn-ontology `1.0.0`, which KN pins today; schema `2.1.0` from book-ocr
  `2.0.0`; and `3.0.0`. Book proposals and decisions migrate through the kn-ontology and book-ocr
  migration tools.
- The scheme namespace in `src/kn/books/schemes.py` uses the first 16 hex digits of the source
  checksum. It changes to a registered key of the source, and the old namespace maps through the
  crosswalk.
- KN IDs and archive record and fetch IDs keep their values; their embedded dependencies still go
  through the crosswalk.
- The registry snapshot digest is recorded with the installed contracts. A reader accepts a verified
  compatible superset, such as a book package's snapshot, and an incompatible snapshot is a
  migration.

## Corner cases

The coverage matrix in `compact-keys-implementation-audit` maps these rows, and the shared rows of
the specification that KN owns, to tests.

| Case | Required behavior |
| --- | --- |
| Two rebuilds from the same archive and journals | Identical keys, rows, and decisions |
| A rebuild under an incompatible registry snapshot | Reported as a migration with a crosswalk, never a silent difference |
| A book package pinned to a compatible superset snapshot | Accepted after verification |
| Two `NUMERIC(38,18)` values that differ in the 38th digit | Different keys |
| Two corrections recorded at the same instant | The declared rule or an explicit conflict decides, never the key |
| Values `0, 1, 2` with tolerance 1 in candidate grouping | Grouping invariant under key substitution |
| A preceding claim chosen by key order | Replaced by a declared rule; historical outcomes bound or reported |
| Two KN IDs merged | Claim keys keep the KN ID they were derived with; reads follow the redirect |
| Evidence withdrawn, then the same content captured again | The new capture derives its own keys and stays ineligible until every applicable suppression scope allows it |
| A purged claim without full content | Legacy representation with a status; no new key fabricated |
| A foreign interchange claim key without a crosswalk | Kept as typed legacy provenance |
| A `local-only` book claim and an unrestricted export | Neither the claim, its key, nor its crosswalk entry is exported |
| An exchange operation retried unchanged | Same operation key; the ledger resumes it |
| An exchange operation with a corrected payload | Same operation key, new payload version; the old approval is stale |
| An InvenTree part bound to a KN object | The binding holds the KN ID and the native InvenTree key, never a derived key of the part |
| A SATCOM table row | Native textual IDs and composite keys stay as imported |
| An optional key column holding NULL | Accepted |
| A reference column given a key of another kind | Refused by the generated check, or by validation in a lake |
| A staged book import and an archive-backed import | Two fetch reference forms, both accepted by the column check |
| A legacy 64-hex key in command input | Resolved through the crosswalk, or refused with an error code naming it as legacy |
| A review whose target text changed during migration | Stale; not carried over |
| A layout T table partitioned by month | Primary key and foreign keys on the key alone; the last day routes without wraparound |
| Archive IDs in the fetch ledger | Equality and the historical enumeration only; no new precedence rule uses them |
| Two sources with one native ID | Distinct qualified IDs and distinct content keys |
| A `2.1.0` book package | Read by its own pins and migrated with a status per identifier |
| Two concurrent writers of conflicting records | One row and one reported conflict |
