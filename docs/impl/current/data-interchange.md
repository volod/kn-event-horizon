# Data interchange

The interchange contract `kn.interchange` at version `0.1.0` is the early adapter boundary. It is
ODCS, and `kn.interchange` compiles it to JSON Schema only. `kn interchange diff` classifies
contract changes and normalized counterpart schema snapshots. Upgrade steps chain an older package
to `0.1.0`. The contract does not write a ZIP, store an exchange ledger, or talk to a counterpart.
The [data interchange](../../design/spec.md#data-interchange) capability stays planned until package
round-trip and three-way sync pass. Records
[0088](../records/0088-data-interchange-interchange-contract.md) and
[0089](../records/0089-data-interchange-interchange-schema-evolution.md) hold the acceptance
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
- Package ZIP export and import, the exchange ledger, and live counterpart calls remain in the
  [forward plan](../plan.md#versioned-exchange-and-synchronization----data-interchange). Schema
  diffs read fixture snapshots; they do not probe an API.
