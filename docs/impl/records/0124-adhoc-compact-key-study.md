# Compact Key and Digest Study

## Work contract

Direct request (2026-12-19). SHA-256 values appear as row keys, references and integrity values
throughout KN: evidence provenance, installed-contract checks, interchange packages and pinned
book-ocr digests all store the full 64-character value. Investigate whether serial numbers can
replace them to make database indexes more effective and reduce resource use. book-ocr may be
refactored for compatibility if needed. Propose a solution and a recommendation. If a serial
approach makes sense, add plan tasks to refactor the digest and index system.

Follow-ups from the owner during the study:

- The `kn contract lint` and `kn contract compile --check` human lines print every contract
  digest. For the current 12 contracts a 4-character prefix is unique. A Git-style 12-character
  prefix would cut the two golden lines in `tests/e2e/fixtures/cli.json` by about 1.2 KB.
  Dropping the digest from the human line shrinks them further, and `--json` keeps the full value.
- A serial-number approach can be preferable. Investigate it and suggest the best approach.
- (2026-12-20) Continue the digest design. If book-ocr needs refactoring as well, update the
  specification and plan in the book-ocr repository.
- (2026-12-20) Identifier size is about database index effectiveness and clear cross-reference
  integrity as well as bytes. kn-ontology is the core of the whole system, so start the
  refactoring there for an integral KN system. Update the kn-ontology and book-ocr
  specifications; those two repositories are refactored first.
- (2026-12-20) Data structures and integrity decide the robustness of a data-intensive system, and
  changes after release are costly. Audit the identifier design against big-data practice
  (PostgreSQL, Iceberg, small indexes), describe it precisely in the specifications of all three
  repositories, get a second opinion from the Codex `gpt-6.3-astra` model, and cover every corner
  case with a use case. The final design must have no bugs.

This study changes no code. It adds plan tasks and keeps its measurements.

## Inventory

- One canonical helper derives most content digests: `digest()` in `src/kn/review/model.py` hashes
  canonical JSON with SHA-256, and `content_version()` in `src/kn/review/targets.py` keys every
  evidence `Record` (`src/kn/evidence/records.py`). The interchange ledger has its own copy in
  `src/kn/interchange/ledger/keys.py`. There are 34 `hashlib.sha256` call sites under `src/kn/`.
- The 64-hex format is validated by at least 15 separate definitions, including `Digest` in
  `review/model.py`, `archive/model.py` and `sources/seeds.py`, `Sha256` in `supply/rows.py`,
  `DIGEST_PATTERN` in `interchange/schema.py`, and regular expressions in `books/contract.py`,
  `semantic/policies.py`, `engine/checkpoints.py` and `interchange/ledger/`.
- The registered contracts have 1604 columns and 227 primary-key columns, 219 of them text.
  95 column descriptions name a SHA-256 or digest value. 23 of those are primary keys and 5 more
  are indexed: 16 in `kn.core.evidence` and 12 in `kn.core.supply`. Referencing columns such as
  `claim_key` carry the same 64 characters without saying so.
- KN IDs are UUIDv7 and archive record and fetch IDs are `urn:uuid:` UUIDv5, all stored as text
  (37 and 46 bytes) instead of the 16-byte PostgreSQL `uuid` type.
- The database uses the builtin `C.UTF-8` collation, so text keys already compare bytewise. The
  cost of the current keys is their width, not collation.

Each value has one of five roles, and each role needs a different answer:

| Role | Examples | Leaves PostgreSQL? |
| --- | --- | --- |
| Integrity digest | Archive payloads, package files, installed contract digests, code, policy and profile digests, approval targets, seed files, InvenTree schema snapshots, book-ocr pins | Yes: files, manifests, receipts, release notes |
| Hash-linked journal identity | Human verification decision IDs and predecessors, review decisions, exchange ledger entries | Yes: `$DATA_DIR/decisions/`, exchange ledger |
| Content row key | `claim_key`, `evidence_id`, `confirmation_id`, `fact_key`, supply observation IDs, review item IDs | Yes: journals, packages (`claim:<key>/<field>`), review commands |
| Opaque UUID | KN IDs, archive record and fetch IDs | Yes |
| Source-native ID | SATCOM textual IDs and composite keys | Yes, preserved as received |

## Measurements

Local PostGIS 18.7 container, `shared_buffers` 128 MB. Session temporary tables only, dropped at
session end. One parent table of 1,000,000 keys derived from SHA-256 and a child table of
3,000,000 random references. Single runs with no paired protocol, so treat the numbers as
indicative. Scripts and outputs are under `$DATA_DIR/perf-keys/key-width-20261219T213811Z/`.

The third run keeps every index during load, as the loader does:

| Layout | Parent heap + indexes | Child heap + index | Child load (3M) | Parent load (1M) |
| --- | ---: | ---: | ---: | ---: |
| Text, 64 hex (current) | 96.5 + 119.4 MiB | 289.4 + 143.2 MiB | 19.0 s | 8.0 s |
| `uuid`, first 128 bits of the SHA-256 | 49.8 + 37.7 MiB | 126.7 + 65.7 MiB | 7.4 s | 4.7 s |
| `bigint` identity serial with a unique `uuid` natural key; children store the serial | 57.4 + 59.2 MiB | 103.7 + 41.8 MiB | 2.5 s, including the natural-to-serial lookup | 5.4 s |

The first run builds the child indexes after load and adds two layouts. `bytea` (all 32 bytes)
gives 65 + 73 MiB for the parent and 196 + 75 MiB for the child. A `bigint` serial with a unique
`bytea` digest gives 73 + 95 MiB for the parent: it needs an extra unique index on the natural
key, so it is larger than `uuid` alone. Two runs of 200,000 random point lookups took 0.91/0.78 s
for text, 0.73/0.71 s for `bytea`, 0.60/0.61 s for `uuid` and 0.68/0.57 s for `bigint`. Reading
the children of 200,000 parents by natural key took 1.35/1.27 s with `uuid` (one hop) and
1.49/1.04 s with the serial (two hops): equal within noise.

Bytes per row in the local development database (`share-run.txt`):

| Table | Rows | Average row | Identifier text | 64-hex values |
| --- | ---: | ---: | ---: | ---: |
| `space.satcom_rows` | 12755 | 829 B | 65 B | 65 B (8%) |
| `system.dataset_rows` | 12755 | 840 B | 78 B | 65 B (8%) |
| `space.evidence_claims` | 5392 | 540 B | 129 B (24%) | 65 B |
| `space.parameter_gaps` | 1590 | 183 B | 113 B (62%) | 65 B |

The `evidence`, `supply` and `identity` schemas are empty locally, so their share could not be
measured here. The whole evidence schema occupies 344 kB today. The saving grows with data volume
and is negligible at the current size.

Interpretation:

- Moving from 64-hex text to a 16-byte `uuid` cuts key indexes about 3 times, parent tables about
  2.5 times and reference tables about 2.2 times, and loads references about 2.5 times faster. Wide
  rows gain only their key share: about 8 to 25 percent of the heap. Narrow link tables gain most.
- An internal serial costs about 30 bytes per parent row compared with `uuid` alone, because the
  natural key keeps its unique index. It saves about 16 bytes per reference row. Above about two
  references per parent it uses less space, and in this run it loaded references about 3 times
  faster than `uuid` because the integers are narrower and the index stays smaller.

### Locality and lake measurements

Measured on 2026-12-20, in session temporary tables on the same server: 5M rows with a `uuid` primary
key, 128-bit keys derived from SHA-256 (`locality-*.sql`, `bucket.sql`).

| Insert order | `temp_buffers` 8 MB (index larger than buffers) | 2 GB (index fits) | Index |
| --- | ---: | ---: | ---: |
| Random hash keys | 29.4 s | 9.2 s | 203 MB |
| Same keys sorted | 2.9 s | 2.8 s | 158 MB |
| PostgreSQL 18 `uuidv7()` | 3.0 s | 2.9 s | 158 MB |
| `bigint` identity plus a unique random `uuid` | 31.9 s | 12.7 s | 315 MB for both indexes |
| Day-bucketed keys, arriving by day, random within a day | 5.2 s | not run | 208 MB |

A serial surrogate does not help the keyed table itself, because its unique `uuid` index still
receives random inserts. Day-bucketed keys recover most of the insert speed. The index stays as
large as with random keys, because inserts within a day are random, so a cold partition is
reindexed to repack it.

Parquet with pyarrow, 2M keys (`parquet_keys.py`, `parquet-run.txt`):

| Representation | Bytes per key, zstd | Bytes per key, snappy |
| --- | ---: | ---: |
| 64-hex text | 34.3 | 65.9 |
| UUID text | 17.6 | 31.8 |
| `c-<32 hex>` text | 15.3 | 28.8 |
| 16-byte fixed binary | 16.2 | 17.1 |
| int64 serial | 3.0 | 6.1 |

zstd shrinks hex text towards the 16 bytes of entropy at rest. Memory, hashing and joins still
pay the full text width, and snappy does not compress hex. Row groups read per key lookup, out of
32: 32 for random keys in arrival order, 1.5 for day-bucketed keys in arrival order, and 1.0 after a
sort rewrite.

The scratch reference implementation (`knkey_reference.py`) checks the bit layout and both layouts'
version and variant bits. In 20,000 sampled pairs, signed and unsigned comparisons disagreed 0
times for scheme keys and UUIDv7 values, and 10,114 times for UUIDv5 values.

## Serial numbers as identifiers

A database sequence value depends on insertion order and database history. It cannot be the
identity of anything that leaves PostgreSQL or must survive a rebuild:

- The [evidence model](../../design/spec.md#evidence-model) requires deterministic claim keys,
  so a rerun of the same raw record creates no duplicate. Decisions survive a rebuild. The
  [replay boundary](../../design/spec.md#replay-and-publication-boundaries) gives every record
  the KN ID it received the first time, and a restored archive replays with the same IDs. A
  rebuild also applies the current rights, withdrawal and purge records, so it loads a different
  set of rows than the original runs did, and serial numbers would shift.
- Keys leave the database. Human verification and review journals under `$DATA_DIR/decisions/`
  cite claim keys and content digests. Interchange packages cite `claim:<key>/<field>`
  (`src/kn/interchange/export/query.py`). The exchange ledger and its accepted `vl-itree`
  receipts cite claim keys. Every one of these would need a persisted digest-to-serial map, and
  that map would itself need replay.
- Idempotent writes still need the natural key. `write_row` (`src/kn/evidence/store.py`) inserts
  with `ON CONFLICT DO NOTHING` and then compares the stored content. The natural key keeps its
  unique index whether or not a serial is added.
- The [contract rule](../../design/spec.md#data-contracts) keeps keys within one contract.
  Contracts refer to each other only by stable field IDs and KN IDs.

A deterministic 64-bit key (8 bytes, serial-sized) was also rejected. Two random keys collide with
probability about n^2/2^65: roughly 3e-4 at 100 million keys and 3 percent at one billion. An
untrusted source could craft a collision with about 2^32 work. `write_row` would refuse the batch,
so whole-batch stop becomes a denial of service. Resolving collisions with a counter would make
keys depend on order again.

Serial numbers still fit inside the database. A `bigint` surrogate that never leaves one contract
can be renumbered by every rebuild without harm, as long as all exports, journals and
comparisons use the natural key. It is the smallest reference representation, and it suits two
places best:

- reference tables under high fan-out parents within one contract, such as confirmations,
  supports, translations and selection outcomes under `claims`;
- small dictionaries of integrity digests repeated on every row, such as the code and contract
  digests on each evidence record.

## First recommendation

This was the recommendation before the audit. The [final design](#final-design) supersedes items 1
and 4 where they differ.

1. **Content row keys: compact, deterministic and kind-tagged, from one shared scheme.** The
   owner's follow-up moves the scheme into kn-ontology `3.0.0`; see
   [final design](#final-design). A key is an [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562)
   UUIDv8: a 12-bit kind code, then 110 bits of the SHA-256 of the same canonical content, with the
   version and variant bits set. Store it as PostgreSQL `uuid` and write it as
   `<label>-<32 hex>` in JSON and exports. Two random keys of one kind collide with probability
   about n^2/2^111, about 4e-16 at one billion keys. A collision between two crafted inputs costs
   about 2^55 work and only refuses those inputs. Matching an existing key takes a second
   preimage, about 2^110 work. `write_row` refuses different content under one key, so any
   collision fails loudly. A legacy 64-hex key whose input embeds no other key converts with a pure
   function: the kind code plus the first 110 digest bits. Many inputs embed another key (a
   confirmation embeds its `claim_key`), and that input changes when the embedded key changes form.
   The rebuild therefore derives a crosswalk from content, pairing each legacy key with its new key.
   Trusted journals and ledgers stay byte-for-byte unchanged and are read through it.
2. **Opaque UUIDs: native type.** Store KN IDs, archive record and fetch IDs, and other UUID values
   as `uuid` instead of text.
3. **Integrity digests and hash-linked journal identities: full SHA-256.** These detect drift and
   tampering, and several match an outside producer. Book-ocr pins are five published release
   digests compared at import, with no database rows or indexes. Installed contract digests are 12
   rows. Neither book-ocr nor these checks needs a change.
4. **Internal serial surrogates where measured.** Within one contract, add a `bigint` surrogate
   for a parent only when fixture fan-out and table volume meet a declared gate. Children store
   the surrogate, and generated views and exports expose the natural key. The same evaluation
   decides whether repeated integrity digests move to a dictionary table or onto the run.
5. **Human output.** Drop informational digests from human lines and keep them in `--json`.
   Where an operator compares a snapshot by eye, such as InvenTree probe, capture and upgrade
   lines, show a 12-character prefix. Four characters is unique for the 12 contracts today, but
   `kn.system.ingestion_state` (`30561830...`) and `kn.core.identity` (`30574ce3...`) already share
   three. A prefix still changes every golden line when a contract changes, and dropping the
   digest does not. Identifiers that an operator types back as input keep their full value, so no
   prefix resolution is added.
6. **Timing.** Change keys before the development baseline freezes at
   `development-model-baseline` and the release. Afterwards every keyed table, journal and package
   format needs a versioned migration.

A full 32-byte `bytea` digest is the fallback if review rejects truncation. It needs no
cryptographic argument and is about 40 percent smaller than text, but it is twice the size of
`uuid`.

## book-ocr and kn-ontology

KN consumes book-ocr knowledge packages through pinned contract digests and never imports
book-ocr at runtime (`src/kn/books/contract.py`). The values a package carries fall into the
same roles:

- **Integrity digests, kept in full.** These are the manifest's member SHA-256 values, the source
  scan checksum, the contract schema digests that KN pins, and the configuration and grammar
  digests. KN verifies every member against the manifest (`src/kn/books/package.py`). Its
  snapshot identity hashes member names and digests, never the ZIP container
  (`snapshot_identity` in `src/kn/engine/packages/files.py`).
- **Source-native identifiers, left unchanged by the KN plan.** KN qualifies each book identifier
  as `book-ocr:<source sha256>:<native id>` (`src/kn/books/schemes.py`) and cites evidence by
  origin `urn:sha256:<source>`. KN derives its own evidence keys from them, so `compact-key-contract`
  needs nothing from book-ocr.
- **Identifier widths already differ.** Concept IDs are `c-` plus 16 hex digits within a per-book
  namespace, and document IDs are `book-` plus two 16-digit groups. Taxonomy mapping IDs are `m-`
  plus a full SHA-256, and entity nodes are `entity:` plus a full SHA-256. The ontology core
  derives these IDs and writes the SKOS Turtle: it moved to kn-ontology, which book-ocr pins at
  `v2.0.0` (`kn_ontology.taxonomy.match`, `kn_ontology.ontology.terms`, `kn_ontology.graph.skos`).

Package byte counts (`package-*-run.txt`), counting only lengths and 64-hex occurrences:

| Package | Members | Bytes | 64-hex share | Per-member DEFLATE level 6 |
| --- | ---: | ---: | ---: | ---: |
| Synthetic fixture from `book_ocr.testing` | 27 | 254,006 | 8.0% | 26,230 |
| Local multi-scan full-merged package (2026-12-12) under book-ocr's `DATA_DIR` | 3,317 | 85,135,165 | 1.7% | 7,136,124 |

In the real package, `ontology/book.ttl` is 1,498,728 bytes and 58.6 percent 64-hex. Each concept
IRI repeats `urn:book-ocr:ontology:<source sha256>:`, 10,729 times in total. A per-book Turtle
prefix would leave about 0.6 MB with the same IRIs. `manifest.json` is 24.8 percent member
digests, which is integrity data. The 55 MB `graph.json` is 0.2 percent 64-hex. Mapping and
entity IDs together are well under 1 percent of the package.

The first conclusion was that KN needed no book-ocr refactor, because KN treats book-ocr IDs as
source-native and the byte saving was about 1 percent of a package. The owner's follow-up
replaced it: index effectiveness and checkable cross-references across the whole system matter
more than bytes, so the scheme starts in kn-ontology and book-ocr follows (see
[final design](#final-design)).

The size lever is elsewhere. book-ocr writes the package as a stored ZIP with no compression
(`write_zip` in `book_ocr/knowledge_package/archive.py`). Its specification promises that the
same inputs give the same bytes, so KN's snapshot identity stays stable. Per-member DEFLATE
shrinks the real package 11.9 times, from 85.1 MB to 7.1 MB. The multi-scan release archive
then stores `knowledge.zip` uncompressed again, because it treats every `.zip` as already
compressed (`book_ocr/recovery/multiscan/release/archive.py`). KN's raw archive stores the
package blob as received.

KN's identity depends only on member bytes, so compression would not disturb `not_modified`.
Container bytes can still differ between zlib builds, for example zlib and zlib-ng. book-ocr's
"same bytes" promise and any approval bound to a container digest would have to move to the
manifest digest. That changes a book-ocr product promise and is left to the owner's decision.

## Final design

The normative texts are kn-ontology's `docs/design/identifiers.md`, KN's
[identifier design](../../design/identifiers.md), and book-ocr's specification section "Shared key
scheme". In short:

- **Roles.** Content key, operation key, opaque identifier (UUIDv7), archive identity, integrity
  digest, version digest, hash link, logical identifier, positional locator, and producer-native
  identifier. Every field declares one.
- **Recipes.** Each kind has an immutable recipe of typed, stable field IDs, projected explicitly.
  A new or renamed column never changes a key.
- **Canonical key bytes.** Compact, key-sorted, ASCII-escaped JSON with exact forms for every type.
  Decimals are never rounded. Floats, nulls, lone surrogates and NUL are refused.
- **Derivation.** `D = SHA-256(C)` and `H = SHA-256("kn-key/v1" || 0x00 || uint16_be(kind) || D)`.
  Layout P holds a 12-bit kind code below `0x800` and 110 bits of `H`. Layout T holds the kind
  code, a 16-bit Unix day equal to Iceberg's `day()`, and 94 bits of `H`. Layout T is only for
  append-heavy kinds whose recipe already holds a fixed UTC creation time.
- **Codecs.** The text form is `<label>-<32 hex>`. File names, member paths and IRIs are separate
  codecs, and references always carry the key.
- **Registry.** Ranges: kn-ontology `0x001` to `0x0FF`, book-ocr `0x100` to `0x1FF`, KN `0x200`
  to `0x3FF`, tests `0x7F0` to `0x7FF`. `0x000` and `0x800` and above are never assigned.
  Extensions are validated together. Artifacts pin the registry snapshot digest, and readers accept
  verified compatible supersets.
- **Integrity.** Typed references with accepted kinds, definite SQL checks, foreign keys within a
  contract, and one conflict rule at every boundary.
- **Meaning.** No decision, winner or order depends on a key value. A content revision and its
  occurrences in a history are separate identities.
- **Storage.** `uuid` in PostgreSQL. Iceberg uses `uuid` after an engine matrix passes, otherwise
  `fixed[16]`. Digests are 32 bytes. Archive UUIDv5 values are equality-only. Tables are partitioned
  only by values their key determines.
- **Migration.** Three modes (digest-compatible, reconstructible, unrecoverable), scoped crosswalks
  with statuses, verified migration bindings for decisions, semantic-equivalence acceptance, and
  migration tools in place of universal crosswalks.

Order of work: kn-ontology `key-scheme`, then book-ocr `shared-key-scheme`, then KN
`compact-key-contract` and `compact-key-adoption`. KN's `digest-display-policy` and the three KN bug
tasks can start now.

## Audit and second opinion

The owner's audit request led to three steps. First a self-audit with new measurements. Then a
review by Codex `gpt-6.3-astra` (read-only, `codex exec -s read-only`, 2026-12-20). Its brief and
result are under `codex/` in the evidence directory. Finally a second Codex pass on the final text.

Self-audit findings on the first written design:

| ID | Finding | Change |
| --- | --- | --- |
| A-1 | Pure hash keys insert randomly: 3.3 to 10 times slower, 28 percent larger index, useless lake min-max pruning | Layout T for append-heavy kinds with an identifying creation time |
| A-2 | Kind codes up to `0xFFF` allowed bit 0 to be 1, so Java's signed order would differ from byte order | Codes `0x001` to `0x7FF` only |
| A-3 | Canonical key bytes, kind evolution, text parsing, storage profiles, partitioning, privacy, tombstones, and registry pinning were unspecified | Specified in the identifier specification |
| A-4 | Legacy conversion was promised for keys that embed other keys | Restricted; crosswalk from content |
| A-5 | Entity notes in two vault profiles are named by digest | Listed as renamed in `3.0.0` |
| A-6 | KN object IDs carry a `kn:` prefix | Opaque text forms keep their owner prefix, also in key input |
| A-7 | UUIDv5 archive IDs disagree between signed and unsigned order | Equality-only |

Codex pass 1 confirmed the 16-byte UUIDv8, the kind code in the value, full integrity digests,
UUIDv7 object IDs, and the measured surrogate gate. It blocked a freeze until its blockers were
fixed. Its findings and their dispositions:

| Codex finding | Disposition |
| --- | --- |
| F01 canonical JSON underspecified; F02 `Decimal.normalize()` rounds identifying decimals | Adopted: closed canonical profile; exact decimal rule; KN bug task `exact-decimal-key-input` (verified: both 38-digit values become `12345678901234567890.12345679`) |
| F03 keys derived by enumerating columns | Adopted: explicit recipes of stable field IDs |
| F04 conversion promise too broad | Adopted: digest-compatible, reconstructible and unrecoverable modes |
| F05 writers merge by ID before any conflict check | Adopted: one conflict rule at every boundary; identity digest kept where fields are not |
| F06 `revision_of` cannot describe A, B, A | Adopted: book-ocr `bpub` publication occurrences and an explicit history input |
| F07 keys break semantic ties | Adopted: meaning rule; KN bug task `key-independent-tie-breaks` (verified in supersession and supply series) |
| F08 review migration by ID replacement | Adopted: historical verification and migration bindings |
| F09 citation rule contradicted code | Adopted: citations stay out of logical recipes but change artifacts whose bytes they change |
| F10 `label#sense` concatenation, positional IDs | Adopted: typed fields; positional semantics stated |
| F11 families missing from the inventory | Adopted: machine-checked inventory gate G1 |
| F12 labeled text versus JSON Schema `uuid` and Avro `uuid` | Adopted: patterns and named `fixed` |
| F13 key versus `.md` file name | Adopted: separate codecs |
| F14 package `2.1.0` exists | Adopted: readers for `2.0.0`, `2.1.0`, `3.0.0` |
| F15 SKOS scheme IRI and KN's 16-digit namespace | Adopted: source-specific scheme IRI; registered source key in KN |
| F16 missing roles: operation keys, version digests, event identities, `book-package:` fetch references | Adopted: roles and a staged-fetch kind (verified) |
| F17 SQL checks with null pass | Adopted: definite `IS TRUE` checks; also corrected this plan's false statement that no SQL constraint checks a reference |
| F18 references inside free JSON | Adopted: association tables or declared nested references |
| F19 concurrent publication | Adopted: one minting authority, compare-and-swap pointers, writer-specific staging |
| F20 engine ordering policy | Adopted: unsigned byte order; `fixed[16]` until the engine matrix passes |
| F21 suppression scopes and key leakage | Adopted |
| F22 UUIDv7 float milliseconds | Adopted: KN bug task `uuid7-integer-timestamp` (verified: 1.001 s gives 1000) |
| F23 file bytes and case-insensitive names | Adopted: UTF-8 with LF, case-fold collision checks |
| D3 kind outside the hash | Adopted: two-stage derivation; the author's packing reproduced Codex's vector `1232fde2-dc1a-8f3f-a0a8-4ab2a9804923` exactly |
| D5 keep uniform keys and get locality physically | Not adopted for append-heavy kinds. The measurements above show the cost of random order where an idempotency index must exist. Layout T applies only when the recipe already holds the time, which meets Codex's concern about adding time for partitioning. Codex re-examined this in pass 2 |
| Release gates G1 to G10 and the corner-case matrix | Adopted into the specification and the three plans |

Codex pass 2 reviewed the final text read-only and recomputed every vector independently. V1 to V7
and both bit tables matched with no mismatch. It reversed its D5 position and recommended keeping
layout T, with the corrections below. It approved freezing the 128-bit layouts, the two-stage
construction, the kind-code limit, and the text form. It withheld the full freeze until its findings
were fixed, and all of them were adopted into the three repositories:

| Pass-2 finding | Change |
| --- | --- |
| P2-01 a layout T key cannot be derived from `D` alone | Layout T derivation from retained material also needs the verified day |
| P2-02 U+007F written literally | Escaped as `\u007f`, which is what Python writes (verified) |
| P2-03, P2-04 `concept_label_v1` and Unicode stability | Exact steps checked against `ontology/terms.py`; normalizers pin their Unicode data and tables |
| P2-05 KN field IDs contain dots | Canonical member names mapped explicitly to `kn.fieldId` values |
| P2-06 kind-level acyclicity forbids predecessor chains | Instance-level acyclicity with declared same-kind predecessor fields |
| P2-07 positional `bdoc` keys can join unrelated histories | `segmentation_sha256` in the `bdoc` recipe |
| P2-08 publication history identity | Named histories (`history_id`), one root and head, compare-and-swap publication |
| P2-09 type aliasing | One declared type per field and discriminated unions |
| P2-10 positional senses | Positional identities include their context or a discriminator; reviews never move by ordinal |
| P2-11 registry pinning | Canonical registry snapshots with digests; verified compatible supersets |
| P2-12 purged, set-item, and foreign identities | Legacy representation with a status; no fabricated keys |
| P2-13 interchange `0.1.0` upgrade | Discriminated provenance references; lossless upgrade |
| P2-14 more key-dependent orderings | Candidate grouping, `ORDER BY claim_key LIMIT 1`, version fallbacks added (verified); baseline semantics |
| P2-15 to P2-18 layout T eligibility, partition bound wraparound, Iceberg pruning, lossy timestamp adapters | Eligibility rule; `B(k, d) = ((k << 16) + d) << 100` (wraparound verified); time predicates for Iceberg pruning; validation before conversion |
| P2-19, P2-20 decimal and validation grammar; P2-21 scoped references; P2-22 roles | Exact grammars and order; scoped reference objects; identity digest and journal hash link roles |
| P2-23, P2-24 corrected payloads and conflict races | Payload versions and stale approvals; canonical comparison under a declared isolation protocol |
| P2-25 to P2-28 nullable checks, partition uniqueness, Iceberg annotation, concurrent lake appends | Optional-column checks; key-column partitioning; annotated versus plain `fixed[16]`; serialized or conditional publication |
| P2-29, P2-30 UUIDv7 monotonicity and signed order | No ordering semantics for UUIDv7; signed agreement only until 6429 |
| P2-31 to P2-35 cross-node equality, crosswalk cardinality, binding verifiers, citation and anchors, book bytes and offsets | Narrowed wording; statuses with verified keys; registered equivalence verifiers; one citation rule; exact byte and offset contracts |
| P2-36, P2-37 per-kind JSON Schema and Avro; archive replay order | Per-kind patterns and named fixed types; archive IDs never decide precedence |
| P2-38 to P2-41 plan sequencing, KN dependency pins (book-ocr `v1.0.0` verified), decimal history, package matrix | Transitional allowances; resolvable pin sequence; historical codecs frozen first; compatibility matrix with book-ocr `1.0.0` and `2.0.0` |
| P2-42, P2-43 gate ownership, production freeze | Coverage matrix; G1 to G4 per extension; reviewed production vectors before issuance |
| P2-44 to P2-48 minor wording, full-match parsing, performance claims, display acceptance | Fixed |

## Findings

| ID | Severity | Evidence | Disposition |
| --- | --- | --- | --- |
| F-1 | major | 64-hex text keys and text UUIDs measured above | Scheduled: `compact-key-contract`, `compact-key-adoption` |
| F-2 | minor | `write_row` makes one `INSERT` and one `SELECT` per row (`src/kn/evidence/store.py`) | Measured in `internal-surrogate-evaluation`, which needs set-based writes; not separately scheduled |
| F-3 | minor | At least 15 parallel 64-hex type and pattern definitions | Scheduled: `compact-key-contract` |
| F-4 | minor | Full digests in human CLI lines and the e2e golden fixture | Scheduled: `digest-display-policy` |
| F-5 | minor | The book-ocr knowledge package is a stored ZIP; DEFLATE gives 11.9 times smaller output on a real package | Owner decision: book-ocr specification change; not scheduled |
| F-6 | minor | The book-ocr multi-scan release archive stores `knowledge.zip` uncompressed as an already compressed member | Follows the F-5 decision; not scheduled |
| F-7 | major | kn-ontology identifiers keep 64 or 256 hash bits with five hash encodings, and only one reference field checks its kind | Scheduled upstream: kn-ontology `key-scheme`, book-ocr `shared-key-scheme` |
| F-8 | major | `decimal_text` in `src/kn/supply/rows.py` rounds identifying decimals at 28 digits | Scheduled bug: `exact-decimal-key-input` |
| F-9 | minor | `new_id` in `src/kn/identity/journal.py` computes UUIDv7 milliseconds with a float | Scheduled bug: `uuid7-integer-timestamp` |
| F-10 | major | Supersession and supply series break ties by key value | Scheduled bug: `key-independent-tie-breaks` |

## Acceptance evidence

Accepted as a study. The measurements and contract scan are under
`$DATA_DIR/perf-keys/key-width-20261219T213811Z/`: `keys.sql`, `probe.sql`, `hybrid.sql`,
`share.sql`, their `*-run.txt` outputs, `scan.py` with `contract-scan.txt`, `server.txt`, and
`package_share.py` with `package-real-run.txt` and `package-fixture-run.txt`, the locality and
Parquet scripts with their outputs, `knkey_reference.py`, and the Codex briefs and results under
`codex/`.
`keys-run1.txt` ends at a probe query that was cancelled for missing an index. `probe-run.txt`
holds the corrected run.

## Handoff

The plan gained the `compact-keys` group after `space-model`: `digest-display-policy`,
`compact-key-contract`, `compact-key-adoption`, `internal-surrogate-evaluation` and
`compact-keys-implementation-audit`. `development-model-baseline` now requires
`compact-keys-implementation-audit`. Before: 156 tasks (134 agent, 22 human; CLEAR 120,
RUN NEEDED 14, BLOCKED BY HUMAN 9, HUMAN-GATED 13; MODEL 8, DELIVERY 148). After: 161 tasks
(139 agent, 22 human; CLEAR 124, RUN NEEDED 15, BLOCKED BY HUMAN 9, HUMAN-GATED 13; MODEL 10,
DELIVERY 151). The priority agent task is still `evidence-origin-corroboration`. No capability
changes status: `data-contracts` stays planned.

The owner's second 2026-12-20 follow-up kept the task count. It rewrote `compact-key-contract` and
`compact-key-adoption` to depend on the kn-ontology and book-ocr `3.0.0` releases and to adopt
their scheme. It also added the key scheme paragraph to the
[data contracts](../../design/spec.md#data-contracts) specification. In the other repositories,
kn-ontology gained the `key-scheme` capability with three tasks (0 to 3), and book-ocr gained
`shared-key-scheme` with two tasks (0 to 2).

The audit follow-up added three KN bug tasks, `exact-decimal-key-input`, `uuid7-integer-timestamp`
and `key-independent-tie-breaks`, before `compact-key-contract`. It rewrote `compact-key-contract`,
`compact-key-adoption`, `internal-surrogate-evaluation` and the group audit, and added the
[identifier design](../../design/identifiers.md) page. The plan went from 161 to 164 tasks (142
agent, 22 human; CLEAR 127, RUN NEEDED 15, BLOCKED BY HUMAN 9, HUMAN-GATED 13; MODEL 10, DELIVERY
154). The priority agent task is still `evidence-origin-corroboration`. kn-ontology keeps 3 tasks
and book-ocr 2, with rewritten scopes; kn-ontology gained `docs/design/identifiers.md`.
