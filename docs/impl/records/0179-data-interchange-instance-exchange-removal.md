# Instance exchange removal

## Work contract

```markdown
#### instance-exchange-removal

KN can import a package of a KN instance, but no other instance exists before the first release, and
the open cases of that import can join, split or lose objects.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Discovered in: Records [0170](records/0170-data-interchange-own-package-known-objects.md),
  [0171](records/0171-data-interchange-import-producer-in-rebuild.md),
  [0172](records/0172-data-interchange-shared-identifier-issuers.md),
  [0173](records/0173-data-interchange-package-identity-decisions.md) and
  [0174](records/0174-data-interchange-reexport-merge-proof.md)
- Dependencies: The owner decided that instance exchange and compatibility with earlier formats are
  outside the scope until after the first release. `instance-exchange-design` keeps the evidence of
  the open findings.
- User-visible outcome: KN offers no import that can damage its identities, and its documentation
  promises none.
- Scope boundary: Remove `kn interchange import`, its replay in a rebuild, the import rules of
  earlier versions, the defaults for older journal lines in `sync/codec.py`, `export --since`, and
  the merge proofs and issuer rules that an export states only for a reading instance. Keep the
  contract, the full export, `validate`, `diff`, the exchange ledger, the InvenTree adapter and
  `kn.engine.identity_reviews`, which `engine-identity-decisions` uses.
- Data and artifact paths: `src/kn/interchange/`, `src/kn/engine/replay.py`,
  `src/kn/engine/replay_order.py`, `src/kn/i18n/`, `contracts/interchange/`, `tests/`.
- Execution path: Add failing checks that the command and `--since` are unknown and that a rebuild
  names an archived package capture and stops with a clear error. Then remove the code with the tests
  that `IMPORT_ONLY` in `tests/interchange/test_import_boundary.py` lists
  ([record 0178](records/0178-data-interchange-exchange-free-coverage.md)), the rule for a rejected
  package match in `src/kn/review/identity.py`, the rank of the package source, and the deferral of
  `load_records`. Decide whether the manifest keeps its watermark field. Look for package captures
  in the local archive first, and ask the owner before any of that data is removed.
- Acceptance gates: No code reads a package into KN, and no code of the exchange names an earlier rule.
  A full export validates, and two exports of one snapshot are identical bytes. The InvenTree import,
  plan and apply tests pass unchanged. The known limits of the import leave the current-state page.
  `make ci-local`, `make test-history` and `make test-inventree` pass.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

Record opened before implementation, from revision `d28c718`. No other task is required.

- Order and time:
  - Two sources load in either order, or a page is fetched with the clock set back. A rebuild keeps
    the order of the loads without a rule for packages: `tests/engine/test_replay_order.py`,
    `tests/engine/test_source_replay.py`.
- Recovery:
  - The archive holds a package that an earlier KN imported. A rebuild names its capture, stops
    before it replays anything, and leaves every stored row, the journal and the archive as they were,
    also when it is repeated: `tests/engine/test_archived_package.py`.
  - The first claim of a record is missing. The load is refused and nothing is left for a later pass:
    `tests/integration/test_stated_corrections.py`.
- Bad input:
  - `kn interchange import` and `kn interchange export --since` are arguments that KN does not know:
    `tests/interchange/test_package_cli.py`.
  - A line of the exchange journal omits `series` or `scale`. The journal is refused:
    `tests/interchange/test_observation_bindings.py`.
  - A package has a newer minor version with an unknown field, an unknown class, a wrong count or a
    malformed field, or it has an older version or a newer major. Validation reports the first two and
    refuses the others: `tests/interchange/test_newer_minor.py`.
  - A rejected identity match of any source changes no identity:
    `tests/review/test_identity_effects.py`.
- Scale: Not applicable. The work removes loops over the archive and the journal and adds none.

## Implementation and decisions

- Removed: the 14 modules of the package import with its command and replay, the 31 tests that
  `IMPORT_ONLY` listed, `export --since`, the merge proofs and the issuer rule of the export, the
  effect of a rejected package match, the rank of `interchange:package`, the deferral of
  `load_records`, and the defaults for older journal lines.
- The owner decided on the contract on 2026-12-28: it stays unchanged, for an exchange between
  instances that comes after the first release. Contract `0.1.0` therefore keeps the kind `delta` and
  the watermark. KN writes `full` with a null watermark. The specification and
  `instance-exchange-design` state this.
- The key kind `pkgrecord` stays, because validation groups the statements of one record by it. The key
  registry and the development database do not change.
- The local archive was checked first. `KN_RAW_ARCHIVE_DIR` is unset, and the identity journal is
  empty. The only package captures are the probe evidence of record 0168 under
  `.data/test-runs/refused-load-rebuild/`, which stays. No data was removed.
- A rebuild looks at every capture before the first replay. The error names the capture record ID,
  because an operator needs it to find the archive entry.
- `tests/interchange/test_import_boundary.py` now checks that no import module exists and that only
  `kn.interchange.export.package` reads a package.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/interchange/export/package.py` | `kn interchange validate` refused a package of a newer minor version, and gave one hint for every other version. The specification promises that it accepts a newer minor and reports its fields and classes, and refuses an older version or a newer major with a diagnostic. Only the import did that, so the removal would have ended the behavior. Root cause: the rule was written in the import and not in the shared validation. | Fixed: `kn.interchange.newer_minor`, used by `verify_bytes`. `tests/interchange/test_newer_minor.py` failed before the change and passes. |
| D-2 `src/kn/archive/__init__.py`, `src/kn/interchange/export/` | `Archive.batch_metadata` and the `revised_at` of the snapshot records had no use after the removal. Root cause: only the import and the delta read them. | Fixed: removed with their tests. A comparison of the names in `src` before and after the removal lists no other name that lost its last use. |
| D-3 `src/kn/engine/references.py`, `src/kn/engine/identities.py`, `src/kn/interchange/claim_reference.py` | No source sets `MappedRecord.objects` or `Reading.named`, and no load writes the claim reference of another producer. The code runs only in tests. It names objects and claims of another instance, which the exchange after the release needs. Root cause: general engine support was added for the import alone. | `instance-exchange-design`: each part has a use in the design, or is removed with its tests. |
| D-4 `tests/interchange/inventree/` | `make test-inventree` failed in `test_the_live_catalogue_imports_repeats_and_rebuilds` with status `partial`. The report skips company 7 with `metadata_conflict`. A live test of record 0165 leaves a company with a role and KN metadata on the stack, which keeps its data, so the gate passed only once per fresh stack. The page said that such companies have no role. The removal did not cause it. Root cause: the live tests share a stack, and nothing restored its state. | Fixed: a session fixture takes the role from earlier test companies. No InvenTree test file changed, and no data of the stack was deleted. Two runs in a row pass on the kept stack. |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| No code reads a package into KN | `tests/interchange/test_import_boundary.py` passes. `kn interchange import` and `--since` are unknown arguments (`tests/interchange/test_package_cli.py`) |
| No code of the exchange names an earlier rule | A search of `src/kn/interchange` finds none. A journal line without `series` or `scale` is refused (`tests/interchange/test_observation_bindings.py`) |
| A rebuild names an archived package and stops | `tests/engine/test_archived_package.py` passes: two rebuilds leave the claims and the journal as they were |
| A full export validates, and two exports are identical bytes | `tests/interchange/test_package_export.py`, `tests/interchange/test_observation_export.py` and `tests/integration/test_stated_export.py` pass |
| The InvenTree import, plan and apply tests pass unchanged | No InvenTree test file changed. The setup of the live stack did, see D-4 |
| The known limits of the import leave the page | [Data interchange](../current/data-interchange.md#package-export) names only limits of the export and of identities |
| `make ci-local` | Passes: static checks, 4253 unit tests, 360 database tests, the history test and SKOS |
| `make test-history` | Passes, 1 test, as a step of `make ci-local` |
| `make test-inventree` | Passes twice in a row, 26 tests each. The first run of this task failed, see D-4 |

The new checks for the command, `--since`, the older journal lines, the newer minor versions and the
archived package failed before the change for the expected reason.

Not run: `make ci-release`. It belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

- Tasks before: 200 (agent 176, human 24). After: 199 (agent 175, human 24).
- Affected capabilities: data interchange, the rebuild, identity reviews and the InvenTree live gate.
- `instance-exchange-design` owns the exchange after the first release and the code of D-3.
