# Data interchange

The interchange contract `kn.interchange` at version `0.1.0` is the early adapter boundary. It is
ODCS, and `kn.interchange` compiles it to JSON Schema only. `kn interchange diff` classifies
contract changes and normalized counterpart schema snapshots. `kn interchange export` writes one
verified ZIP from a snapshot, and `kn interchange validate` checks a ZIP against the version it
declares. The registered contract
`kn.core.interchange` stores bindings, plans and receipts. The exchange journal under
`$DATA_DIR/exchange/<counterpart>/` records sync decisions, and rebuild loads them into that schema.
The [exchange ledger](#exchange-ledger) keys bindings by counterpart and resource. Observations of
one subject and parameter templates can have separate bindings. Write intents retain the counterpart
scale.

KN does not import packages, so instances do not exchange data before the first release. The
[specification](../../design/spec.md#data-interchange) states this boundary. The contract keeps the
package kind `delta` and the manifest `watermark` for an exchange after the release. The planned task
`instance-exchange-design` owns its rules.

`kn contract compile` and the storage registry do not include this contract. The storage profile
requires `physicalType: table`, so `kn.contracts.loader.load_contract` refuses the interchange
document.

## Check the contract

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange
```

`kn.interchange.load(root)` validates and caches the contract under the project root.
`kn.interchange.compile_contract(root, check=True)` byte-compares
`generated/interchange/0.1.0/` and fails on a missing, extra, changed, or symlinked artifact.
Writing that directory logs one line, `compiled interchange contract kn.interchange 0.1.0`.
`kn.interchange.validate(document, schema_name, contract)` raises `InterchangeError` with every
schema and semantic diagnostic. Each diagnostic is a JSON Pointer, a rule, and a hint, and the
hint does not repeat a rejected value.

## Contract files

| Path | Role |
| --- | --- |
| `contracts/interchange/0.1.0/contract.odcs.json` | ODCS profile. The readable builder is `tests/interchange/contract_source.py` |
| `contracts/interchange/0.1.0/fields.json` | Frozen field catalog. The oracle is `tests/interchange/catalog_oracle.py` |
| `contracts/interchange/0.1.0/classes.json` | Object, observation and relation classes |
| `generated/interchange/0.1.0/jsonschema/` | Draft 2020-12 schemas for the five documents |
| `generated/interchange/0.1.0/manifest.json` | Contract digest and SHA-256 of each generated file |

The contract digest is the SHA-256 of the canonical JSON object whose keys are `classes`,
`contract`, and `fields`. Generated artifact hashes cover the file bytes, including the trailing
newline. Output stays under `generated/interchange/` so the storage registry check is unchanged.
Runtime code does not import `kn.supply`. A supply change fails the catalog test until the
snapshot is updated on purpose.

## Records

`kn.interchange.document_name` selects the schema from the class:

| Class kind | Schema |
| --- | --- |
| object | `object_record` |
| observation | `observation_record` |
| relation | `relation_record` |

`package_manifest` and `loss_report` are the other two documents. A record lists each field ID at
most once. A time series is several observation records, not several entries for one field.
Identity attribute values and field values are not required to agree.

## Fields, missingness and provenance

Field changes are `added`, `changed`, `unchanged`, `emptied`, and `not_stated`. There is no
`removed` change, and a package does not delete by omission.

- `not_stated` carries neither a value, a missing reason, a unit, a qualifier, conditions,
  validity, provenance, nor verification.
- `emptied` requires missing reason `source_empty`, no value, and provenance.
- `added`, `changed`, and `unchanged` carry provenance and exactly one of a value or a missing
  reason. `source_empty` is only valid when the change is `emptied`.

Missing reasons are the evidence vocabulary: `source_empty`, `not_found`, `not_disclosed`,
`requires_vendor_quote`, `cannot_verify`, and `not_applicable`. A quantity with a value must use
the catalog's normalized unit. Omit the unit when the field has no value. A qualifier travels only
with a value. Conditions name the reading, so an emptied field and a missing reason carry the
conditions that its value has or had.

Integers are JSON integers in the BIGINT range. Decimals, including prices, are exact decimal
strings. Dates from the matrix are partial ISO dates. Timestamps are UTC instants with an explicit
offset; a value that matches the pattern but names an impossible calendar time, such as month 13,
fails. So does a value whose UTC time falls before year 1 or after year 9999, such as
`0001-01-01T00:00:00+01:00`. Exchange ledger rows follow the same rule.
JSON values and condition sets are objects with snake_case keys and scalar values.
`parameter.field_id` is free text and is not checked against the attribute dictionary.

Provenance is a reference to the claim, a redacted origin URI, the fetch time and a licence token.
The reference is the producer instance, the claim key and the record version. Claim keys of two
instances name different claims, so a package states the instance of each claim, and an instance
that passes a claim on keeps the reference of its first producer. An origin URI with userinfo is
refused, and the diagnostic does not echo it. A fetch time outside 1970-01-01 to 2149-06-06 is refused
with rule `key.day`, and an origin URI, record version and licence of more than 64,000 bytes together
with rule `key.size`, because their evidence would have [no key](data-contracts/keys.md#text-forms-at-each-boundary).

## Identity and lifecycle

The seven object classes copy the match-profile blocking keys and normalizers. An object record
describes the object as one class, `class`, and an object with several classes has one record for
each, all with one KN ID. `classes` lists every class of the object with `valid_from` and
`valid_to`, also the ended ones, and all records of an object state the same list and lifecycle. An
object record includes one complete blocking key of its class in `identity_attributes`. The
normalizer must be the profile's. When the attribute's catalog kind is `kn_id`, the normalized value
is a canonical `kn:` UUIDv7. Blocking keys are not inferred from the field list.

Lifecycle state is `active` or `retired` with no redirects, `merged` with exactly one other KN ID,
or `split` with two or more. Redirects are unique and never name the record itself. Retired and
merged objects stay addressable.

Price, stock, and lead-time observations name only `core.supplier_offer` as the subject.
`core.parameter_observation` names the six object classes that can carry parameters:
organization, product family, product model, manufacturer part, orderable variant, and supplier
offer. It does not name document references. `core.substitute_relation` has relation type
`core.substitute`, and both ends are manufacturer parts. The source and target KN IDs differ.

## Human verification

A stamp is omitted, or it is complete. A partial object and a null timestamp fail. The stamp
names attribution (`local` or `external`), scope (`record` or `field`), purpose, the digest of
the exact target version, the reviewer, the time, and the decision digest. Field scope requires
`field_id` to be that field. Record scope omits `field_id`.

External attribution is an attributed assessment. Validation checks that shape, and it never becomes
local human acceptance. The
[human verification design](../../design/human-verification.md#rebuild-ingestion-and-exchange)
states the exchange rule.

## Manifest, rights and loss

KN writes full packages only, with `watermark` JSON null. The contract also allows a delta, with a
nonempty string. The key is required either way. `contract_digest` must equal the loaded digest.
`counts.files` is the number of file entries, and `counts.records` is the sum of their counts.
`excluded_counts` lists `rights`, `unrepresentable`, and `verification` once each. Zero is allowed.
An empty file list and an empty class list are a valid empty snapshot.

File paths are unique, sorted, relative, and contain neither `..` nor `//`. A file class, when
set, is a known class in scope. The scope names every class the export covered, so a class in
scope without a file had no records. The rights profile is `forbidden`, `restricted`, `permitted`,
`owner_private`, or `unknown`. `loss_report_sha256` is a SHA-256.
[Package verification](#package-export) opens the loss-report bytes and requires that digest.
Fixtures hash the canonical artifact JSON of the loss report, including its trailing newline,
and hash one compact canonical JSON line per class file.

A loss item has kind `rights_excluded`, `unrepresentable`, or `verification_unsupported`, a
reason, and a count of at least one. An optional class, KN ID, or field ID must exist in the
catalog.

## Package export

`kn interchange export` reads one snapshot and writes one ZIP.
`kn interchange validate PACKAGE` checks a package file against the contract version it declares.

```bash
source scripts/shared/common.sh && kn_load_env
kn interchange export --data-dir "$DATA_DIR"
kn interchange export --audience shared --permit CC0-1.0
kn interchange validate "$DATA_DIR/interchange/<run-id>/package.zip"
```

The export opens one `REPEATABLE READ` read-only transaction. `as_of` is that transaction's
timestamp. Identity attributes and identifiers come from the events for that KN ID, so a merged
object keeps the key recorded for it, and each of them follows its
[evidence](#evidence-of-names). Canonical facts are the current rows for the
named audience. A fact whose KN ID is absent from the identity snapshot is skipped. The log line is
`skipped N interchange facts`.

The ZIP uses stored entries, the timestamp 1980-01-01, and sorted member names. Members are
`classes/<class_id>.jsonl`, `loss-report.json`, and `manifest.json`. Each class file is one
compact canonical JSON line per record and a newline. The loss report is artifact JSON: indent 2,
sorted keys, and a trailing newline. The manifest and the loss report are not entries in `files`.
`generator_digest` is the SHA-256 of the bytes `kn.interchange.export 0.1.0` followed by a
newline. The run id is the SHA-256 of the ZIP. The published path is
`$DATA_DIR/interchange/<run-id>/package.zip`.

Publish verifies the bytes, writes `.package.zip.partial`, verifies that file, and then renames
it. A failed check removes the partial file and an empty run directory. `package.zip` appears
only after both checks pass. Publishing those same bytes again returns the existing path.

`--audience` defaults to `internal`. An export with no `--permit` keeps every rights token. Each
`--permit` keeps only the named token and releases no book source. A field the audience cannot
receive is omitted. Its loss kind is `rights_excluded`, and the excluded count reason is
`rights`. The loss text does not include the value. A reading with no rights token is kept only
when the audience itself has no rights list.

`--class` may be repeated. Other classes are omitted, and they are not losses. The manifest
scope lists every catalog class the export covered: all of them, or the named ones that exist.
A covered class without records has no file. An unknown class name is dropped. `--producer`
defaults to `KN_INSTANCE_ID`, or to `local` when that variable is unset. `--rights-profile`
defaults to `permitted` and is stored on the manifest. The holder is `owner` and the basis is
`snapshot`.

A stamp whose members are all null is omitted, and that omission is not a loss. A complete stamp
keeps its purpose and target version. An unknown key, a partial stamp, or a purpose outside the
contract is `verification_unsupported`. The field value can still be exported without that stamp.
A field with a value, a missing reason or an empty statement carries the validity interval of its
claim. An open start or end is JSON null.

An object record holds one reading of a field. When canonical facts state the field under several
condition sets, the reading without conditions is exported. Without one, no reading is. Each reading
left out is `unrepresentable`, reason `a record holds one condition set of a field`.

A field whose update policy is `accumulate`, such as a role, an alias or a tax ID, is a set. The
snapshot has a reading for each member that selection filled, with its own claim and validity. The
record holds one: the best member by selection, or the next one by value when the audience may not
read it or the contract cannot carry it. Each other value is `unrepresentable`, reason
`a record holds one value of a set field`, and the count of that loss is the number of these values.
Two members with the same text in two languages are one value. A reading that the audience may not
read counts under `rights_excluded` only, also when it is another member or has other conditions.

A field and an identity attribute stand in the record of the class that they belong to
(`kn.interchange.export.classes`).

An unknown field is `unrepresentable`, reason `field is not in the interchange catalog`, with no
field ID. A known field on the wrong class uses reason `field does not belong to this class` and
includes the field ID. A class outside the catalog is `unrepresentable`, reason
`class is not in the interchange catalog`. So is a class of an object without a complete blocking
key that the audience may read, for example one that a review added, reason
`the object has no complete identity attributes of this class`. The other classes of the object are
exported.

Text output for an export is `Interchange package <run-id>: <records> records, <excluded> excluded.`
Validation text is `Interchange package <version>: <records> records, <files> files.` JSON status
is `exported` or `valid`. `extensions` lists what a [newer minor](#package-frame) added, and text
output shows it as `Not known to this version: <names>.`

An object states the identifiers that were recorded for its KN ID, also after a merge. One without a
readable one of its own states those that it took over. The proof of a merge stays in the identity
journal. Each field names the claim that it cites by producer instance, claim key and record
version.

Package selection omits an identifier if the contract cannot carry it or its native value contains a
KN ID, including an upper-case or embedded ID. Each omission adds one to the manifest's
`unrepresentable` count. The loss report names the object and the reason,
`identifier does not match the contract` or `identifier contains a KN ID`, without the value. For
example, the InvenTree natural key `part.mpn` stays available for matching. The package keeps the
part, its identity attributes, fields and other usable identifiers.

The reader writes object records from canonical facts, and observation and relation records from
current claims. A fact whose field belongs to an observation or relation class is not written on
the object, so it is not a loss for belonging to the wrong class. A high-impact field that stays
`review_pending`, including stock, is still exported from its claim.

Claims that share a subject, a class and a condition set are one record, and one source record supplies
all its fields. The fields of a reading belong together, so no value of one source record stands beside
the currency or the qualifier of another one, also when both are of one source. An InvenTree object and
its metadata are two source records of one reading (`kn.interchange.record_parts`):

1. The newest record of a source, by the latest evidence fetch time of any field, speaks for that source,
   also when it has no value any more. An older one can be of an object that the source has deleted.
2. Of several sources, one that still states a price, a quantity, a lead time or a parameter value
   stands before one that does not, because a source empties only what it stated itself. Then the newest
   one stands.

Each field that another record states otherwise is `unrepresentable` with reason
`a record holds one reading, and another one states this field otherwise`, except the observed time.

Of several statements of one field by that record, the latest stands. At one time a value stands
before a missing reason, and that before an empty statement. Statements with equal content differ only
in what they cite: the export cites the first by source, rights and origin, then by journal position.
Different values of one time, or different missing reasons without a value, have no order, also between
two records, so the record is left out, and each disputed field is `unrepresentable` with reason
`statements of one time disagree on this field`. Keys, record IDs and version IDs take no part
(`kn.interchange.export.ties`, `declarations`). A claim that another claim supersedes is not current.

A relation is also told apart by its target, so each substitute of a part is a record with its own
kind and declarer. The target is the one that the source record of the claim states. When several
records name the same target, the rule above chooses the one that supplies all fields, and absent
fields stay absent. For
records tied at one time, the disagreement rule still applies. Otherwise the export compares
their statements from newest to oldest, preferring a value over a missing or empty statement at the
same time. Citation and journal order settle a remaining tie.

A record that states several targets has no single relation for its other fields: it is left out, and
`substitute.target_part` is `unrepresentable` with reason
`statements of one time disagree on this field`. The members of a set count as stated together, even
when the source added them at different times. A record without a target is a loss of its own and
adds nothing to another relation.

A record with no remaining fields is omitted. Each field uses the same rights and loss rules as an
object field. A subject that is not a class of the observation, or a relation whose target is missing
or the wrong class, is `unrepresentable`. The reasons are `subject is not a class of this observation`
and `relation target is not an object in this snapshot`. The loss does not include the value.

Condition keys must match `^[a-z][a-z0-9_]*$`, and values must be strings without NUL, finite
numbers, booleans or null. A set the wire cannot carry, such as InvenTree's `price.quantity`, is
written as `series` with the SHA-256 of the canonical set. Empty
conditions are omitted. Every field with a value or a missing reason carries the conditions, so an
observation that has only emptied fields still names its own reading.

An emptied claim can name no conditions, because a set that lost a member leaves them out. The
export gives it the conditions of the claim that it supersedes, as fact selection does. An emptied
member of a set that still has another member is not exported, because the field is not empty. The
InvenTree import states each parameter as such a set. When the superseded claim stated conditions
and was withdrawn, nothing tells which reading is empty. The claim is left out and is
`unrepresentable`, reason `conditions of an emptied field were withdrawn with its value`.

A withdrawn claim leaves the export with the
[retention sweep](ingestion-engine.md#capture-retention), without a rebuild. Its
[place](evidence-model.md#withdrawn-claims) still supersedes the claim that it replaced, so an
earlier value does not return.

Class files sort objects by KN ID. Observations sort by subject and canonical fields. Relations
sort by source, target and canonical fields. A decimal is the shortest exact text, so a stored
`0.4200...` is written `0.42`.

### Evidence of names

One rule decides whether a field value, an identity attribute or an identifier may leave KN, in a
package and in an [InvenTree plan](inventree-exchange.md#write-export): the audience must have the
right to the source of a stored claim behind it (`kn.interchange.export.evidenced`). A withdrawn
capture has no claims. The identity journal keeps its events, and matching inside KN still reads them.

- The claim behind an identity attribute is one that the same source record made or confirmed for the
  same field in the same capture. A value that KN wrote to InvenTree and read back makes no claim,
  and neither does purged content that a later page repeats, so neither supports a name.
- A source record states only its latest value of an attribute. A capture that repeats the value
  supports it too. When the capture of a correction is withdrawn, the value before it does not return.
- Of several records, the last journaled statement that the audience may read stands.
- The journal registers an identifier once. Any claim of the record that registered it supports it,
  and so does one of each record that a match linked to the object by it, in the capture of the match.
- After a decision of the review queue, the capture is the one of the match that the person was shown.
- An object that took over the names of a merged object uses them only when it has no complete key of
  its own. The two are never mixed.

An object without a complete blocking key left is not exported, and the loss report names it. An
observation or a relation of it is `unrepresentable` with reason
`the object of this record is left out`. That does not depend on `--class`. An identity attribute can
still hold the KN ID of an object that is left out, because the ID tells nothing about it. A withheld
identifier counts as `rights_excluded`.

```bash
uv run pytest tests/interchange/test_package_export.py \
  tests/interchange/test_observation_export.py \
  tests/interchange/test_relation_grouping.py \
  tests/interchange/test_package_rights.py \
  tests/interchange/test_identity_evidence.py \
  tests/interchange/test_set_fields.py \
  tests/interchange/test_package_cli.py
uv run pytest tests/integration/test_stated_export.py \
  tests/integration/test_identity_rights.py \
  tests/integration/test_inventree_identity_rights.py \
  tests/integration/test_stated_observations.py tests/integration/test_stated_intervals.py \
  tests/integration/test_stated_corrections.py tests/integration/test_set_field_export.py
```

The integration tests load their records through an ordinary source
(`tests/integration/stated_source.py`), not through a package. They cover each observation and
relation with its provenance, emptied readings and their conditions, a withdrawn value, validity
intervals and a decision that a late correction leaves in place, each also after a rebuild.

Run
`make test-integration TESTS=tests/integration/test_inventree_matching.py::test_export_after_a_scripted_import`
to check export and validation against a scripted catalogue. Run `make test-history` for both
audiences after recovery and rebuild.

The shared [book-rights fixture](book-sources.md#export-exclusion) passes in
`tests/interchange/test_package_rights.py`.

## Package frame

`kn.interchange.package_files` reads a package for validation and for the check of an export. No
other code reads one. It uses the
hardened ZIP reader of prefetched packages (`kn.engine.packages.files.zip_members`) with
`MAX_PACKAGE_FILES` 256 members and `MAX_UNPACKED_BYTES` 1 GiB declared unpacked size, and reads no
more than each declared size. Links, traversal, duplicate names, encrypted members and compression
other than stored or deflated are refused. A corrupt member is `refuse an incomplete package`, and
too many or too large members are `refuse an oversized package`.

The manifest and the loss report are required. The loss report must match `loss_report_sha256`. The
member set must equal the manifest, the loss report and the listed files, with rule `manifest` and
hint `list each package file once`. Each listed file must match its SHA-256, contain no blank line,
and hold exactly `count` lines (`count the records`). A final line without a newline is accepted.
Each line and the manifest are strict UTF-8 JSON objects: duplicate keys, NUL and nesting deeper
than 32 are refused. An object KN ID may appear once in a package, with hint
`list each object once for each class`. Observations of one subject may repeat. Two of them with the
same conditions are fetches of one record, so different values of one field at one fetch time, or
different missing reasons without a value, are refused with rule `conflict` and hint
`state one value or missing reason of a field at one fetch time`. One value with two validity
intervals is such a conflict.

Validation accepts version `0.1.0` and a newer minor or patch (`kn.interchange.newer_minor`). It lists
each field ID and class (`class:<class-id>`) that the catalog does not have in `extensions`, and checks
everything else by the present rules. An older version is refused with rule `version` and hint
`refuse an older version`, and a newer major with `refuse a newer major version`. The producer then
exports the package again, because KN has no upgrade steps. In a package of the present version an
unknown field or class is refused.

```bash
uv run pytest tests/interchange/test_package_integrity.py tests/interchange/test_newer_minor.py
```

## Schema evolution

`kn interchange diff BEFORE AFTER` compares two contract snapshots. Each path is a snapshot JSON
file or a catalog directory whose name is the semantic version, such as
`contracts/interchange/0.1.0`. Field changes are keyed by field ID. A class change uses the key
`class:<id>`.

| Class | What changed | Required bump |
| --- | --- | --- |
| Compatible | Documentation, or a constraint clarification that keeps the same accepted set | Patch |
| Additive | New optional field or class; new open-enum value; rename that keeps the field ID and an alias; deprecation | Minor |
| Breaking | Removal; type, unit, or meaning change; optional to required; closed enum narrowed | Major, or minor while the version is `0.x` |

A larger bump satisfies a smaller one. No differences require no bump. `--check` exits 1 when the
actual bump is smaller, including an unchanged version and a decrease. `make ci` runs these
fixtures. It also diffs every consecutive semantic-version directory under
`contracts/interchange/`.

```bash
kn interchange diff contracts/interchange/0.1.0 contracts/interchange/0.1.0
kn interchange diff before.json after.json --check
kn --json interchange diff before.json after.json
```

A text result looks like this:

```text
Interchange 0.1.0 to 0.2.0: additive. Required bump minor, actual minor.
```

JSON uses status `classified` or `undersized`. `changes` lists `key`, `change`, and
`classification`.

### Counterpart schema facts

`kn interchange diff BEFORE AFTER --external --profile PROFILE` compares two normalized snapshots
on the operations, fields, and filters the profile maps. A snapshot carries the API version, a
digest, and for each operation the method, path, pagination, authentication, fields, and filters.
Each field carries type, format, required, required on create, read-only, nullable, and enum.

| Class | What changed |
| --- | --- |
| `compatible` | Documentation; a digest-only change; a removal the profile does not map |
| `compatible_with_review` | New required-on-create field; new enum value; pagination, authentication, or nullable change |
| `breaking` | Field removed, renamed, moved, retyped, made read-only, or with fewer enum values; filter renamed, removed, retyped, or with fewer enum values; endpoint path or method changed |

A field that a mapped create call starts to require is `compatible_with_review`, also when the
profile does not name it. Other unmapped fields on a mapped operation are ignored, and so is a new
field that every response has. A field ID can be a wire name that several resources share: a field
is `moved` only when it appears in an operation that did not have it before. A field or filter
without an ID takes its name. The [InvenTree schema
registry](inventree-exchange.md#api-schema-registry) uses this diff.

```bash
uv run pytest tests/interchange/test_evolution_contract.py \
  tests/interchange/test_evolution_package.py \
  tests/interchange/test_evolution_external.py \
  tests/interchange/test_evolution_cli.py
```

## Exchange ledger

Registered storage contract `kn.core.interchange` version `1.0.0` lives in schema `interchange`.
The readable source is `contracts/core/interchange/ledger.odcs.json`
([directory notes](../../../contracts/core/interchange/README.md)).
`kn.interchange.ledger.document.render()` writes that file and the registry copy
`src/kn/contracts/resources/interchange/1.0.0.json`. `make contract-compile` refreshes
`generated/contracts/kn.core.interchange/`. The wire contract `kn.interchange` stays unregistered
and has no tables. `kn.interchange` does not import the ledger package.

The ledger has eight tables and 143 fields: `bindings`, `field_owners`, `field_sync`, `plans`,
`plan_operations`, `approvals`, `conflicts` and `receipts`. Field IDs are
`interchange.<table>.<column>`. Every table uses human-verification strategy `external` with
resolver `contract-v1`. A receipt may store a verification reference. That reference does not
insert a row in `evidence.human_verification_decisions`.

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange/test_ledger_contract.py \
  tests/interchange/test_ledger_replay.py \
  tests/interchange/test_binding_resources.py
uv run pytest tests/integration/test_exchange_ledger.py
```

`kn.interchange.ledger.project(rows, catalog)` checks a fixture batch and returns primary-key
ordered rows. `kn.interchange.ledger.apply(connection, rows)` inserts them in the caller's
transaction. The caller sets role `kn_interchange_loader`. A second apply of the same rows returns
0. The same idempotency key with different content fails with rule `idempotency`, and the hint
does not repeat the stored or rejected value. This includes a sync row that changed since the rows
were stored: the loader has no right to update, and only a rebuild, which starts with empty tables,
loads the new state. Foreign keys are deferred. The model baseline
drains them before the next rebuild.

Each row names its mapping in two columns:

- `resource` is the counterpart's own resource name, such as `manufacturer_part` or `part` for
  InvenTree. It matches `^[a-z][a-z0-9_-]{0,63}$`, so an interchange class ID, which has a dot, is
  refused with rule `key`. It is part of every key that names a counterpart object, and adapters
  get it in each `write` and `read` call.
- `class_id` is the interchange class of the bound KN object, such as `core.manufacturer_part`. It
  is in no key, because a binding has one class and a field ID belongs to one class. The field
  must exist on that class. A sync row, operation, conflict or receipt whose class differs from
  its binding's is refused with rule `reference`.

`bindings`, `field_owners`, `conflicts` and `receipts` store both columns. `field_sync` and
`plan_operations` get them through `binding_id`, and their journal rows carry both.

One KN ID can have an active binding to several resources of one counterpart, and two resources can
use the same counterpart key. `field_owners` has primary key `counterpart_id`, `resource` and
`field_id`, so KN can own a field on `manufacturer_part` while the counterpart owns the same field
on `part`.

Ids are [registered keys](data-contracts/keys.md#key-registry). A binding id (`xbinding`) covers the
counterpart, resource, counterpart key and binding version. A plan (`xplan`) has one key, over the
counterpart and plan version, which is also its idempotency key. An operation key (`xoperation`) covers
the plan, the binding, the field and the action. A changed payload keeps this key, and the store refuses
the new content. `plan_operations.idempotency_key` is the primary key so a receipt can cite it.
Receipts are unique on that key. Plans are unique on their plan key.

An active binding has `ended_at` null. Partial unique indexes `bindings_active_object_idx` and
`bindings_active_subject_idx` allow one active binding for a counterpart object and one for a
subject. The object key is `counterpart_id`, `resource` and `counterpart_key`. The subject key
is `kn_id`, `counterpart_id`, `resource` and `series`. A closed row with the same keys is
history. Replay reports a second active row as rule `duplicate_binding` before any write.

`bindings.series` (role `logical_id`) tells those subjects apart. An object leaves it empty and
still binds once to each resource. An observation's series is the SHA-256 of its canonical condition
set, from `kn.interchange.ledger.series.observation_series`. That digest is the `series` condition
package export writes when the condition keys cannot travel on the wire. A parameter with no
conditions uses its interchange field id, such as `offer.authorized`. A parameter template has no KN
object, so its `kn_id` is null, which the unique index treats as one value, and its series is the
attribute-dictionary field it stands for, such as `param.operating_temp_min_max`. A template does
not redirect. The binding id still covers only the counterpart, resource, counterpart key and
binding version.

`bindings.template_key` (role `native_id`) is the counterpart key of the template that an apply gave
to an observation, so an import can tell when its owner gave it another one. It is null for a price
and for an observation without a template. A binding of an object or of a template refuses it.

`field_sync` and `receipts` each store base, KN and counterpart version, hash and canonical JSON
value. Hashes are SHA-256 of that canonical text. A field has one `field_sync` row, its current
state, and keeps every receipt. Replay requires a receipt's three versions and its sync state to
equal the sync row that was the last one of its field when the receipt was recorded, rule `version`.
A later write or owner edit changes `field_sync` and no earlier receipt. A receipt with no sync row
before it fails with rule `reference`. `LedgerRows.receipt_sync` carries those rows. PostgreSQL
stores the authored `sync_state`. `kn.interchange.sync` chooses the action. Comparison text is
canonical JSON. Replay checks the hash and the interchange field ID. Value checks against the wire
schema stay with package validation.

An approval's `target_digest` is `plan_target` of the plan header and its operations. `approved`
and `applied` plans require decision `approved`. `refused` requires `rejected`. `drafted` and
`superseded` have no approval. A receipt belongs only to an `approved` or `applied` plan and cites
that approval. An approved plan may have an operation and no receipt. Recovery treats that gap
as a call that may have landed, reads the counterpart, and appends the receipt. Receipt columns
for the written value, the read-back value, the verification reference and a loss kind are
present now. Replay stores the authored outcome.

The representative fixture uses counterpart `fixture-counterpart` and class
`core.manufacturer_part`. One KN ID is bound to its resources `manufacturer_part` and `part` under
the same counterpart key, with different field owners. The fixture covers every binding status,
redirect state, sync state, plan status, receipt outcome, conflict kind, approval decision, action,
owner and loss kind. Conflict detail is a canonical JSON object and must not carry credential keys.
Rejected origins, blank keys and bad hashes fail with a hint that does not echo the rejected value.

## Exchange journal

`Session` in `kn.interchange.sync` appends one counterpart journal at
`$DATA_DIR/exchange/<counterpart-id>/ledger-v1.jsonl`. The counterpart id matches
`^[a-z][a-z0-9-]{0,62}$`. Each line is canonical JSON with keys `body` and `kind`. The writer takes
an exclusive lock, fsyncs the file and its parent directories, and refuses a symlink on the path.
Directories are mode `0700` and the file is mode `0600`. A trailing line without a newline refuses
further appends. An exact duplicate line is skipped. A `sync` line is a state that can return, for
example when KN writes A, B, A and B, so it is skipped only while it is the last one of its field. A
missing `exchange` directory is an empty replay. Rebuild and `kn lineage` read only those
directories that hold `ledger-v1.jsonl` under a valid counterpart id. Plans, upgrade-check reports
and other files under `$DATA_DIR/exchange/` are left alone. A ledger under a name that is not a
counterpart id is refused.

Kinds are `binding`, `owner`, `sync`, `plan`, `operation`, `approval`, `conflict`, `receipt`,
`intent` and `claim`. Fold keeps the latest row for each SQL natural key. `claim` and `intent` stay
in the file. A line with a missing or extra field refuses the journal. An object binding
states an empty `series`, and an intent without a declared scale states a null `scale`. The InvenTree
read import writes object bindings. Rebuild replays
the journal when the deployed contracts include `kn.core.interchange`, as role
`kn_interchange_loader`, inside the rebuild transaction. Dropping the schema first makes a second
rebuild project the same rows once.

A field owner is `kn` or `counterpart`, and one field of one resource has one owner. KN writes a
field only when it owns that field on that resource.

`bind` and `own` check the resource, class and field before they append, because a bad row in an
append-only file would block every later replay. Each one reads and appends under one journal
lock, so two sessions cannot both store a second active binding or a second owner.

`decide` compares the canonical JSON of the base, the KN current value and the counterpart
current value:

| State | Action |
| --- | --- |
| `in_sync` | Nothing. Currents that agree are in sync even when both differ from the base. |
| `kn_changed` | `update` when KN owns the field. A counterpart-owned field is left unchanged. |
| `counterpart_changed`, `both_changed` | Import the counterpart value as a journal claim at the counterpart source rank. |

A counterpart value that `kn.interchange.sync.echo.echoes` the last value KN wrote is an echo. It
confirms the binding and creates no claim. The session takes the field's value kind and unit from
the catalog, and `Observation.counterpart_scale` is the decimal places the counterpart stores, as
its adapter profile declares:

- Equal canonical JSON is an echo for every kind.
- `text` and `enum`: equal after trimming and collapsing whitespace. Case still differs.
- `decimal` and `integer`: equal numbers, from a decimal string, a JSON number, or an object
  `{"unit": ..., "value": ...}` converted exactly through `kn.engine.mapping.units`
  `Unit.to_normalized` to the field's unit. A unit of another quantity, an unknown unit, NaN,
  infinity and booleans never match. With a declared scale, a counterpart value on that scale within
  half a unit of the last place of the written value is an echo, so either half rounding matches.
  Without a scale, a rounded value is a claim, because it could be a person's edit.
- Other kinds keep canonical JSON equality.

The sync state still compares canonical JSON. A different value becomes a `StoredClaim` in the
journal.

Rank order is `kn.evidence.policy.RANK_ORDER`, highest first. The lower index wins. A claim that
loses or ties on a KN-owned field appends a `conflicts` row of kind `review`, and KN leaves the
field unchanged. A losing claim on a counterpart-owned field stays a claim. That field gets no
review row and no write.

`perform` fsyncs the plan, operation, approval and intent before the counterpart write. A crash
after that call leaves the intent without a receipt. A later `perform` of the same operation reads
the counterpart and appends the receipt, using the scale stored on the intent. That operation stays
a read. An identity change can refuse the plan, and then nobody finishes the intent. So
`kn.interchange.sync.sent` treats a write without a receipt, or one whose read-back is the value it
replaced, as one that may be in place: its value and the one of the write before both count as KN's
for an import and a plan. The receipt outcome is `read_back_equal` or `read_back_differs`. A
read-back that echoes the intended write by kind, unit and that scale is equal, and the sync
state becomes `in_sync`. The receipt keeps the text it read and does not store the scale. A write
with no declared scale treats a rounded
value as `read_back_differs`. Sessions in other processes may perform the same write: only the
caller whose append stored the intent sends, and a receipt is appended under the journal lock
only when the operation has none, so a second reader returns the first receipt. The plan stays
`approved`. Claims come from `observe`. A different after-hash is a new plan version and may
write. A plan version covers one change of one counterpart object, so the same change on two
objects or two resources is two plans, each with its own approval.

A reviewed merge, split or reclassification settles the bindings of the object with the change itself;
see [identity changes](inventree-exchange.md#identity-changes). `bind` refuses a second active
counterpart object, or a second active subject with the same KN ID, counterpart, resource and
series. An identical re-bind appends nothing.

`kn lineage` lists outbound receipts for the resolved object and the objects that redirect to
its terminals. The heading is `Outbound receipts: {count}`, including zero. A receipt outside
the audience is counted in `withheld.receipts` and omitted. `--field` drops other fields before
that count. `lineage_operation` loads the receipts and passes them in.
`kn.identity.lineage` stays on identity data.

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange/test_sync_compare.py \
  tests/interchange/test_sync_journal.py \
  tests/interchange/test_sync_echo.py \
  tests/interchange/test_sync_concurrency.py \
  tests/interchange/test_sync_counterparts.py \
  tests/interchange/test_observation_bindings.py \
  tests/interchange/inventree/test_ledger_history.py \
  tests/identity/test_lineage_receipts.py
uv run pytest tests/integration/test_exchange_sync.py \
  tests/integration/test_inventree_ledger_history.py
```

## Known limitations

Each entry names the open task that owns it.

- An export chooses between two sources of one observation by the fetch time of their claims, before
  it applies the rights. A fact counts the repeats of a value and chooses for its audience. So a
  package can hold the price of another source than the fact, or none when the newest one is not for
  its audience. The loss report names the fields. The planned task `observation-source-choice` owns
  this.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- The catalog exposes every matrix field at the same ID, with `compatibility` `stable` and no
  aliases. `storage_field_id` equals `field_id` so a later rename can keep the interchange ID.
  A new matrix field is not on the wire until the snapshot records it. A storage type, enum,
  partial-date flag, or quantity unit that drifts from the snapshot fails the catalog test.
- Price, stock, and lead time observe supplier offers only. Parameters do not observe document
  references. Both limits are the version `0.1.0` subject rules.
- Foreign verification does not create local acceptance.
- A relation names its target also when the audience may read only its other fields. All fields of a
  source record have the same rights today. A source with separate rights for the target needs a
  rule first.
- The contract is not a message bus, and no deletion is propagated.
- Two observations that share a subject, a class and a condition set are one record with the reading
  of one source record, and the loss report names the fields of the others. Readings that must stay apart
  need different conditions. A condition key the wire cannot carry is exported as `series`, the digest
  of the set, and the original keys are not on the wire (finding DIA-14, resolved by reading claims).
- Schema diffs read fixture snapshots. The registered ledger stores authored sync state. Version
  agreement is a replay rule, and PostgreSQL keeps the authored columns.
- `kn interchange diff` classifies a field newly allowed on another class as breaking, because a
  reader at the older version refuses that field on that class. Reopen when readers keep a known
  field on a new class as extension data (finding DIA-15).
- A counterpart claim from `Session.observe` is a journal event. The
  [InvenTree read import](inventree-exchange.md#read-import) writes `evidence.claims`. It appends
  bindings, owners and conflicts to the journal and reads its receipts to find echoes.
- The SQL `interchange` tables are a projection that a rebuild writes. An import or a write
  between rebuilds is in the journal only.
