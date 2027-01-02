# Rebuild after a stopped rebuild of a whole archive

## Work contract

```markdown
#### stopped-archive-rebuild

When the first rebuild of an archive without a history stops, the next one loads only a part of the
archive and reports success.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0216](records/0216-ingestion-engine-empty-page-rebuild.md), D-3
- Dependencies: A rebuild writes the identity journal before its transaction commits, and
  `kn.engine.replay_order.journaled_batches` loads a source as a whole only while the journal does
  not know it. Observed on the HTTP and the curated path: three pages of one source are loaded, the
  identity directory is lost, and a rebuild stops before its second page. The next two rebuilds pass
  and hold only the first page: 1 of 3 checkpoints on both paths, with 9 of 11 claims on the HTTP
  path and 2 of 4 on the curated one. By the code an InvenTree import does the same. Packages have
  their own history and do not.
- User-visible outcome: A rebuild that stopped can be repeated, and the repeat loads the whole archive.
- Scope boundary: HTTP, curated and InvenTree batches of an archive without a history of their source,
  until one rebuild has loaded all of them. No change for a source with a history.
- Data and artifact paths: `src/kn/engine/replay.py`, `src/kn/engine/replay_order.py`,
  `src/kn/engine/first_runs.py`, `tests/engine/test_failed_first_load.py`,
  `tests/integration/test_inventree_replay.py`.
- Execution path: Add the observed case as a failing test. Then keep the names of the batches to
  load as a whole before the first of them is loaded, and remove them after the last one. Settle
  what a source run between the two rebuilds does, because its load would come before the older
  pages in the journal.
- Acceptance gates: After a rebuild that stopped at any page, two more give the claims and
  checkpoints of a rebuild that did not stop, on each path. A source run in between loses no page
  without a report. A failed run keeps only its own batch out, as before. `make ci`,
  `make test-inventree` and the changed database tests pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#batches-that-a-rebuild-loads).
```

## Failure cases

An archive without a history is a raw archive whose source the identity journal does not know. Each case
holds on the HTTP, the curated and the InvenTree path unless it names one.

- Order and time:
  - The archive holds the same content twice with another page in between, and the rebuild stops after
    the first of them. The repeat ends at the checkpoint of the last page.
  - A page was unchanged when it was fetched, and the rebuild stops some pages later. The repeat does
    not load the unchanged page a second time.
  - The source runs or replays between the two rebuilds. It is refused with a report, archives
    nothing and states nothing. After the repeat it runs again.
  - A retention sweep runs between the two rebuilds. It states nothing before the older pages.
- Recovery:
  - The rebuild stops before any page, or inside the load of a page after the journal has its matches.
    Two more rebuilds give the claims and checkpoints of a rebuild that did not stop.
  - The repeat stops too. The next one still loads the whole archive.
  - A run that failed before the first rebuild stays out of each repeat.
  - Every page of the source is withdrawn after the stop. The next rebuild ends, and the source runs
    again.
- Bad input: The file with the names is unreadable. A run and a rebuild stop, as before.
- Scale: The file of a source is written once before and once after its pages are loaded, not for
  each page.

## Implementation and decisions

Work started from revision `4e961ba` with a clean checkout. No dependency was unmet.

- The file of the first runs has a third list, `rebuilding`. A rebuild names there every run that it
  loads as a whole, of all sources, before it loads the first one, and removes the names after the last
  one (`kn.engine.whole_archive`). The list is in the file that already tells which batches were loaded,
  and it is lost together with the journal, so a copy of the archive alone is still loaded as a whole.
- A repeat gives the named batches no place from the journal. They are loaded in the order of their
  captures, as in the rebuild that stopped. With the journal places of the loaded ones, a page that
  repeats the content of the first page would be loaded before the pages between them.
- A source run or replay between the two rebuilds is refused before its attempt is registered, with the
  rule `stoppedRebuild`. This is the way in which a run is refused after an interrupted run
  (`interruptedRun`) and for an ended source (`retentionEnded`).
- Rejected: to let the run load and place the older pages before it in a later rebuild. The journal
  is append-only, and its order decides which version is current, so the older page would become the
  current one.
- Rejected: to remove each name after its page. That writes the file once for each page, and the order
  of the rebuild would be lost.
- A batch that the stopped rebuild passed and that the journal does not cite stays out of the repeat.
  The InvenTree test showed the need: an unchanged import was compared with the records of a later
  import and loaded a second time.
- An unreadable file of names now refuses a run, a replay and a rebuild in the same way, with
  `E_RAW_ARCHIVE` and the reason `first_runs`. Before, only a run before the first load read it in
  advance and ended `failed` with `integrity_lost`. Two tests changed their expected error.
- The stored file got a list with a default, so a file without it still reads. No contract or
  migration changed.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/unknown_claims.py` | A page is loaded, `DATA_DIR/identity/` is lost, the database stays, and a retention sweep withdraws the page. Observed on the HTTP and the curated path: `kn raw enforce-retention` ends with a `KeyError` in `kn.engine.claim_renewals`, after the archive has the tombstones. Expected: a clear refusal that changes nothing. Root cause: the guard of a sweep checked only for claims that the database does not know, not for claims that the journal does not know. | Fixed. The guard also refuses stored claims whose versions the journal lost, with `claims_not_loaded`. `test_a_sweep_refuses_claims_that_the_identity_journal_lost` failed before and passes. It compares the archive, journal and claims before and after, and a rebuild makes the sweep possible. |
| D-2, `src/kn/engine/whole_archive.py` | A rebuild stops, every page of the source is then withdrawn, and the next rebuild ends. The source stayed refused with `stoppedRebuild`, because names were removed only for sources that still have a page. Found in the review of the first version of this change. | Fixed. A rebuild that ends removes the names of every source. `test_a_source_whose_pages_were_all_withdrawn_runs_after_the_repeat` failed before and passes. |
| D-3, `src/kn/interchange/inventree/imports/` | The identity journal of an InvenTree source is lost and its exchange ledger is kept. Measured with a temporary test: after a rebuild the next unchanged run is `partial` with 4 `binding_conflict`. Suspected: an effect of the stopped rebuild. | False alarm. A rebuild that did not stop gives the same result. The ledger binds objects whose IDs are gone, and the run reports each conflict. Both journals belong to one backup. With both lost the run is `not_modified`. |

## Acceptance evidence

Status: accepted.

- Before the change all eight HTTP and curated cases failed. The repeat held 1 of 4 checkpoints.
- After a rebuild that stopped before any page, inside a load, or twice, two more give the claims
  and checkpoints of a rebuild that did not stop, on the HTTP, curated and InvenTree path.
- A source run or replay in between is refused, and the archive and the journal do not change.
  After the repeat the source runs. A sweep in between is refused too, by its existing guard.
- A failed run keeps only its own batch out of each repeat.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 3,185 unit tests |
| `make test-inventree` | Passed: 31 tests on the disposable stack |
| `make test-integration` on the changed tests, the source replays, the recaptures, the unchanged, late and retired pages, the raw and curated rebuilds, the archived package and the InvenTree replay and recapture | Passed: 173 tests |
| `make ci-task` | Passed on the final tree |

After these gates only this record changed. `make ci-local` did not run, because the task does not
name it. `make ci-release` belongs to the group audit and did not run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 197 tasks, 173 agent and 24 human, with 158 CLEAR and 14 from discovered work. After: 196
  tasks, 172 agent and 24 human, with 157 CLEAR and 13 from discovered work. One task was accepted and
  none joined.
- The group audit no longer requires this task. `inventree-refused-objects` is the next one.
- Affected: `ingestion-engine` and `inventree-exchange`, rebuilds of an archive without a history,
  and the format of `DATA_DIR/identity/first-runs/`. Registry status and human prerequisites are
  unchanged.
- No contract or migration changed and no local raw archive is configured, so no `make db-rebuild` was
  needed.
