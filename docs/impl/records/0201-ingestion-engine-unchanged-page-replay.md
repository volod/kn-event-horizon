# Replay of a page older than an unchanged one

## Work contract

```markdown
#### unchanged-page-replay

An operator who replays a failed older page puts its values over newer ones that the source has confirmed
since.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0190](records/0190-object-identity-late-middle-versions.md), D-6
- Dependencies: The rule that an operator replay skips a batch older than the last loaded one
  (`kn.engine.snapshot_state.replays_older`). A run with an unchanged page reports `not_modified`, and
  neither the checkpoint nor the identity journal learns its capture time. Observed: a page with the
  name X is loaded in January. The load of a page with the name W fails in February. In March the source
  shows X again and the run reports `not_modified`. `kn source replay --archive-run-id` of the
  February run then loads W, makes one claim and advances the checkpoint from 1 to 2. W stays current
  until the page changes again or the next run loads X.
- User-visible outcome: A replay of an older page never replaces what the source showed later.
- Scope boundary: The time of the last unchanged fetch in operator replays on the HTTP, curated,
  package and InvenTree paths. No change of rebuilds, which follow the load order.
- Data and artifact paths: `src/kn/engine/snapshot_state.py`, `src/kn/engine/snapshot.py`,
  `src/kn/engine/packages/runner.py`, `src/kn/interchange/inventree/imports/apply.py`,
  `tests/engine/test_source_replay.py`.
- Execution path: Add the observed case as a failing test for each path. Then settle where the time of
  an unchanged fetch is kept, also when its capture has expired, and compare a replay with it.
- Acceptance gates: On each path the replay of the February page after the unchanged one of March
  reports `skipped`, adds no claim and leaves the checkpoint. Without the page of March it is loaded.
  Two rebuilds give identical claims, facts and journal. `make ci`, `make ci-local` and
  `make test-inventree` pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).
```

## Failure cases

Page X is loaded in January, the load of page W fails in February, and in March the source shows X
again. Each case holds on the HTTP, curated, package and InvenTree paths unless it names one.

- Order and time:
  - The replay of W after the unchanged page reports `skipped`, adds no claim and leaves the checkpoint.
    Without the page of March it is loaded.
  - The load of March failed too, and an operator replays it before W: its page counts as shown in March.
  - A later page Y was loaded since: the unchanged fetch of X no longer matters, only the time of Y.
  - Two unchanged fetches come with the clock set back between them: the later time counts.
  - HTTP: the source confirms the page with a 304.
  - Package: the files are an earlier package that KN already holds, or a purged one that stays out.
- Recovery:
  - The database is rebuilt between March and the replay: the replay is still skipped. A package run
    that finds nothing new archives nothing, so the archive alone does not know its time.
  - The capture of March is withdrawn: the same.
  - A rebuild and a retention sweep write no time of their own.
- Bad input: The kept time is unreadable: a replay fails with `integrity_lost` and loads nothing,
  and the next unchanged fetch writes it again.
- Scale: One small file for each source, which an unchanged run replaces. A replay reads one file more.

## Implementation and decisions

Work started from revision `18ea2bd` with a clean checkout. No dependency was unmet.

- The time of an unchanged fetch is kept in one file for each source in the archive root,
  `unchanged/<domain>/<source-id>.json` (`kn.engine.last_unchanged`). `replays_older` compares a replay
  with the later one of this time and the last capture of the loaded batch.
- Rejected: the attempts in the database, because a rebuild creates them again from the archive, and
  a package run that finds nothing new archives nothing. Rejected: a search in the archive for the
  same content, for the same reason, and because the content of an InvenTree import also depends on
  the exchange ledger. Rejected: an event in the identity journal, because an unchanged page adds
  none.
- The file names the batch that was loaded last. A later load ends what it said, so a clock that was
  wrong once does not block replays after the next load. For one batch the latest time counts.
- A package that the source shows again counts also when it is not the last loaded one, or when it was
  purged and stays out: the state that KN then holds was confirmed.
- A replay that says nothing new counts at the time of its capture. A later page whose load failed
  counts only once it is replayed, which the page now states.
- An unreadable file stops a replay, because the lost time can be later than the page. A fetch of now
  writes it again.
- `package_operation` ends every failure through one function, which keeps it under the complexity limit.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/packages/runner.py` | Package X is loaded, the load of W fails after its archive, and the next run finds X unchanged. Two rebuilds agree with each other, but hold X and W while the live database holds X. When the load of W ends with `schema_drift`, `kn db rebuild` stops with that error each time. Expected: the rows of the live database. Root cause: no durable record says which packages were loaded, so a rebuild loads each kept one. Reproduced with two temporary tests. The scope excludes rebuilds, and the fix needs a new record. | Task `failed-package-rebuild`. Acceptance: two rebuilds give the live rows after a failed package, and one that ends with `schema_drift` stops no rebuild. |
| D-2, `docs/impl/current/ingestion-engine.md` | The page said that the first rebuild loads a batch whose load stopped before the journal. The code leaves it out on the HTTP, curated and InvenTree paths, as another section of the page states. An operator would expect values that do not come. | Fixed: the page states the present rule. The `rebuilt` cases of `tests/engine/test_unchanged_replay.py` and `tests/integration/test_inventree_replay.py` compare a failed page with two rebuilds. |
| D-3, `src/kn/engine/replay_order.py` | Each rebuild warned for every unchanged InvenTree import that nothing orders its loads. The import and its last part have the same time, and the check counted batches. One run is one load, so the warning was false and hid real ones. | Fixed: the check counts runs. `test_the_batches_of_one_run_are_not_reported_as_tied`. |

## Acceptance evidence

Status: accepted. D-1 is left to the task that the table names.

- Before the change the new cases failed for the expected reason: the replay of the February page ended
  `success` and moved the checkpoint on the HTTP, curated and InvenTree paths. The package cases first
  failed for a mistake in their fixture. With the corrected fixture and the new comparison switched
  off, the two cases of an older package failed with the reported defect.
- On each path the replay after the unchanged page ends `skipped`, adds no claim and leaves the
  checkpoint. Without that page it is loaded. A 304, a purged package, an earlier package that
  returns and a replayed unchanged page count too (`tests/engine/test_unchanged_replay.py`,
  `tests/integration/test_inventree_replay.py`, `tests/engine/test_last_unchanged.py`).
- On the HTTP, curated and InvenTree paths the replay is also skipped after a rebuild, and two rebuilds
  give identical claims, facts and journal. For HTTP and curated pages this also holds after the capture
  of the unchanged page was withdrawn. A package that was loaded gives identical rows. After a failed
  package that was not replayed, two rebuilds agree with each other and not with the live database, see
  D-1.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 5,175 unit tests |
| `make ci-local` | Its stages passed on unchanged content: `make ci`, 657 database tests, the recovery history and SKOS. `make ci` ran beside `make test-group`, with `PYTEST_SHARE` 30 and 70, to save time. The pass was recorded with the command of that target |
| `make test-inventree` | Passed: 26 tests |
| `make test-heavy` for packages, books, snapshots and the InvenTree import | Passed: 8 tests |

After these gates only this record changed. `make ci-release` belongs to the group audit and did not
run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 200 tasks, 176 agent and 24 human. After: the same counts, with 161 CLEAR and 17 from discovered
  work. `unchanged-page-replay` left the plan and `failed-package-rebuild` joined with D-1. The group
  audit requires the new task instead of this one.
- Affected: `ingestion-engine`, operator replays on all four paths, the raw archive backup, and the
  warnings of a rebuild. Registry status and human prerequisites are unchanged.
- No contract changed, so this task needs no `make db-rebuild`.
