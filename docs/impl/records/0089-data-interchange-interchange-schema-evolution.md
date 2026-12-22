# Interchange schema evolution

## Work contract

```markdown
#### interchange-schema-evolution

Both the interchange contract and counterpart schemas will change. Each change must be classified
before it can break an exchange.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The [interchange contract](current/data-interchange.md).
- User-visible outcome: `kn interchange diff` classifies contract changes as compatible, additive,
  or breaking, and CI fails on an undersized version bump. Upgrade steps chain older packages to
  the current version. The same classifier compares normalized external schema snapshots for
  adapter profiles.
- Scope boundary: A diff keyed by field ID; the version-bump gate; the upgrade-step format and
  runner; extension data for unknown newer-minor fields; refusal of newer majors; older-version
  export with a loss report; the external schema-fact model with its `compatible`,
  `compatible_with_review`, and `breaking` classes. A second contract version exists only as a test
  fixture.
- Data and artifact paths: `contracts/interchange/upgrades/`, `src/kn/interchange/evolution/`,
  `tests/interchange/`, `tests/fixtures/interchange/`.
- Execution path: Write diff fixtures for every row of the specification's change table and every
  external change type, then the classifier and the upgrade runner.
- Acceptance gates: Each fixture change gets its declared class. An undersized bump fails the
  check. A `0.1.0` fixture package read through the chain equals direct fixture serialization at
  that version. Unknown newer-minor fields round-trip byte-identically, and a newer major is
  refused. An older-version export with an unmappable field is refused with a loss report.
- Documentation target: `current/data-interchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Status: accepted.

`kn interchange diff BEFORE AFTER` classifies two contract snapshots. `--check` exits 1 when the
version bump is smaller than the change class. `--external --profile PROFILE` compares normalized
counterpart snapshots on the operations, fields, and filters that profile maps.

Contract classes follow the specification table. Documentation and a constraint clarification that
keeps the same accepted set are compatible and need a patch. A new optional field or class, a new
open-enum value, a rename that keeps the field ID and an alias, and deprecation are additive and
need a minor. Removal, a type, unit, or meaning change, optional to required, and a narrowed closed
enum are breaking. Breaking needs a major, or a minor while the major is 0. A larger bump satisfies
a smaller one. No differences require no bump. A decrease never does.

`contracts/interchange/upgrades/chain.json` is the production chain. It names current `0.1.0` and
has no steps, because that is the only committed contract version. The `0.0.1` to `0.1.0` rename
exists only under `tests/fixtures/interchange/evolution/`. A reader returns a current package
unchanged, so the `0.1.0` fixture read through the chain equals its direct serialization. An older
package is rewritten by chaining steps. Unknown field IDs on a newer minor stay on the record and
round-trip in canonical JSON. A newer major is refused. The hint is `refuse a newer major version`
and does not repeat the rejected version.

Export to an older supported version rewrites field IDs through the reverse renames. A field that
does not land on a field in the target version is refused. The loss report is a `loss_report`
document at the current contract version, with kind `unrepresentable` and reason
`field does not map to the target version`. No package is returned.

External classes are `compatible`, `compatible_with_review`, and `breaking`. A new required or
required-on-create field is reviewable even when the profile does not name it yet. Other unmapped
fields are ignored. Pagination, authentication, and nullable changes are
`compatible_with_review`. Filter removal is breaking. `--check` applies only to a contract diff.

A semantic-version directory loads `fields.json`, `classes.json`, and an optional
`contract.odcs.json`. A description-only ODCS edit is documentation. A pattern change is a meaning
change. The committed-version test diffs the current catalog against itself and every consecutive
directory under `contracts/interchange/`.

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Each fixture change gets its declared class | `tests/interchange/test_evolution_contract.py` and `contract-changes.json` cover documentation, constraint clarification, a new optional field, a new optional class, an open-enum value, a rename, deprecation, field and class removal, type, unit, and meaning changes, optional to required, and a narrowed closed enum |
| An undersized bump fails the check | `bumps.json` covers no change, patch, minor, major, a `0.x` breaking change, a `1.x` breaking change, and a decrease. `kn interchange diff --check` exits 1 with status `undersized`. A description-only edit from `0.1.0` to `0.1.1` passes. A tighter pattern compared with `0.1.2` fails. Optional to required from `1.0.0` to `1.0.1` requires a major |
| A `0.1.0` package read through the chain equals direct serialization | `test_evolution_package.py` reads `package-0.1.0.json` through the production chain and compares canonical bytes, including the trailing newline |
| Unknown newer-minor fields round-trip, and a newer major is refused | `package-0.2.0.json` round-trips byte-identically and reports `custom.future_note`. `package-1.0.0.json` is refused. The version text is absent from the error and the log |
| An older export with an unmappable field is refused with a loss report | `package-unmappable.json` exports to the `0.0.1` fixture with no package and one `physical.weight` loss item. The mapped export of `package-0.1.0.json` equals `package-0.0.1.json`. The fixture chain upgrades `package-0.0.1.json` to the `0.1.0` bytes |
| External schema classes | `test_evolution_external.py` and `external-changes.json` cover documentation, required on create, enum value, nullable, pagination, authentication, field removed, renamed, moved, retyped, and made read-only, filter renamed and removed, endpoint moved, method changed, an unmapped removal, and a digest-only change |

- `uv run pytest tests/interchange/test_evolution_contract.py
  tests/interchange/test_evolution_package.py
  tests/interchange/test_evolution_external.py tests/interchange/test_evolution_cli.py
  tests/i18n/test_cli.py`: 20 passed.
- `make ci`: passed. 1,970 unit tests passed and 254 integration or heavy tests were
  deselected.

## Handoff

The task left the plan. `interchange-package-import` now requires only `interchange-package-export`
and names the [upgrade chain](../current/data-interchange.md#schema-evolution).
`data-interchange-implementation-audit` no longer requires this task.

`data-interchange` stays `planned`. Package export, import, and three-way sync were still open.
The next agent priority was exchange ledger contracts, accepted in
[record 0090](0090-data-interchange-exchange-ledger-contracts.md).

Before: 148 tasks, 124 agent, 24 human; agent tasks with human prerequisites 81;
BLOCKED BY HUMAN=10, CLEAR=110, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=139, MODEL=9.

After: 147 tasks, 123 agent, 24 human; agent tasks with human prerequisites 81;
BLOCKED BY HUMAN=10, CLEAR=109, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=139, MODEL=8.

Affected capability: `data-interchange`.
