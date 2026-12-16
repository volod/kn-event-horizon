# Data interchange

The interchange contract `kn.interchange` at version `0.1.0` is the early adapter boundary. It is
ODCS, and `kn.interchange` compiles it to JSON Schema only. `kn interchange diff` classifies
contract changes and normalized counterpart schema snapshots. Upgrade steps chain an older package
to `0.1.0`. The wire contract does not write a ZIP or talk to a counterpart. Bindings,
plans and receipts are stored by the separate registered contract `kn.core.interchange`.
The [data interchange](../../design/spec.md#data-interchange) capability stays planned until package
round-trip and three-way sync pass. Records
[0088](../records/0088-data-interchange-interchange-contract.md),
[0089](../records/0089-data-interchange-interchange-schema-evolution.md) and
[0090](../records/0090-data-interchange-exchange-ledger-contracts.md) hold the acceptance
evidence.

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
the catalog's normalized unit. Omit the unit when the field has no value. Qualifiers and
conditions travel only with a value.

Integers are JSON integers in the BIGINT range. Decimals, including prices, are exact decimal
strings. Dates from the matrix are partial ISO dates. Timestamps are UTC instants with an
explicit offset; a value that matches the pattern but names an impossible calendar time, such as
month 13, fails. JSON values and condition sets are objects with snake_case keys and scalar
values. `parameter.field_id` is free text and is not checked against the attribute dictionary.

Provenance is the claim key, a redacted origin URI, the fetch time, a licence token, and the
record version. An origin URI with userinfo is refused, and the diagnostic does not echo it.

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

External attribution is an attributed assessment. This version checks that shape only. It does
not create local human acceptance. Import enforcement belongs to
[`interchange-package-import`](../plan.md#interchange-package-import). The
[human verification design](../../design/human-verification.md#rebuild-ingestion-and-exchange)
states the exchange rule.

## Manifest, rights and loss

A full package sets `watermark` to JSON null. A delta sets it to a nonempty string. The key is
required either way. `contract_digest` must equal the loaded digest. `counts.files` is the number
of file entries, and `counts.records` is the sum of their counts. `excluded_counts` lists
`rights`, `unrepresentable`, and `verification` once each. Zero is allowed. An empty file list
and an empty class list are a valid empty snapshot.

File paths are unique, sorted, relative, and contain neither `..` nor `//`. A file class, when
set, is a known class in scope. The rights profile is `forbidden`, `restricted`, `permitted`,
`owner_private`, or `unknown`. `loss_report_sha256` is checked as a SHA-256 shape. This version
does not open the loss-report bytes. Fixtures hash the canonical artifact JSON of the loss
report, including its trailing newline, and hash one compact canonical JSON line per class file.
[`interchange-package-export`](../plan.md#interchange-package-export) owns the package bytes.

A loss item has kind `rights_excluded`, `unrepresentable`, or `verification_unsupported`, a
reason, and a count of at least one. An optional class, KN ID, or field ID must exist in the
catalog.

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

### Upgrade chain

`contracts/interchange/upgrades/chain.json` names the current version and the rename steps that
reach it. `0.1.0` is the only committed contract version, so the chain has no steps. A second
version exists only as a fixture under `tests/fixtures/interchange/evolution/`. One step looks
like this:

```json
{
  "from_version": "0.0.1",
  "to_version": "0.1.0",
  "renames": [{"source": "part.mpn_code", "target": "part.mpn"}]
}
```

A reader at the current version returns that package unchanged. An older package is rewritten by
chaining steps until the current version. A newer minor, or a newer patch of the same major, is
accepted. Field IDs absent from the reader catalog stay on the record and round-trip in canonical
JSON. A newer major is refused with rule `version` and hint `refuse a newer major version`. The
hint does not repeat the rejected version.

Export to an older supported version keeps a field only when the reverse renames land on a field
in that version. Any other field is refused. The loss report uses kind `unrepresentable`, reason
`field does not map to the target version`, and the current contract version. No package bytes are
returned.

### Counterpart schema facts

`kn interchange diff BEFORE AFTER --external --profile PROFILE` compares two normalized snapshots
on the operations, fields, and filters the profile maps. A snapshot carries the API version, a
digest, and for each operation the method, path, pagination, authentication, fields, and filters.
Each field carries type, format, required, required on create, read-only, nullable, and enum.

| Class | What changed |
| --- | --- |
| `compatible` | Documentation; a digest-only change; a removal the profile does not map |
| `compatible_with_review` | New required-on-create field; new enum value; pagination, authentication, or nullable change |
| `breaking` | Field removed, renamed, moved, retyped, or made read-only; filter renamed or removed; endpoint path or method changed |

A new required field on a mapped operation is `compatible_with_review` even when the profile does
not name that field yet. Other unmapped fields on a mapped operation are ignored.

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

The ledger has eight tables and 137 fields: `bindings`, `field_owners`, `field_sync`, `plans`,
`plan_operations`, `approvals`, `conflicts` and `receipts`. Field IDs are
`interchange.<table>.<column>`. Every table uses human-verification strategy `external` with
resolver `contract-v1`. A receipt may store a verification reference. That reference does not
insert a row in `evidence.human_verification_decisions`.

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange/test_ledger_contract.py \
  tests/interchange/test_ledger_replay.py
uv run pytest tests/integration/test_exchange_ledger.py
```

`kn.interchange.ledger.project(rows, catalog)` checks a fixture batch and returns primary-key
ordered rows. `kn.interchange.ledger.apply(connection, rows)` inserts them in the caller's
transaction. The caller sets role `kn_interchange_loader`. A second apply of the same rows returns
0. The same idempotency key with different content fails with rule `idempotency`, and the hint
does not repeat the stored or rejected value. Foreign keys are deferred. The model baseline
drains them before the next rebuild.

Ids and the plan idempotency key are SHA-256 digests of canonical JSON. A binding id covers the
counterpart, resource, counterpart key and binding version. A plan key uses kind `plan-key`. An
operation key uses kind `operation` and covers the action, binding version, counterpart, object
key, field, plan version and resource. A changed payload keeps this key, and the store refuses
the new content. `plan_operations.idempotency_key` is the primary key so a receipt can cite it.
Receipts are unique on that key. Plans are unique on their plan key.

An active binding has `ended_at` null. Partial unique indexes `bindings_active_object_idx` and
`bindings_active_subject_idx` allow one active binding for a counterpart object and one for a KN
ID on that counterpart and resource. A closed row with the same keys is history. Replay reports a
second active row as rule `duplicate_binding` before any write.

`field_sync` and `receipts` each store base, KN and counterpart version, hash and canonical JSON
value. Hashes are SHA-256 of that canonical text. Replay requires a receipt's three versions and
its sync state to equal the matching `field_sync` row, rule `version`. PostgreSQL stores the
authored `sync_state`. Action selection stays with the later sync task. Comparison text is
canonical JSON. Replay checks the hash and the interchange field ID. Value checks against the
wire schema stay with package validation.

An approval's `target_digest` is `plan_target` of the plan header and its operations. `approved`
and `applied` plans require decision `approved`. `refused` requires `rejected`. `drafted` and
`superseded` have no approval. A receipt belongs only to an `approved` or `applied` plan and cites
that approval. An approved plan may have an operation and no receipt. That gap is the resumable
key the later sync task fills. Receipt columns for the written value, the read-back value, the
verification reference and a loss kind are present now. Replay stores the authored outcome.

The representative fixture uses counterpart `fixture-counterpart` and class
`core.manufacturer_part`. It covers every binding status, redirect state, sync state, plan status,
receipt outcome, conflict kind, approval decision, action, owner and loss kind. Conflict detail is
a canonical JSON object and must not carry credential keys. Rejected origins, blank keys and bad
hashes fail with a hint that does not echo the rejected value.

Counterpart calls, sync-action selection, crash recovery, merge handling and `kn lineage` stay in
`exchange-binding-ledger`, with the append-only file journal under
`$DATA_DIR/exchange/<counterpart>/`.

## Known limits

- The catalog exposes every matrix field at the same ID, with `compatibility` `stable` and no
  aliases. `storage_field_id` equals `field_id` so a later rename can keep the interchange ID.
  A new matrix field is not on the wire until the snapshot records it. A storage type, enum,
  partial-date flag, or quantity unit that drifts from the snapshot fails the catalog test.
- Price, stock, and lead time observe supplier offers only. Parameters do not observe document
  references. Both limits are the version `0.1.0` subject rules.
- Foreign verification does not create local acceptance.
- The contract is not a message bus, and no deletion is propagated.
- The committed upgrade chain supports `0.1.0` only. A later contract version needs a step in
  `contracts/interchange/upgrades/chain.json` and a directory under `contracts/interchange/`.
- Package ZIP export and import, the exchange file journal, sync decisions, and live counterpart
  calls remain in the
  [forward plan](../plan.md#versioned-exchange-and-synchronization----data-interchange). Schema
  diffs read fixture snapshots. The registered ledger stores authored sync state. Version
  agreement is a replay rule, and PostgreSQL keeps the authored columns.
