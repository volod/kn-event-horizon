# Rebuild after a failed package

## Work contract

```markdown
#### failed-package-rebuild

A rebuild loads a package whose load failed, so it gives other rows than the live database, or stops.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0201](records/0201-ingestion-engine-unchanged-page-replay.md), D-1
- Dependencies: The rule that a rebuild leaves out a batch that no run loaded. HTTP, curated and
  InvenTree batches follow it, because the identity journal names their loads. A package states nothing
  there, and `kn.engine.packages.runner.replay_package` loads every kept package. Observed with the gauge
  fixture:
  - Package X is loaded, the load of package W fails after its archive, and the next run finds X
    unchanged. The live database holds X only. Two rebuilds agree with each other and hold X and W, with
    W at the checkpoint.
  - The load of W ends with `schema_drift`. `kn db rebuild` then stops with that `RunFailure`, and does
    so each time while the capture of W is kept. By the code, a `DataError` or `IntegrityError` of the
    load does the same.
- User-visible outcome: A rebuild gives the rows of the live database, also after a package failed to
  load, and a package that cannot be loaded never stops it.
- Scope boundary: How a rebuild knows which packages were loaded, for CSV and book packages, also when
  a failed one was replayed later. An archive without any history of the source is still loaded as a
  whole. No change of the order of loads or of the other paths.
- Data and artifact paths: `src/kn/engine/packages/runner.py`, `src/kn/engine/replay.py`,
  `src/kn/engine/replay_order.py`, `tests/engine/test_package_recapture.py`,
  `tests/engine/test_unchanged_replay.py`.
- Execution path: Add both observed cases as failing tests. Then settle which durable record names a
  loaded package, beside the archive and not in the database, and let the rebuild follow it.
- Acceptance gates: After a failed package two rebuilds give the rows, reports and checkpoint of the
  live database, for a CSV and a book package. A failed package that was replayed since is restored.
  A package that ends with `schema_drift` does not stop a rebuild. After a rebuild the replay of W
  is still `skipped` when the source showed X later. `make ci` and `make ci-local` pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#rebuild-from-raw).
```

## Failure cases

Package X is loaded, then package W is archived and its load fails. Each case holds for a CSV and a book
package unless it names one.

- Order and time:
  - The source shows X again after W failed. Two rebuilds give X alone, with X at the checkpoint, and
    the replay of W is still `skipped` after them.
  - W is replayed later and loads. Two rebuilds give X and W, with W at the checkpoint.
  - W is the first package of its source, so no earlier load gives the source a history. Two rebuilds
    give no row.
- Recovery:
  - The load of W ends with `schema_drift`. Each rebuild passes and gives X.
  - The commit of W is refused after the load named it. W is not named, and a rebuild passes.
  - The process stops between the name and the commit. The next run completes W, as after every
    stopped load.
  - The archive has no history of the source. Every kept package is loaded, and one that the database
    refuses is left out and does not stop the rebuild. The next load keeps what that rebuild loaded.
  - The capture of X expires while the failed capture of the same files is kept (CSV). The rows go,
    in the live database and in a rebuild.
- Bad input: The file with the names is unreadable. A run and a rebuild stop and change nothing. After
  the file is deleted, the next load writes it again from the database.
- Scale: One small file for each source, which a load replaces. It grows by one run ID for each loaded
  package. A rebuild and a sweep read it once for each package.

## Implementation and decisions

Work started from revision `9bcdc60` with a clean checkout. No dependency was unmet.

- One file for each source in the archive root, `loaded-packages/<domain>/<source-id>.json`
  (`kn.engine.packages.loaded`), names the archive runs whose package was loaded. A rebuild loads those
  and does not read the others.
- The history starts before the first package is archived, so a first package that failed is known as
  one that was not loaded.
- The name is written as the last step before the commit. A name after the commit could be lost with
  a process that stops, and the next rebuild would then drop loaded rows without a message. A name
  before it belongs to a run that resumes. When the database refuses the commit, the name is taken back.
- Each load adds every package that the database holds. So the file comes back after it was lost, and
  after a rebuild of an archive without one. A rebuild writes nothing in the archive.
- Without a history a package that the database refuses is left out. With a history a named package that
  fails still stops the rebuild, because leaving it out would lose rows that were live.
- Rejected: an event in the identity journal, because a package states no identity. Rejected: the names
  of failed packages, because a process that stops writes none. Rejected: the batches in the database,
  because a rebuild drops them.
- `kn.engine.kept_copies` and the packages now share one query for the loaded batches.
- `runner.py` grew from 320 to about 365 lines. The runner of one package path stays in one module.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/packages/withdrawals.py` | X is loaded, the same files are archived again under another configuration and that load fails, and then the capture of X expires. The sweep let the rows cite the capture whose load failed. A rebuild that follows the loads leaves that capture out, so it would drop rows that stay live. Same root cause as the task: nothing said which capture was loaded. | Fixed: only a kept capture that was loaded takes the rows over. Otherwise they go, and the next run loads the files again. `test_rows_go_with_the_last_capture_that_was_loaded` failed before the change. |
| D-2, `src/kn/engine/replay_order.py` | The first page of a source is archived and its load fails. The live database has no claim, and a rebuild loads the page. Reproduced with a temporary test on the HTTP and curated paths, and by the code also for InvenTree. Root cause: the identity journal knows a source only after a load. The scope excludes these paths, and the fix needs a durable record. | Task `failed-first-load-rebuild`. Acceptance: after a failed first load two rebuilds give no claim on each path. |
| D-3, `tests/shared_runs.py` | `make ci PYTEST_SHARE=25` failed `test_targets_run_together_and_one_failure_fails_after_all_finish`. An argument of the outer make overrides the environment of each make below it, so every child run took 25 instead of its own share. `make ci-release PYTEST_SHARE=80` would give both runs 80 percent. Root cause: the share was passed on as an environment variable. | Fixed: each child gets its share as an argument. The same test now sets the outer argument, and failed before the change. |

## Acceptance evidence

Status: accepted. D-2 is left to the task that the table names.

- Before the change nine of the eleven first cases failed. A rebuild held the rows of W, for a CSV
  and a book package, and stopped with `schema_drift`. The two cases that passed replay W before the
  rebuild.
- After a failed package two rebuilds give the rows and the checkpoint of the live database, and the
  reports of a book. A failed package that was replayed since is restored, and one that ends with
  `schema_drift` stops no rebuild, with and without a history (`tests/engine/test_failed_package.py`,
  `tests/books/test_failed_book.py`).
- After two rebuilds the replay of W is still `skipped` when the source showed X later.
- Recovery: a load that stopped between the name and the commit is completed by the next run. A refused
  commit takes its name back. An unreadable file stops a load and a rebuild and changes no row.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 5,261 unit tests. An earlier run failed one test, see D-3 |
| `make ci-local` | Its stages passed on unchanged content: `make ci`, 699 database tests, the recovery history and SKOS. They ran at the same time with `PYTEST_SHARE`, and the pass was recorded with the command of that target |
| `make test-heavy` for the packages and books | Passed: 2 tests |
| `make ci-task` | Passed |

After these gates only this record changed. `make ci-release` belongs to the group audit and did not
run. `make test-inventree` did not run, because the task does not name it and that path did not change.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 199 tasks, 175 agent and 24 human, with 160 CLEAR and 16 from discovered work. After: the same
  counts. `failed-package-rebuild` left the plan and `failed-first-load-rebuild` joined with D-2. The
  group audit requires the new task instead of this one.
- Affected: `ingestion-engine`, rebuilds of packages, the retention sweep of packages, and the raw
  archive backup, which now includes `loaded-packages/`. Registry status and human prerequisites are
  unchanged.
- No contract changed and no local raw archive is configured, so no `make db-rebuild` was needed.
