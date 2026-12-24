# Package identity display

## Work contract

```markdown
#### package-identity-display

SATCOM and book import lines still print full 64-character package identities that an operator
only compares by eye.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: [Record 0129](records/0129-data-contracts-digest-display-policy.md) discovered work.
  Observed: `cli.validated`, `cli.imported`, `cli.already_imported`, `cli.satcom_fetched` and
  `cli.satcom_not_modified` print the SATCOM `import_id`, and `cli.book_ok` prints the book
  `snapshot_identity`, each a full SHA-256 value. The shared helper `kn.i18n.display.display_digest`
  and the policy in [record 0124](records/0124-adhoc-compact-key-study.md) decision 5 already exist.
- User-visible outcome: SATCOM and book human lines show a 12-character identity prefix, and
  `--json` keeps the full value.
- Scope boundary: The human templates and renderers of these six messages and their tests. Paths an
  operator types back, such as the staging directory, JSON output, manifests and stored values keep
  their full form. No prefix input resolution.
- Data and artifact paths: `src/kn/i18n/`, `tests/i18n/`, `tests/e2e/`.
- Execution path: Add failing regressions that these human lines carry no 64-hex identity outside a
  path and that `--json` still does, then route each identity through `display_digest`.
- Acceptance gates: Each of the six lines shows exactly the first 12 lowercase hexadecimal characters
  of its identity, and a printed path is unchanged. `--json` output keeps the full identity. The
  catalog check and `make ci` pass.
- Documentation target: [Data contracts](current/data-contracts.md) and
  [Book sources](current/book-sources.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 163 tasks, 141 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=153, MODEL=10. Priority
agent task: `package-identity-display`. Work started from revision
`2e3352368564e8dbf92d7b308621a1ee81644fc6`. Dependencies met: `kn.i18n.display.display_digest`
exists, and record 0124, decision 5, states the display policy.

- Order and time: A repeated run (`already_imported`, `not_modified`) shows the same prefix as the
  first run, because the prefix depends only on the identity. Test:
  `test_a_repeated_run_shows_the_same_prefix`.
- Recovery: Human lines change no stored state. A printed path keeps its full form even where it
  embeds the full identity (the SATCOM archive directory is named by `import_id`), so the operator
  can still open it; `--json` keeps the full identity. Test:
  `test_package_lines_show_a_prefix_and_json_keeps_the_identity`.
- Bad input: The identity field alone is abbreviated, never a 64-hex run found elsewhere in the
  line, so a path is not rewritten. `display_digest` already refuses a value that is not a full
  lowercase digest (`test_display_digest_refuses_a_non_digest`). No command takes a package
  identity as input, so no displayed prefix can be typed back. Test: the path assertions in
  `test_package_lines_show_a_prefix_and_json_keeps_the_identity`.
- Scale: The real 28-table SATCOM package validates through the subprocess CLI with a 12-character
  prefix in its human line and the full `import_id` in its `--json` manifest. Test:
  `test_real_package_validation_and_compilation`.

## Implementation and decisions

`kn.i18n.display.with_display_digest(result, field)` returns a copy of a result with one digest
field passed through `display_digest`; the result that `--json` serializes is unchanged. It is the
one place that abbreviates a field: `kn.i18n.output` uses it for `import_id` in every SATCOM line
(`_artifact_result`) and for `snapshot_identity` in `cli.book_ok`, and the InvenTree `_shown`
helper now calls it in place of its own copy.

Only the identity field is abbreviated, never a 64-hex run found elsewhere in the line. The SATCOM
archive path is `$DATA_DIR/satcom-import/<import_id>` and the book report path holds the 64-hex
import key; both print whole. The staging path is named by a random run ID and also prints whole.
The message templates did not change, so the catalog keys and placeholders stay the same.

The regressions use fixed results with realistic paths in `tests/i18n/test_package_identity_display.py`
and six goldens in `tests/i18n/goldens.json`. `test_real_package_validation_and_compilation` now
expects the prefix from the real 28-table package through the subprocess CLI and checks that the
`--json` manifest keeps the full `import_id`. A real book import, run by hand from the book-ocr
fixture package in a scratch directory, printed
`Book package 61bd3add7438: success. Report: <full path>` and then `not_modified` with the same
prefix; `--json` kept `snapshot_identity` whole.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| Domain INFO logs share stderr with operator lines, because `kn.cli.main` configures the root logger at INFO with `%(message)s`. A repeated real book import printed `book package <64 hex> is unchanged` (from `kn.books.importer`) above the abbreviated `cli.book_ok` line, and under `--json` the same text line preceded the JSON object on stderr. `kn.interchange.export.package` and `kn.interchange.importer` log full package digests the same way. Outside the six templates this task names. Capability: localization (CLI and machine output), book sources | Forward task `operator-stream-diagnostics` in `compact-keys`, accepted in [record 0131](0131-localization-operator-stream-diagnostics.md) |

## Acceptance evidence

Status: accepted.

- Failing first: with the regressions and goldens added and no code change,
  `uv run pytest tests/i18n/test_package_identity_display.py` failed all eight cases (six lines and
  two repeated-run pairs), each line holding the full 64-hex identity.
- `uv run pytest tests/i18n tests/e2e/test_cli.py tests/books`: exit 0. Skipped: database-backed
  book archive tests (`KN_TEST_DATABASE_URL is not set`), which this change does not touch.
- Gate, 12-character prefix and unchanged paths:
  `test_package_lines_show_a_prefix_and_json_keeps_the_identity` for `cli.validated`,
  `cli.imported`, `cli.already_imported`, `cli.satcom_fetched`, `cli.satcom_not_modified` and
  `cli.book_ok`: the line equals its golden, its only identity token is the first 12 characters,
  every printed path (archive named by the full identity, staging, report holding the import key)
  appears whole, and no 64-hex value remains outside those paths.
- Gate, `--json` keeps the full identity: the same test compares the `--json` output with the full
  result, and `test_real_package_validation_and_compilation` checks the real package's manifest
  `import_id`.
- Gate, catalogs: `make ci` prints `[catalogs] 0 finding(s)`.
- `make ci` before the review: exit 0, 2702 passed; catalogs, doc links, spec-plan and research
  register 0 findings. Final `make ci` on the closed tree: see Handoff.

## Task review

Reviewed the working tree on base `2e3352368564e8dbf92d7b308621a1ee81644fc6` in a fresh
general-purpose subagent (model not reported; same family as the author). Verdict: `pass`. The
reviewer ran six mutation probes on a temporary copy (book, validated, not-modified and
already-imported lines left whole, archive path truncated, `--json` given the abbreviated
`import_id`); each failed the new tests. It also confirmed the book importer log line is the only
other identity print on these paths, which the discovered work already schedules.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | A stored `import.json` whose `snapshot_identity` is not a full lowercase digest makes the human line of a repeated `kn book import` raise `ValueError` outside the CLI error handling; `--json` is unaffected. Reproduced with a stubbed result `snapshot_identity="9A1B2C3D4E5F"`: `ValueError display_digest needs a full lowercase SHA-256 digest` | Accepted: every producer writes a SHA-256 `hexdigest`, so only a hand-edited file reaches it, and printing a malformed value as if it were an identity would hide the corruption. Listed under [book source known limitations](../current/book-sources.md#known-limitations) with its reopening condition |

## Handoff

No remaining work in this task. `operator-stream-diagnostics` owns the domain log lines that still
print full identities beside operator output.

Plan: `package-identity-display` removed; `operator-stream-diagnostics` added to `compact-keys` and
to the `Requires` of `compact-keys-implementation-audit` in its place. Before: 163 tasks (141
agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15). After: 163 tasks
(141 agent, 22 human; same statuses). Priority agent task: `operator-stream-diagnostics`.

Final `make ci` on the closed tree, after the review disposition and plan edits: exit 0, 2702
passed; catalogs, fixture check, Markdown, doc links, spec-plan and research register 0 findings.
