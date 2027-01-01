# The order of loads that state no record version

## Work contract

```markdown
#### unstated-load-order

A rebuild puts a load that made no record version at the place of its capture time or of an equal page,
so it can end at the checkpoint of an earlier page.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0216](records/0216-ingestion-engine-empty-page-rebuild.md), D-1 and D-2
- Dependencies: `kn.engine.replay_order._stream_places` takes the place of a batch from the first
  record version or repeated sighting that cites it. Any other loaded batch follows an equal page, or
  otherwise the batch captured before it. Observed on the HTTP path:
  - Page X and then page Y are loaded, their only object is retired, and the source shows X, Y and X
    again. Each load leaves its record out and states only a match (`match_recorded`). The live
    checkpoint is X at revision 5. After each rebuild it is Y at revision 5.
  - Page X is loaded in March. The clock is set back to January, and an empty listing is loaded. The
    live checkpoint is the empty listing at revision 2. After each rebuild it is X at revision 2.
- User-visible outcome: A rebuild ends at the checkpoint of the live database after every order of
  loads.
- Scope boundary: The place of HTTP and curated batches that a run loaded and that state no record
  version. No change for a batch with one, for InvenTree imports and for packages. An unchanged page
  is still not loaded again.
- Data and artifact paths: `src/kn/engine/replay_order.py`, `src/kn/engine/first_runs.py`,
  `tests/engine/test_replay_order.py`, `tests/engine/test_silent_pages.py`,
  `tests/engine/test_retired_records.py`.
- Execution path: Add both observed cases as failing tests. Take the place of a left-out page from its
  match event when it has no version. For a page without a valid record keep the journal position of
  its load beside its name in `first-runs/`.
- Acceptance gates: In both observed cases two rebuilds give the checkpoints, claims and journal of the
  live database, and the next unchanged run is `not_modified`. The existing order tests pass
  unchanged. `make ci` and the changed database tests pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#rebuild-from-raw).
```

## Failure cases

A silent page is one without a valid record. A left-out page has only records that wait for the
restoration of their objects. Each case holds on the HTTP and the curated path.

- Order and time:
  - Pages X and Y are loaded, their only object is retired, and the source shows X, Y and X again. Two
    rebuilds give the live checkpoints, claims and journal, and the next run is `not_modified`.
  - Page X is loaded, the clock is set back, and a silent page is loaded. The same result.
  - Three silent pages are loaded with a clock that goes back before each of them, and no journal
    event comes between them. The same result.
- Recovery: No new case. A name that a stopped load left keeps its place, because the next run of the
  source completes that load before any other. `test_a_silent_load_that_stopped_before_its_commit_is_completed`
  and `test_an_archive_without_a_history_keeps_its_silent_pages` have to stay green.
- Bad input: No new case. A file without the positions does not decode, and
  `test_a_silent_load_that_cannot_be_named_fails` covers an unreadable one.
- Scale: The file grows by one entry for each loaded silent page, as before.

## Implementation and decisions

Work started from revision `ea803d5` with a clean checkout. No dependency was unmet.

- `kn.engine.replay_order.unstated_positions` gives each HTTP and curated batch without a version or
  a sighting its place. A batch that the journal cites only through matches has the position of the
  first one. A silent page has the position that its name carries.
- A name in `first-runs/` is now an object with the run and the last journal position before the load.
  The list was sorted by run ID and is now in the order of the loads. The position alone does not order
  two silent pages without a journal event between them, and the third failure case shows that.
- A rebuild keeps the position of a name. The first rebuild of an archive without a history writes the
  position at which it loads the page, and the second one follows it.
- `recorded_positions` is unchanged, because a retention sweep also uses it to find what was loaded.
- The warning about runs of one instant that nothing orders no longer counts a batch with such a place.
- The format changed without a reader for the earlier one. The local `DATA_DIR` has no such file.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/replay_order.py` | Two records of one page contradict each other, so the load is refused, but the journal keeps their matches. The page then counts as loaded, and now has the place of its first match. Suspected: a rebuild moves the checkpoint with it. Measured on the HTTP path with a temporary test, with no later page and with a later page of either record: after each of two rebuilds the checkpoints, claims and journal are those of the live database, because the rebuild refuses the page again. | False alarm while the review is open. What a rebuild does after its decision belongs to the acceptance of the open task `engine-identity-decisions`. |

## Acceptance evidence

Status: accepted.

- Before the change all 6 new cases failed: the rebuild ended at the checkpoint of another page, in
  the order of the capture times or of an equal page. They pass on the HTTP and the curated path.
- In both observed cases two rebuilds give the checkpoints, claims and journal of the live database,
  and the next unchanged run is `not_modified`.
- The existing order tests in `tests/engine/test_replay_order.py` pass and are unchanged.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 3,185 unit tests. An earlier run stopped at the complexity gate, because `journaled_batches` had grown to 16. The lookup moved to `FirstRuns.names_silent` |
| `make ci-task` | Passed: the static checks and 189 selected tests |
| `make test-integration` on `tests/engine`, `tests/review`, `tests/archive` and `tests/integration/test_inventree_replay.py` | Passed: 222 tests, before the lookup moved |
| `make test-integration` on the changed tests, the failed first loads, the source replays, the recaptures, the unchanged pages and the InvenTree replay | Passed: 91 tests, on the final code |

After these gates only this record changed. `make ci-local` and `make test-inventree` did not run,
because the task does not name them. `make ci-release` belongs to the group audit and did not run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 198 tasks, 174 agent and 24 human, with 159 CLEAR and 15 from discovered work. After: 197
  tasks, 173 agent and 24 human, with 158 CLEAR and 14 from discovered work. One task was accepted and
  none joined.
- The group audit no longer requires this task. `stopped-archive-rebuild` is the next one, and it
  changes the same file of names.
- Affected: `ingestion-engine`, rebuilds of HTTP and curated sources, and the format of
  `DATA_DIR/identity/first-runs/`. Registry status and human prerequisites are unchanged.
- No contract or migration changed and no local raw archive is configured, so no `make db-rebuild` was
  needed.
