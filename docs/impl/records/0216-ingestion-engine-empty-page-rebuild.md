# Rebuild after a page without valid records

## Work contract

```markdown
#### empty-page-rebuild

A rebuild loads a page without valid records although its load failed, so its checkpoint is not the one
of the live database, and the next run loads a page again that KN already holds.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0208](records/0208-ingestion-engine-failed-first-load-rebuild.md), D-1
- Dependencies: `kn.engine.snapshot.run_snapshot` leaves out a batch that the identity journal does
  not name only when it has records. A loaded empty listing states nothing in the journal, so a
  failed one looks the same. Observed on the HTTP path: page X is loaded, an empty listing is
  archived and its load ends with `integrity_lost`, and the source shows X again. The live database
  has X at checkpoint revision 1, and the next run is `not_modified` without a journal event. After
  a rebuild the empty listing is at revision 2, and the same run ends `success` at revision 3 with 6
  new journal events. By the code a page whose records are all quarantined, and a curated batch, do
  the same. Three durable records now answer a part of the question which batch was loaded: the
  journal, `loaded-packages/` in the archive root and `identity/first-runs/` under `DATA_DIR`.
- User-visible outcome: A rebuild gives the checkpoint of the live database, also after a page without
  valid records failed to load.
- Scope boundary: How a rebuild knows that an HTTP or curated batch was loaded that states nothing
  in the journal, before and after the first load of its source. InvenTree imports and packages have
  such a record. An archive without any history of the source is still loaded as a whole. No change
  of the order of loads.
- Data and artifact paths: `src/kn/engine/snapshot.py`, `src/kn/engine/replay_order.py`,
  `src/kn/engine/first_runs.py`, `src/kn/engine/packages/loaded.py`, `tests/engine/`.
- Execution path: This is the fourth finding about failed loads in a rebuild, after records 0200,
  0201 and 0207. So first list each state of an archived batch (loaded, failed, stopped, replayed
  later, archive without a history) for each path with the promised result, and put the list on the
  current-state page. Add the observed case as a failing test. Then settle one durable record for
  it, and extend an existing one before adding another.
- Acceptance gates: After a failed empty listing, and a failed page whose records are all
  quarantined, two rebuilds give the checkpoint and claims of the live database, on the HTTP and the
  curated path, before and after the first load of the source. The next unchanged run is
  `not_modified`. A loaded empty listing keeps its checkpoint in a rebuild. `make ci` and
  `make ci-local` pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#rebuild-from-raw).
```

## Failure cases

A silent page is one without a valid record: an empty listing, or one whose records are all
quarantined. Each case holds for both kinds on the HTTP and the curated path unless it names one.

- Order and time:
  - The silent page fails after page X was loaded, and the source shows X again. Two rebuilds give the
    live checkpoint, and the next run is `not_modified`.
  - The silent page is the first of its source and fails. Two rebuilds give no checkpoint. Its replay
    then loads it, and two more rebuilds keep it.
  - The silent page is loaded, before and after the first load of a record. Two rebuilds keep its
    checkpoint, also when a page with records failed after it.
- Recovery (empty listing):
  - The process stops between the name and the commit. The next run completes the load.
  - The archive came without its journal. The first rebuild loads the silent page, and the second one
    keeps it although the journal then knows the source.
- Bad input (empty listing): The file with the names is unreadable. The load of a silent page fails and
  leaves the checkpoint, and a rebuild stops. After the file is restored, a rebuild is equal.
- Scale: The file grows by one run ID for each loaded silent page. An unchanged one adds none. A load
  with a valid record does not read the file.

## Implementation and decisions

Work started from revision `75968d5` with a clean checkout. No dependency was unmet.

- The list of states is on the
  [current-state page](../current/ingestion-engine.md#batches-that-a-rebuild-loads). It has one gap that
  this task owned: a page without a valid record states nothing in the journal.
- The file of the first runs has a second list, `silent`, with the runs that loaded such a page. A
  rebuild loads those and leaves out every other batch that the journal does not cite.
- Only pages without a valid record need a name. A temporary test showed that a page whose records are
  all left out states a match for each of them, so the journal cites it.
- The name is written after everything else and before the commit, as for packages. A name after the
  commit could be lost with a process that stops, and the next rebuild would drop the checkpoint
  without a message.
- The first rebuild of an archive without a history names the silent pages that it loads. Otherwise the
  second one would leave them out, because the first one gave the source a history.
- Rejected: `loaded-packages/` in the archive root. A copy of the archive without its journal would
  bring the names along, and then only a part of the archive would be loaded.
- Rejected: an event in the identity journal, because such a page states no identity.
- Rejected: the names of failed runs, because a process that stops writes none.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/replay_order.py` | Pages X and Y are loaded, their only object is retired, and the source shows X, Y and X again. Each load leaves the record out and states only a match. Measured with a temporary test: the live checkpoint is X at revision 5, and after each of two rebuilds it is Y at revision 5. Expected: X. Claims and journal are equal. Root cause: the place of a batch comes only from record versions and sightings, so a load without one takes the place of an equal page or of its capture time. The scope excludes the order of loads. | Task `unstated-load-order`. Acceptance: two rebuilds give the live checkpoints, claims and journal, and the next unchanged run is `not_modified`. |
| D-2, `src/kn/engine/replay_order.py` | Page X is loaded in March, the clock is set back to January, and an empty listing is loaded. Measured on the HTTP path with a temporary test: the live checkpoint is the empty listing at revision 2, and after each of two rebuilds it is X at revision 2. Expected: the empty listing. Same root cause as D-1. The fix needs the place of the load in a stored file. | Task `unstated-load-order`, with the same acceptance for this case. |
| D-3, `src/kn/engine/replay_order.py`, `src/kn/engine/replay.py` | Three pages of one source are loaded, the identity directory is lost, and the rebuild stops before the second page. Measured with temporary tests: the next two rebuilds pass and hold only the first page, with 1 of 3 checkpoints on both paths, 9 of 11 claims on the HTTP path and 2 of 4 on the curated one. Expected: the whole archive. Root cause: the journal keeps what the stopped rebuild wrote, so the source counts as known and its other pages as never loaded. The scope excludes archives without a history, and the fix has to settle what a source run between the two rebuilds does. | Task `stopped-archive-rebuild`. Acceptance: after a rebuild that stopped at any page, two more give the state of one that did not stop, on each path. |

## Acceptance evidence

Status: accepted. D-1, D-2 and D-3 are left to the tasks that the table names.

- Before the change 12 of the 18 cases in `tests/engine/test_silent_pages.py` failed: a failed
  silent page moved the checkpoint in a rebuild, before and after the first load, on both paths. The
  other six check behavior that has to stay, and passed.
- After a failed empty listing and a failed page whose records are all quarantined, two rebuilds give
  the checkpoints and claims of the live database. After an earlier load the next unchanged run is
  `not_modified`. Before the first load the replay of the page loads it, and rebuilds keep it.
- A loaded silent page keeps its checkpoint in two rebuilds, also in an archive without a history.
- Recovery: a load that stopped after the name is completed by the next run. An unreadable file fails
  the load and stops a rebuild.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 3,185 unit tests. Two earlier runs stopped at the record index, and the first one also at the complexity gate, because `run_snapshot` had grown to 16. Both were fixed |
| `make ci-local` | Passed: `make ci`, 693 database tests, the recovery history and SKOS |
| `make ci-task` | Passed: the static checks. It ran no test again, because the pass of `make ci-local` covers the same content |
| `tests/integration/test_inventree_replay.py` | Passed: 10 tests. This path shares the changed lookup |

After these gates only this record changed. `make test-inventree` did not run, because the task does
not name it. `make ci-release` belongs to the group audit and did not run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 197 tasks, 173 agent and 24 human, with 158 CLEAR and 14 from discovered work. After: 198 tasks,
  174 agent and 24 human, with 159 CLEAR and 15 from discovered work. One task was accepted, and
  `unstated-load-order` and `stopped-archive-rebuild` joined.
- The group audit requires the two new tasks instead of this one.
- Affected: `ingestion-engine`, rebuilds of HTTP and curated sources, and the backup of
  `DATA_DIR/identity/`, whose `first-runs/` now also names loads. Registry status and human
  prerequisites are unchanged.
- No contract or migration changed and no local raw archive is configured, so no `make db-rebuild` was
  needed.
