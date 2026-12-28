# Data interchange

The interchange contract `kn.interchange` at version `0.1.0` is the early adapter boundary. It is
ODCS, and `kn.interchange` compiles it to JSON Schema only. `kn interchange diff` classifies
contract changes and normalized counterpart schema snapshots. `kn interchange export` writes one
verified ZIP from a snapshot. `kn interchange import` loads that ZIP back through the engine, and
`kn interchange validate` checks a ZIP against the version it declares. The registered contract
`kn.core.interchange` stores bindings, plans and receipts. The exchange journal under
`$DATA_DIR/exchange/<counterpart>/` records sync decisions, and rebuild loads them into that schema.
The [exchange ledger](#exchange-ledger) keys bindings by counterpart and resource. Observations of
one subject and parameter templates can have separate bindings. Write intents retain the counterpart
scale.

Exchange between KN instances is out of scope before the first release, and the package import
leaves KN with the planned task `instance-exchange-removal`. Its [limits](#known-limits) can damage
identities. A part of another producer that matches a local one needs a
[decision](#decide-a-refused-match) before its package imports. A refused import leaves the archive
unchanged, and adds only its questions to the journal.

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
`0001-01-01T00:00:00+01:00`. The export watermark and exchange ledger rows follow the same rule.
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
includes one complete blocking key in `identity_attributes`. The normalizer must be the profile's.
When the attribute's catalog kind is `kn_id`, the normalized value is a canonical `kn:` UUIDv7.
Blocking keys are not inferred from the field list.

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

External attribution is an attributed assessment. Import checks that shape and does not create
local human acceptance. The
[human verification design](../../design/human-verification.md#rebuild-ingestion-and-exchange)
states the exchange rule.

## Manifest, rights and loss

A full package sets `watermark` to JSON null. A delta sets it to a nonempty string. The key is
required either way. `contract_digest` must equal the loaded digest. `counts.files` is the number
of file entries, and `counts.records` is the sum of their counts. `excluded_counts` lists
`rights`, `unrepresentable`, and `verification` once each. Zero is allowed. An empty file list
and an empty class list are a valid empty snapshot.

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
kn interchange export --since 2026-03-01T00:00:00Z --audience shared --permit CC0-1.0
kn interchange validate "$DATA_DIR/interchange/<run-id>/package.zip"
```

The export opens one `REPEATABLE READ` read-only transaction. `as_of` is that transaction's
timestamp. Identity attributes and identifiers come from the events for that KN ID, so a merged
object keeps the key recorded for it. Current identity rows fill in only when that object has no
events. A merge that an identifier proved states it on both objects and on the final survivor
([proof of a merge](#proof-of-an-exported-merge)). Canonical facts are the current rows for the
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

A full export sets `watermark` to JSON null. `--since` takes a timestamp with an offset and refuses
any other text with `E_CONTRACT`. It stores that string unchanged and keeps an
object or field only when its revision is strictly later. A merge revises the survivor, so the
survivor and the merged object's redirect are in a delta after the merge. An object whose only
revision is an earlier mint stays out.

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
left out is `unrepresentable`, reason `a record holds one condition set of a field`. A delta counts
only those that changed after the watermark. An object that took over the identity attributes or
identifiers of a merged object exports the ones journaled last.

An unknown field is `unrepresentable`, reason `field is not in the interchange catalog`, with no
field ID. A known field on the wrong class uses reason `field does not belong to this class` and
includes the field ID. A class outside the catalog is `unrepresentable`, reason
`class is not in the interchange catalog`.

Text output for an export is `Interchange package <run-id>: <records> records, <excluded> excluded.`
Validation text is `Interchange package <version>: <records> records, <files> files.` JSON status
is `exported` or `valid`.

The reader writes object records from canonical facts, and observation and relation records from
current claims. A fact whose field belongs to an observation or relation class is not written on
the object, so it is not a loss for belonging to the wrong class. A high-impact field that stays
`review_pending`, including stock, is still exported from its claim.

Claims that share a subject, a class and a condition set are one record. One field in that set keeps
the statement with the latest evidence fetch time. At one time a value stands before a missing
reason, and that before an empty statement. Statements with equal content differ only in what they
cite: the export cites the first by source, rights and origin, then by journal position. Different
values of one time, or different missing reasons without a value, have no order, so the record is
left out, and each disputed field is `unrepresentable` with reason
`statements of one time disagree on this field`. Keys, record IDs and version IDs take no part
(`kn.interchange.export.ties`). A claim that another claim supersedes is not current.

A relation is also told apart by its target, so each substitute of a part is a record with its own
kind and declarer. The target is the one that the source record of the claim states. Records that
state one target are one relation, and the rules above choose between their statements. An import
tracks each field as a record of its own, so the export joins those fields again by their package
record. A record that states several targets has no single relation for its other fields: it is left
out, and `substitute.target_part` is `unrepresentable` with reason
`statements of one time disagree on this field`. The members of a set count as stated together, even
when the source added them at different times. A record without a target is a loss of its own and
adds nothing to another relation.

A delta
includes an observation or relation only when that revision is strictly after the watermark, and
then includes every field the audience may receive. A record with no remaining fields is omitted.
Each field uses the same rights and loss rules as an object field. A subject that is not a class of
the observation, or a relation whose target is missing or the wrong class, is `unrepresentable`. The
reasons are `subject is not a class of this observation` and
`relation target is not an object in this snapshot`. The loss does not include the value.

Condition keys must match `^[a-z][a-z0-9_]*$`, and values must be strings without NUL, finite
numbers, booleans or null. A set the wire cannot carry, such as InvenTree's `price.quantity`, is
written as `series` with the SHA-256 of the canonical set. Import stores that key, and the next
export groups the same way: an original set and its imported `series` are one record. Empty
conditions are omitted. Every field with a value or a missing reason carries the conditions, so an
observation that has only emptied fields still names its own reading.

An emptied claim can name no conditions: a set that lost a member, and a package written before
emptied fields carried them, leave them out. The export gives it the conditions of the claim that it
supersedes, as fact selection does. An emptied member of a set that still has another member is not
exported, because the field is not empty. The InvenTree import states each parameter as such a set.
When the superseded claim was withdrawn, nothing tells which reading is empty. The claim is left out
and is `unrepresentable`, reason `conditions of an emptied field were withdrawn with its value`.

Class files sort objects by KN ID. Observations sort by subject and canonical fields. Relations
sort by source, target and canonical fields. A decimal is the shortest exact text, so a stored
`0.4200...` is written `0.42`.

An object record keeps its blocking identity attributes when a guarded book audience withholds
the field values, because the record requires that key. Evidence-backed field values follow the
audience.

```bash
uv run pytest tests/interchange/test_package_export.py \
  tests/interchange/test_observation_export.py \
  tests/interchange/test_relation_grouping.py \
  tests/interchange/test_package_rights.py \
  tests/interchange/test_package_cli.py
uv run pytest tests/integration/test_stated_export.py \
  tests/integration/test_stated_observations.py tests/integration/test_stated_intervals.py \
  tests/integration/test_stated_corrections.py
```

The integration tests load their records through an ordinary source
(`tests/integration/stated_source.py`), not through a package. They cover each observation and
relation with its provenance, emptied readings and their conditions, a withdrawn value, validity
intervals and a decision that a late correction leaves in place, each also after a rebuild.

The shared [book-rights fixture](book-sources.md#export-exclusion) passes in
`tests/interchange/test_package_rights.py`.

## Package frame

`kn.interchange.package_files` reads a package for both validation and import, for every contract
version. The other rules that both use stand outside the import too: the source record of a package
record (`package_records`), the claim value of a field (`field_values`) and the refusal of tied
statements (`package_ties`). `tests/interchange/test_import_boundary.py` allows only the import, its
command and its replay to use `importer` and `import_*`, and lists the tests that end with them. It
uses the hardened ZIP reader of prefetched packages (`kn.engine.packages.files.zip_members`) with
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
`list each object once`. Observations of one subject may repeat. Two of them with the same
conditions are fetches of one record, so different values of one field at one fetch time, or
different missing reasons without a value, are refused with rule `conflict` and hint
`state one value or missing reason of a field at one fetch time`. One value with two validity
intervals is such a conflict.

```bash
uv run pytest tests/interchange/test_package_integrity.py
```

## Package import

`kn interchange import PACKAGE` commits the original ZIP as a blob and loads it through the
ingestion engine. A package never clears or deletes a field by omission.

```bash
source scripts/shared/common.sh && kn_load_env
kn interchange import "$DATA_DIR/interchange/<run-id>/package.zip"
kn interchange import package.zip --data-dir "$DATA_DIR" --producer local
```

The command reads a package file and refuses a symlink. A manifest rights profile `forbidden`,
or a field licence `forbidden`, is refused before the archive commit and before any claim. The
rule is `rights` and the hint is `refuse a forbidden licence`.

Before committing the ZIP, import tries the load on a private copy of the identity journal state.
Each identity sees earlier decisions in the package. The check includes the links of observations,
tracked fields, waiting statements and the final retirements and merges. A match that needs review,
even between two new parts in one package, refuses the whole import. A restored object whose old
link has ended is refused in the same way. The match rules stay the same.

The identity writer lock covers this check, archive commit and load. If the database is unavailable,
import still checks the journal and archives an acceptable package for retry. After an interruption,
repeat the import to complete the load.

The blob is the original ZIP. The batch id is `interchange`, the MIME type is `application/zip`, the
source id is `interchange:package`, and the capture key is `package`. The origin is
`urn:sha256:<zip-sha256>`. The run id is that digest. Retention access is the manifest rights
profile, and the deletion scope is `interchange.package`. `config_sha256` is the loaded contract
digest. `code_sha256` names the import rule: it is the SHA-256 of the bytes
`kn.interchange.import 0.1.0 waiting validity checked merges own` followed by a newline, or of the same
text with `foreign` for a package of another producer. The rule before it ended at `merges` and did not
tell the two apart. The one before that ended at `checked` and did not check identifier intervals on
redirects. The earlier rule
`kn.interchange.import 0.1.0 waiting validity` archived the ZIP before checking the load. Captures
from before the validity intervals name `kn.interchange.import 0.1.0 waiting`, and those from before
the waiting statements `kn.interchange.import 0.1.0`, as the evidence of an import still does. The
stored blob is the original bytes. Committing those same bytes again returns the existing capture.

Rebuild replays a capture with that batch id and MIME type through the same load and does not write
the blob again. The capture time of a package is its `as_of`, which its producer chose, so a package
replays by [its place in the identity journal](ingestion-engine.md#rebuild-from-raw): after the
captures of every source that were loaded before it. An import supersedes the values, and opens
review items, that follow from those captures, so decisions about the items attach again. A package
that the journal does not name replays last. A replay leaves out a field that was empty on first
sight, as its import did. When an interrupted import was repeated after another package, some of its
records supersede that package. Replay leaves them out and repeats the package after the others. A
record whose predecessor no retained package restores refuses the rebuild with `replay_predecessor`;
a live import without the predecessor is refused.

An earlier importer could archive a package before refusing its load. Rebuild checks it again. If
the load is still refused, rebuild skips the package and continues with the others. It keeps the ZIP
and any journal entries already written. `kn db rebuild` lists each skipped capture ID. With
`--json` these IDs appear in `refused_packages` when there are any. With `LOG_LEVEL=WARNING` the
diagnostic also gives the reason. Archive integrity failures, database errors and missing
predecessors still stop rebuild. So does a failure to resolve an object value already recorded in
the journal, or a refusal of a package checked before archiving. Rebuild rolls back in that case.

Packages can state different values of one source capture. The value that was imported last is
current, and a rebuild gives the same facts (`tests/integration/test_package_corrections.py`). A
package that states an earlier value of that capture again only confirms the version that it had, so
the newer value stays current.

The local producer is `--producer`, else `KN_INSTANCE_ID`, else `local`. When the package producer
equals that id, an object keeps its KN ID. Import appends a mint for that id before the engine load,
so resolution does not assign a new id. A second import of the same object appends no second mint. A
class that does not match the stored class is refused with hint
`keep the class of this kn identifier`.

The first import of a file decides whether the package is one of this instance, and its capture
keeps the answer in the import rule (`kn.interchange.import_producer`). A rebuild and a repeated
import read it there, so the rights, keys and facts do not change with `KN_INSTANCE_ID` or
`--producer`. A repeated import that names another local producer adds nothing, and logs a warning.
`same_producer` in the result is the kept answer. A
waiting statement keeps the answer of its own package when another one brings its value.

A capture of an earlier rule does not hold the answer, so it follows from the identity journal, in this
order:

1. The package minted or linked an object under its own KN ID: it was an own package. It minted an object
   under a new ID for one that this instance does not have: it was not.
2. An earlier package of the same producer did the first of these for an object that the package names:
   it was an own package.
3. Otherwise the present instance ID decides, as it did before.

The second step can misread an earlier package that was imported without the flag after one with it,
when it brought no new object. The journal is the same in both cases
(`tests/integration/test_import_producer.py`).

An own package can list an object that another source brought. Import links the package's record to the
object with that KN ID before identities resolve, so the object stays the same with and without an
authoritative identifier. A [public identifier](#issuers-of-identifiers) that another object holds, or
another discriminating attribute, still needs review. A full export of
objects from two sources therefore returns to its instance without a new object
(`tests/integration/test_own_packages.py`).

Live imports skip inactive package IDs. During rebuild,
fields already journaled for a later merged or retired ID replay at their original positions. This
restores historical claims without creating links or admitting new deliveries for that ID. The
[group history](runtime-platform.md#full-suite) covers the merge and an attempted late delivery.

Another producer does not mint the foreign KN ID. Identifiers and identity attributes resolve a
local id. Evidence rights are `owner_private`, and the original licence stays in the claim
locator. A later package from that producer with the same authoritative identifier links to the
same local id when its fetch time is strictly later.

### Decide a refused match

The supplied match profiles are uncalibrated, so no scored match links without a person. A refused
import offers its matches in the [review queue](evidence-model.md#operator-review-queue). Its hint then
ends with `decide its items in kn review list and import it again`.

```bash
kn review list --json
kn review decide --domain microelectronics --item ITEM_ID --select KN_ID --outcome accept \
  --request-id part-42 --performed-at 2026-12-28T12:00:00Z \
  --reason "Same maker and part number" --evidence review:42
kn interchange import package.zip
```

| Item | Accept with `--select` | Reject |
| --- | --- | --- |
| `identity_match`: the object resembles a local one | It is that object | It gets a new KN ID |
| `identity_drift`: its identifiers or attributes contradict the objects here | It is that object | No object changes, and the package stays refused |

- One refusal offers every match that can be decided. An object that names an undecided one, such as
  a part of an undecided manufacturer, is offered by the import after that decision.
- The question is a match event in the identity journal (`kn.engine.identity_reviews`). The package is
  not archived, so a rebuild succeeds before and after the decision.
- A repeated import asks again only when the candidates changed, or when another version of the
  object was offered since. Only the latest question of an object can be decided. If its candidate
  is gone, the package imports without a decision.
- The decision takes effect at once: it links the package's record, or gives it a new object. The
  import finds that object and records no other match. If the journal lost the effect,
  `kn review replay` or a rebuild restores it.
- An acceptance that took effect cannot become a rejection, or the reverse. Use `kn identity merge` after
  a wrong rejection, and `kn identity split` after a wrong acceptance.
- An import without a database refuses the package and offers nothing.
- A match with an object that only the package would create is not offered. The hint then ends at
  `needs review`. See the [known limits](#known-limits).

`tests/integration/test_package_reviews.py` covers these rules and the commands.

### Issuers of identifiers

The contract does not carry the issuer of an identifier, so import derives it
(`kn.interchange.import_issuers`). The namespace decides (`kn.identity.issuers`):

- `lei`, `gtin`, `cospar` and `norad` are public: one authority issues each value for the whole world.
  Two producers, or a producer and a local source, that state one value describe one object, in each
  order of arrival. The name that a source gives the issuer takes no part. Import records the authority,
  such as `GLEIF`.
- Every other namespace is private to its issuer, which is the producer of the package. Equal values
  of two producers are two identifiers and link nothing. Other attributes can still match the
  objects. In a package of this instance the issuer is the one under which the listed object holds
  the value.

A journal from before this rule names the producer as the issuer of a public identifier. It stays as
it is: its packages repeat and rebuild without a new event, and other sources find the object. A
rebuild completes a package that an earlier importer archived and then refused for this reason
alone.

When two issuers gave one private value to two objects here, an export states it as
`source_qualified` on both. Its reader could not tell the issuers apart and would join the objects. The
objects of a merge that the value proved are the exception. See
`tests/integration/test_shared_identifiers.py`.

### Proof of an exported merge

The registry holds an identifier once, and the merge event carries its observation on the other
object. `kn.interchange.export.identifiers` states both, so the next instance can make the same merge:

- The object that the merge event names states the identifier with the interval of that observation.
  The other one, and the object that both are now, state it as the survivor holds it. No other
  identifier moves, and a statement that is still valid stays as it is.
- An identifier that expired after the merge is exported with its end and proves nothing. One that the
  survivor holds again proves the merge.
- A reviewed merge without an identifier gets none, and another instance refuses it.
- A private value stays authoritative on the merged objects, and `source_qualified` on an object of
  another issuer. If it proved merges into two different survivors, it is `source_qualified` on all of
  them, and the import is refused.

Import refuses a merge of two objects that are new here when a third object holds their private
identifier: `another object here holds the private identifier that proves this merge`. The producer may
have stated the value for an object of another issuer before. A key that an earlier merge moved
can prove a later one. See `tests/integration/test_reexported_merges.py` and
`tests/interchange/test_export_identifiers.py`.

An identity attribute of another producer can hold a KN ID, such as the manufacturer of a part. The
engine gives the named object its identity first, whatever the order in the package, and then stores
the object of this instance as the attribute (`kn.engine.identities`). A listed object that only an
attribute names gets an identity too, also at the end of a chain from offer to variant, part and
manufacturer. The request digest keeps the producer's ID, so a repeated import adds nothing after a
merge of the named object, and a replay names the object as of the decision. A package is refused
before it is archived when an attribute names an object that neither it nor this instance has, or when
the identities of listed objects name each other. A journal from before this rule keeps the producer's
ID in the attribute, and its replay repeats it.

Each stated field is one delivery of its own tracked record, `<producer>:<kn-id>#<field-id>`, whose
parent is the object's source record. Each field therefore orders by its own fetch time: a delta
imported before its full package leaves every other field of the full package current. Within one
package, deliveries load by fetch time. Of one time an empty statement loads first, then a missing
reason, then a value, so the strongest is current. Equal ones follow their content and the order of
the package, never a claim key or a fetch ID (`kn.interchange.import_order` and `package_ties`). An
omitted field is not a delivery. An object field that is empty on first sight is an omission: it is
not delivered and creates no claim, so it cannot make an earlier package's value of that field
history. A later delta that empties a stated field records `source_empty`. Any other missing reason
is stored on the claim and is not selected as a canonical fact. The locator is
`claim:<producer_instance_id>/<claim_key>/<record_version>/<licence>`. Export states that reference
again and never replaces it with a local key; a claim that KN made itself names the exporting
instance. The licence on the claim is the evidence rights.

An observation or relation is its own source record. Its key is a `pkgrecord` key of the
producer, the class, the owner, the relation target when there is one, and the condition sets when any
field has them. Each of its fields is `<that key>#<field-id>`. Two price breaks of one offer are two
source records, so neither supersedes the other. A later package with the same conditions is a
new version of that record. The key of an observation with no conditions has
no condition member.

An observation or relation field that is empty on first sight waits, because an earlier package can
still bring its value. It creates no claim. The journal records it as a version of the record
`<that key>#<field-id>#waiting`. When an import loads an older value of the field, it reads the
packages that wait for it from the archive again and loads only their waiting fields
(`kn.interchange.import_waiting`). A delta therefore empties the matching reading, and no other,
whether it arrives before or after the full package. A withdrawn package empties nothing. An empty
statement about a subject that neither the package nor this instance has is refused, like a value.
An import that stopped before it recorded a waiting statement is completed by a repeated import or
a rebuild. Imports before this rule recorded none, and a rebuild leaves them out again: the capture in
the archive names the import rule.

A claim has the validity interval that its field states, and an end that is null stays open. The
contract carries instants without a precision, so an imported end is precise to the second, or to its
fraction. The interval is part of the field version: a package that changes only the interval gives a
new current version. A package that was imported before this rule gave claims without an interval. A
rebuild and a repeated import of the same file repeat that, because its capture names the earlier rule.
A new export of the same claims corrects them (`tests/integration/test_import_validity.py`).

The version of a field without a value includes its conditions. The same claim that an earlier
package stated without them is a new version, and the reading does not change.

Evidence class is `secondary` and assertion type is `declared`. `interchange:package` ranks as
`first_party`, which meets a third-party minimum. A field that requires primary evidence keeps
the claim and does not become a canonical fact. A high-impact field, other than an accumulate
field, stays unresolved with reason `review_pending`.

A stamp on a record is not local human acceptance. A split lifecycle is refused before any write,
with hint `split import is not supported`. Retirement ends the object's links. Omission leaves the
object alone.

A merge names one survivor of the same class in the package. Both records must state the same
authoritative namespace and native ID, valid at the package snapshot. Otherwise the import reports
`a merge needs a shared authoritative identifier`. Redirect cycles are refused. The importer
resolves both identities even without fields, loads the claims, applies redirects, then retires any
survivors that the package retires.

The registry holds the shared key once. For two distinct objects the import keeps it with its
holder, or registers a new key on the survivor. The merge event carries the other observation.
Claims keep their original KN IDs and resolve to the survivor. A package of this instance preserves
both KN IDs. Other producers can already match a single object here. No merge is needed in that
case. Rebuild can restore earlier captures that passed the old equality check alone, without using
invalid proof for a new merge. See `tests/integration/test_package_merges.py` and
`tests/interchange/test_package_merges.py`.

Observations and relations are imported and exported. Their subject or source must be an object
in the same package or already known locally. A field value can also name an object, such as
`part.manufacturer` or `substitute.target_part`, under the same condition. Any other object is
refused before the archive and the journal are written, for every producer, with rule `reference` and
hint `name an object of this package or of an earlier import` (`kn.interchange.import_references`).

The subject of an observation and the source of a relation follow these rules
(`tests/integration/test_package_subjects.py`):

- The object has the class that the record states. Another class is refused at the same point, with
  hint `use the class of the object with this kn identifier`.
- A record is refused for its subject also when it states no field that this reader knows.
- A listed subject is enough without a stated field. It gets its identity when a record about it loads.
- A package of this instance can name an object that another source brought. The import links the
  package's record of that object to it.
- A new record about an object that was retired here is left out. An observation that is linked stays
  with its object, also after a reviewed split or reclassification of the subject.
- Rebuild reports and skips an older package with a missing subject. Import the subject. The next
  rebuild then completes that package, and so does a repeated import.

In a package of another producer such a value is the KN ID of that producer. The claim names the
object that the package object belongs to here (`kn.engine.references`):

- The version in the journal keeps the ID that the package states, so a repeated import and a rebuild
  find the same version. They name the object as it was just before that version, whatever was merged
  since then.
- A statement after a merge names the survivor. One about an object that is retired here names that
  object. A record that a person unlinked names none.
- A listed object that states no field, for example because its fields are withheld, gets its identity
  when a value names it.
- An object that the producer merged and its survivor share an authoritative identifier, so they can
  be one object here. Nothing is merged then, nor into a survivor that was retired here.
- An import that failed on such a value before this rule left its package in the archive. A repeated
  import or a rebuild completes it.

A package older than `0.1.0` is refused with rule `version` and hint `refuse an older version`. A
newer major is refused with hint `refuse a newer major version`. A newer minor or patch is accepted.
Field IDs absent from the catalog, and records of a class the catalog does not have
(`class:<class-id>`), are counted in `extensions` and are not stored. The archived package keeps
them, so a rebuild with a later reader replays them. A current-version package with an unknown class
is refused.

Text output is `Interchange package <run-id>: <records> records, <claims> claims.` The claim
count is the number of new claim rows, so a repeat reports 0. JSON status is `imported`. A
package whose identity needs review fails with rule `identity` and a hint that starts with
`the package identity needs review` ([decide a refused match](#decide-a-refused-match)).

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange/test_package_import.py tests/interchange/test_import_*.py \
  tests/interchange/test_foreign_references.py tests/engine/test_object_references.py \
  tests/engine/test_identity_names.py tests/interchange/test_disconnected_import.py \
  tests/review/test_identity_effects.py
source scripts/shared/common.sh && kn_load_env && kn_db_test_env
uv run pytest tests/integration/test_interchange_import.py \
  tests/integration/test_emptied_observations.py \
  tests/integration/test_foreign_references.py \
  tests/integration/test_foreign_identities.py \
  tests/integration/test_refused_load.py \
  tests/integration/test_package_subjects.py \
  tests/integration/test_own_packages.py \
  tests/integration/test_interchange_observation_export.py \
  tests/integration/test_interchange_reorder.py
```

`make ci` runs the unit tests. The SQL round trip runs separately. `test_refused_load.py` compares
archive and journal bytes after each refusal, checks recovery with older captures and partial
journals, and verifies both forms of the rebuild command output. `test_interchange_reorder.py`
imports a full package and its delta in order, reordered, and repeated. The current facts agree. The
reordered import lacks only the delta's `source_empty` claim of an object field, which a second
import of the delta adds. `test_emptied_observations.py` empties one of two conditioned stock
readings and price breaks in each order, and compares the claims, facts and next export, also after
a rebuild.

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

The ledger has eight tables and 142 fields: `bindings`, `field_owners`, `field_sync`, `plans`,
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
does not repeat the stored or rejected value. Foreign keys are deferred. The model baseline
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

`bindings.series` tells those subjects apart. An object leaves it empty and still binds once to
each resource. An observation's series is the SHA-256 of its canonical condition set, from
`kn.interchange.ledger.series.observation_series`. That digest is the `series` condition package
export writes when the condition keys cannot travel on the wire. A parameter with no conditions
uses its interchange field id, such as `offer.authorized`. A parameter template has no KN
object, so its `kn_id` is null, which the unique index treats as one value, and its series is the attribute-dictionary
field it stands for, such as `param.operating_temp_min_max`. A template does not redirect. The
binding id still covers only the counterpart, resource, counterpart key and binding version.

`field_sync` and `receipts` each store base, KN and counterpart version, hash and canonical JSON
value. Hashes are SHA-256 of that canonical text. Replay requires a receipt's three versions and
its sync state to equal the matching `field_sync` row, rule `version`. PostgreSQL stores the
authored `sync_state`. `kn.interchange.sync` chooses the action. Comparison text is canonical
JSON. Replay checks the hash and the interchange field ID. Value checks against the wire schema
stay with package validation.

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
`^[a-z][a-z0-9-]{0,62}$`. Each line is canonical JSON with keys `body` and `kind`. The writer
takes an exclusive lock, fsyncs the file and its parent directories, and refuses a symlink on
the path. Directories are mode `0700` and the file is mode `0600`. A trailing line without a
newline refuses further appends. An exact duplicate line is skipped. A missing `exchange`
directory is an empty replay. Rebuild and `kn lineage` read only those directories that hold
`ledger-v1.jsonl` under a valid counterpart id. Plans, upgrade-check reports and other files
under `$DATA_DIR/exchange/` are left alone. A ledger under a name that is not a counterpart id
is refused.

Kinds are `binding`, `owner`, `sync`, `plan`, `operation`, `approval`, `conflict`, `receipt`,
`intent` and `claim`. Fold keeps the latest row for each SQL natural key. `claim` and `intent` stay
in the file. A line with a missing or extra field refuses the journal. Two facts added later have
a default when the line omits them: `series` is empty, an object binding, and `scale` is absent,
no declared scale. The InvenTree read import writes object bindings. A line written before
`class_id` existed is still refused; no adapter had written a journal by then. Rebuild replays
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
journal. Package import writes `evidence.claims`.

Rank order is `kn.evidence.policy.RANK_ORDER`, highest first. The lower index wins. A claim that
loses or ties on a KN-owned field appends a `conflicts` row of kind `review`, and KN leaves the
field unchanged. A losing claim on a counterpart-owned field stays a claim. That field gets no
review row and no write.

`perform` fsyncs the plan, operation, approval and intent before the counterpart write. A crash
after that call leaves the intent without a receipt. `recover`, and a later `perform` of the same
operation, read the counterpart and append the receipt, using the scale stored on the intent.
That operation stays a read. The receipt outcome is `read_back_equal` or `read_back_differs`. A
read-back that echoes the intended write by kind, unit and that scale is equal, and the sync
state becomes `in_sync`. The receipt keeps the text it read and does not store the scale. A write
with no declared scale, including an intent from before that field existed, treats a rounded
value as `read_back_differs`. Sessions in other processes may perform the same write: only the
caller whose append stored the intent sends, and a receipt is appended under the journal lock
only when the operation has none, so a second reader returns the first receipt. The plan stays
`approved`. Claims come from `observe`. A different after-hash is a new plan version and may
write. A plan version covers one change of one counterpart object, so the same change on two
objects or two resources is two plans, each with its own approval.

`merge` takes two active bindings of one resource and class, and replaces the one that did not
survive. Objects that are both bound to several resources need one merge for each. The replacement
keeps the same binding version, sets status `redirected`, redirect state `redirect`, and `ended_at`.
One `duplicate_binding` conflict cites the survivor and the other key. The append is that binding
and the conflict. `bind` refuses a second active counterpart object, or a second active subject
with the same KN ID, counterpart, resource and series. An identical re-bind appends nothing.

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
  tests/identity/test_lineage_receipts.py
uv run pytest tests/integration/test_exchange_sync.py
```

## Known limits

Each entry names the open task that owns it.

- KN reads and writes version `0.1.0`, and the package import also accepts newer minors. It leaves
  with `instance-exchange-removal`. An older package has no upgrade path, and its producer exports
  it again.
- The package import creates no claim for an emptied observation whose value the instance never had,
  so its next export does not state the emptied reading. The import leaves with
  `instance-exchange-removal`.
- Records that state one substitute are one relation, and each field keeps its latest statement. A
  relation can therefore show the kind of one source beside the declarer of another. The planned
  task `natural-key-export` owns this.
- A delta that names an object which neither it nor this instance has is refused. Import the full
  package first. Deltas leave with `instance-exchange-removal`.
- The facts of a merged object stay with it until a rebuild, and before that the next load that states
  a field of both objects fails. The planned task `identity-change-effects` owns this.
- Public identifiers compare as exact text. An LEI in lower case, or under the namespace
  `organization.lei`, is another identifier. The planned task `public-identifier-spellings` owns this.
- `kn interchange export` fails after an InvenTree import, because the natural keys use namespaces that
  the contract refuses. The planned task `natural-key-export` owns this.
- The package import and `export --since` are outside the
  [specification](../../design/spec.md#data-interchange) and leave KN with the planned task
  `instance-exchange-removal`. Do not use them for data that matters:
  - An instance refuses its own export after a reviewed merge without a shared identifier, after a
    split, and when the merged objects differ in a discriminating attribute.
  - A rebuild loads a record that the import left out because its object was retired, when the object
    was restored since then. A live import of such a record is refused without a review item.
  - An import under a wrong local producer cannot be corrected.
  - A match with an object that only the package has cannot be decided, and the package is refused.
  - A private identifier gets the exporting instance as its issuer. An object that arrives through two
    instances can become two, and one private value of two issuers can join an object into a merge.
  - A delta leaves out an object, a merge or a value that arrived after the last export with an
    earlier time.
- A field stated only by an earlier package that arrives after a later one stays engine history,
  like every [late version](object-identity.md#known-limitations). The planned task
  `late-version-claims` owns this.
- Evidence of a package import is secondary. A field that requires primary evidence stays a claim,
  and a high-impact field, other than an accumulate field, stays unresolved with reason
  `review_pending`. The import leaves with `instance-exchange-removal`.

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
- The contract is not a message bus, and no deletion is propagated.
- Two observations that share a subject, a class and a condition set are one record. A second
  statement of the same field keeps the later fetch, and two values of one fetch time are a
  conflict. Readings that must stay apart need different
  conditions. A condition key the wire cannot carry is exported as `series`, the digest of the
  set, and the original keys are not on the wire (finding DIA-14, resolved by reading claims).
  Identity attributes stay on an object when field values are withheld, because the object record
  requires its blocking key.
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
