# Interchange package export

## Work contract

```markdown
#### interchange-package-export

The early interchange schema needs a runtime exporter once canonical selection and change
tracking are available.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Dependencies: The [interchange contract](current/data-interchange.md).
- User-visible outcome: `kn interchange export` writes an atomic, verified deterministic ZIP
  from one snapshot; `kn interchange validate` checks a package against its declared version.
- Scope boundary: Runtime snapshot queries, full/delta selection, rights filtering and excluded
  counts, packaging and validation. Consume the early contracts without redefining their fields.
- Data and artifact paths: `src/kn/interchange/`, `$DATA_DIR/interchange/<run-id>/`,
  `tests/interchange/`.
- Execution path: Export rebuilt fixture objects, including a merged/retired object, changed
  fields, human review metadata and restricted evidence; verify the manifest and every file.
- Acceptance gates: Two exports are byte-identical and every hash verifies. Restricted data is
  absent and counted. Lifecycle redirects and delta watermarks remain correct. Optional human
  metadata preserves nulls, purpose and target version; unsupported fields appear in the loss
  report. A partial package never becomes visible. The shared [book-rights
  fixture](current/book-sources.md#export-exclusion) passes `check_export` for the package.
  `make ci` passes.
- Documentation target: `current/data-interchange.md` listed in the [areas index](current.md#areas).
```

## Implementation and decisions

Status: accepted. Initial `make plan-status`: 146 tasks, 122 agent, 24 human; agent tasks with
human prerequisites 81; BLOCKED BY HUMAN=10, CLEAR=108, HUMAN-GATED=14, RUN NEEDED=14;
DELIVERY=139, MODEL=7. Priority agent task: `interchange-package-export`.

`kn interchange export` reads one repeatable snapshot and publishes
`$DATA_DIR/interchange/<run-id>/package.zip`. `kn interchange validate` checks a package file
against the contract version it declares. The run id is the SHA-256 of the ZIP. The ZIP uses
stored entries, the timestamp 1980-01-01, and sorted names. `generator_digest` is the SHA-256 of
`kn.interchange.export 0.1.0` plus a newline, so the bytes do not depend on the clock.

Publish verifies the bytes, writes `.package.zip.partial`, verifies that file, and then renames
it. A failed check removes the partial file and an empty run directory. The same bytes at the
final path return that path.

Selection keeps a full snapshot, or a delta of objects and fields revised strictly after
`--since`. The manifest stores that watermark string unchanged. A merge revises the survivor, so
the survivor is in a later delta. Restricted field values are omitted and counted under `rights`.
The loss text does not copy them. An all-null stamp is omitted and is not a loss. A complete
stamp keeps its purpose and target version. An unknown key or a partial stamp is
`verification_unsupported`, and the field value can still be exported. An unknown field loses
without a field ID, because a loss item may name only a catalog field.

The SQL reader exports object classes and canonical facts inside one `REPEATABLE READ` read-only
transaction. Observations and relations are outside this export. Identity attributes stay on the
object when a guarded book audience withholds field values, because an object record requires its
blocking key. That differs from lineage, which hides attributes from an audience that is not
unrestricted. An export with no `--permit` keeps every rights token. Each `--permit` keeps only
the named token and releases no book source.

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Two exports match and every hash verifies | `tests/interchange/test_package_export.py` builds one snapshot twice and calls `verify_bytes` |
| Restricted data is absent and counted | The same test withholds `owner_private` and checks the `rights` count. `tests/interchange/test_package_rights.py` passes `check_export` |
| Lifecycle redirects and delta watermarks stay correct | The fixture exports a merged family, its successor, and a retired part. A March watermark keeps the June changes and leaves the earlier organization out |
| Human metadata and unsupported fields | An all-null stamp is omitted. A stamp with an extra key keeps purpose and target version and adds a verification loss. A wrong-class field and an unknown field are unrepresentable, and the unknown field has no field ID |
| A partial package never becomes visible | A second check failure leaves no `package.zip` and no `.package.zip.partial`. A symlink is refused |
| Book-rights fixture | `tests/interchange/test_package_rights.py` |
| Commands | `tests/interchange/test_package_cli.py` covers text and JSON validate, a truncated ZIP, and export through a stand-in snapshot |

- Package and evolution CLI tests: 12 passed.

  ```bash
  uv run pytest tests/interchange/test_package_export.py \
    tests/interchange/test_package_rights.py \
    tests/interchange/test_package_cli.py \
    tests/interchange/test_evolution_cli.py
  ```

- `make ci`: passed. 1,989 unit tests passed and 256 integration or heavy tests were deselected.
  Catalog, contract, format, lint, typing, complexity, shell, fixture, doc-link, and spec-plan
  checks passed.

## Handoff

The task left the plan. `interchange-package-import` no longer requires it. Its dependency is the
[upgrade chain](../current/data-interchange.md#schema-evolution).
`data-interchange-implementation-audit` requires `exchange-binding-ledger` and
`interchange-package-import`.

`data-interchange` stays `planned`. Package import, the exchange file journal, sync decisions,
and live counterpart calls remain open. Observations and relations are not in this export.
The next agent priority is `exchange-binding-ledger`.

Final `make plan-status`: 145 tasks, 121 agent, 24 human; agent tasks with human prerequisites
81; BLOCKED BY HUMAN=10, CLEAR=107, HUMAN-GATED=14, RUN NEEDED=14; DELIVERY=138, MODEL=7.

Affected capability: `data-interchange`.
