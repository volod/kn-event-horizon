# Out-of-range source instants

## Work contract

```markdown
#### out-of-range-source-instants

A source package or a semantic snapshot can state a timestamp whose UTC value is outside the
calendar. PostgreSQL stores it, and every later read of that row fails.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: [Record 0147](records/0147-evidence-model-out-of-range-instants.md), discovered work
  D-1 and D-2. Observed for `0001-01-01T00:00:00+01:00` and `9999-12-31T23:59:59-01:00`:
  - `_timestamp` in `src/kn/engine/packages/cells.py` and the row check in
    `src/kn/semantic/structure.py` accept both. PostgreSQL keeps them in the years 1 BC and 10000,
    which psycopg refuses to load.
  - `kn raw enforce-retention --at` ends in an `OverflowError` traceback, from `read_policy` in
    `src/kn/engine/retention.py`. `_utc` in `src/kn/engine/checkpoints.py` raises the same error.
  - `valid_offset_timestamp` in `src/kn/sources/config/schema.py` accepts both in a source
    configuration, and `CaptureScope` in `src/kn/archive/ledger_model.py` in a reindex scope.
- User-visible outcome: Each of these inputs refuses such a timestamp with its normal error, and no
  stored row becomes unreadable.
- Scope boundary: Timestamps stated in source packages, semantic snapshots, source configurations and
  `kn raw` options, and the row models generated from contracts. Accepted timestamps and their stored
  form stay unchanged.
- Data and artifact paths: `src/kn/engine/`, `src/kn/semantic/`, `src/kn/sources/`,
  `src/kn/archive/`, `src/kn/contracts/`, `generated/`, `tests/`.
- Execution path: Add both values of `tests/instants.py` as failing cases at each input and to a
  generated row model. Then check them with `utc` of `src/kn/review/model.py`, or move that rule to a
  module that every input can import.
- Acceptance gates: Each input refuses both values with its normal error before it changes the
  archive, a journal or a table. Each accepts the first and last UTC instants. A search for
  `astimezone` and `fromisoformat` in `src/kn/` finds no stated time that skips the rule. `make ci`
  passes.
- Documentation target: [Data contracts](current/data-contracts.md) and
  [Raw archive](current/raw-archive.md).
```

The work started from revision `59fe482`.

## Failure cases

"Both values" are `0001-01-01T00:00:00+01:00` and `9999-12-31T23:59:59-01:00` of `tests/instants.py`.
Their UTC value is one hour before the first or after the last instant of the calendar.

- Order and time:
  - The first and last UTC instants are accepted at each input, stated in UTC or with an offset.
  - A checkpoint at each of them is stored in PostgreSQL and read back.
    (`tests/integration/test_ingestion_state.py`)
- Recovery:
  - A package that states either value is refused before the archive exists.
    (`tests/engine/test_instants.py`)
  - `kn raw enforce-retention` and `kn raw reindex` refuse both values and leave the archive and the
    index as they were. (`tests/archive/test_instants.py`)
  - A refused checkpoint leaves no revision. (`tests/integration/test_ingestion_state.py`)
- Bad input:
  - Both values are the normal error of a package cell, a semantic snapshot, a source configuration,
    a reindex scope, a retention cutoff, an archive capture and a generated row model.
- Scale: does not apply. Each check reads one value.

## Implementation and decisions

- `utc` moved from `src/kn/review/model.py` to the new `src/kn/instants.py`, which imports nothing from
  KN. The archive could import the review module only with the contract compiler and the review
  vocabulary. The `Instant` type stays in the review module, and importers of `utc` changed their
  import only.
- `stated` in the same module checks a time and returns it with its stated offset. Package cells and
  the archive documents use it, so their accepted values and stored form did not change.
- Every timestamp of an archive document has the checked type `Moment`, not only those of
  `CaptureScope`. A manifest or tombstone with such a time gets the archive error of a malformed one.
- `prepare`, `withdraw` and `enforce` of the archive refuse such a time with the codes that they
  already gave for a time without an offset. `Archive.enforce_retention` takes the value of `--at`.
- `_utc` of `src/kn/engine/checkpoints.py` repeated the rule and is removed. The text of its error
  for a missing offset is now that of `utc`.
- A generated row model imports nothing from KN, so its module holds a copy of the rule. Modules of
  contracts without a timestamp did not change. No contract digest or other artifact changed.

The search of the acceptance gate, over `astimezone`, `fromisoformat`, `strptime` and
`AwareDatetime` in `src/kn/`:

| Place | Why no stated time skips the rule |
| --- | --- |
| `instants.py`, `contracts/templates.py` | The rule and its generated copy |
| `engine/packages/cells.py`, `engine/retention.py`, `semantic/structure.py`, `sources/config/schema.py`, `interchange/values.py`, `interchange/export/select.py`, `interchange/inventree/imports/pages.py` | Call the rule on the parsed value |
| `operations.py`, `archive/model.py`, `archive/ledger_model.py`, `archive/ledger.py` | The values are fields of type `Moment` |
| `identity/tracking/mapping.py`, `identity/calibration/` | The values become `Instant` fields |
| `semantic/policies.py`, `interchange/export/ties.py`, `interchange/import_values.py`, `interchange/inventree/imports/wire.py`, `engine/profile.py` | Read a value that one of the checks above accepted |
| `engine/http/retry.py` | A `Retry-After` header; an overflow means no stated delay |
| `sources/status.py` | Reads the clock and times that PostgreSQL returned |
| `date.fromisoformat` in five modules | Dates without a time have no UTC value |

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: KN does not set the time zone of its database sessions. In a session of `America/New_York`, psycopg raises `DataError` for the first UTC instant, and in one of `Europe/Kyiv` for the last. The Compose server uses `Etc/UTC`, so the reads work there. Affects `data-contracts` | Task `utc-database-sessions` |
| D-2: A package cell and a generated row model cut `2026-01-01T00:00:00.1234567Z` to `.123456` without an error, while the JSON Schema of the same field refuses it. No registered package dataset has a timestamp column. Affects `data-contracts` | Task `row-timestamp-precision`, dropped in [record 0152](0152-adhoc-task-growth-control.md) and listed as a [known limitation](../current/data-contracts.md#observed-package-and-limitations) |

## Acceptance evidence

Status: accepted.

Before the fix each refusal test failed, because the input accepted the value or raised
`OverflowError`. The tests for the first and last instants passed before and after.

| Gate | Evidence |
| --- | --- |
| Normal error, before the archive, a journal or a table changes | `tests/engine/test_instants.py`: a package run step gives `dataset_rows`, and no archive exists. `tests/archive/test_instants.py`: `kn raw enforce-retention --at` and `kn raw reindex --since` and `--before` give `E_RAW_ARCHIVE`, and every archive and index file is unchanged. `tests/integration/test_ingestion_state.py`: no checkpoint revision. The checks of `tests/semantic/test_policies.py` and `tests/sources/test_config_enablement.py` run before any load |
| Generated row model | `tests/contracts/test_templates.py`: native and JSON input of a required and an optional field |
| First and last UTC instants accepted | The same files, in UTC and with an offset. PostgreSQL returns both from a checkpoint |
| Search for `astimezone` and `fromisoformat` | The table under [Implementation and decisions](#implementation-and-decisions) |
| `make ci` passes | Passed on the tree with the updated plan: 3,530 unit tests and no findings |

`make ci-task` on the same tree widened to the group gate: 3,530 unit tests, 339 database tests, the
recovery history and the SKOS check passed.

Not run: `make test-inventree`, because the InvenTree reader changed only an import, and
`make ci-release`, because no gate names it.

## Task review

Reviewer: a fresh subagent, model not reported, on the uncommitted tree over `59fe482`. Verdict: pass,
with no blocker or major finding. A recheck of the fixes by the same reviewer passed with no new
finding.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | An accepted time at an end of the calendar cannot be read in a session that is not in UTC: the checkpoint test fails with `PGTZ=Europe/Kyiv` | Same as D-1: task `utc-database-sessions`. [Data contracts](../current/data-contracts.md#stated-timestamps) states the condition |
| R-2 | minor | The archive test of the retention cutoff passed without the check of `at`, because `withdrawn_at` defaults to it | Fixed: the test gives a valid `withdrawn_at` and fails without the check |
| R-3 | minor | No test failed when the time fields of stored archive documents lost their check | Fixed: tests read a manifest, metadata, a ledger row and a tombstone with both values, and fail without the check of each field |

## Handoff

`utc-database-sessions` owns the remaining discovered work. No other work remains.

Plan: `out-of-range-source-instants` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. Both new tasks added to the group and to that list. Before: 169
tasks, 147 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=132, HUMAN-GATED=13, RUN NEEDED=15. After: 170
tasks, 148 agent, 22 human; CLEAR=133, the other statuses unchanged. Priority agent task:
`record-index-check`.

Registry: `data-contracts` keeps its status `planned`, because open tasks serve it.
