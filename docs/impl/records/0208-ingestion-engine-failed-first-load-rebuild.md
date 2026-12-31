# Rebuild after a failed first load

## Work contract

```markdown
#### failed-first-load-rebuild

A rebuild loads the first page of a source although its load failed, so it holds values that the live
database never had.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0207](records/0207-ingestion-engine-failed-package-rebuild.md), D-2
- Dependencies: `kn.engine.replay_order.journaled_batches` calls a batch `first` when the identity
  journal knows no record of its source, and a rebuild loads such a batch. A source whose every load
  failed looks the same as an archive that came without its journal. Observed with the fixture sources:
  the load of the first page ends with `integrity_lost` after its archive, and the live database holds
  no claim. `kn db rebuild` then loads that page, on the HTTP and the curated path. By the code an
  InvenTree import does the same. Packages have a file that tells the two apart
  (`kn.engine.packages.loaded`).
- User-visible outcome: A rebuild gives the claims of the live database, also when no load of a source
  has succeeded yet.
- Scope boundary: The first batches of a source on the HTTP, curated and InvenTree paths. An archive
  without any history of the source is still loaded as a whole. No change for packages, or for a source
  that the journal knows.
- Data and artifact paths: `src/kn/engine/replay_order.py`, `src/kn/engine/snapshot.py`,
  `src/kn/interchange/inventree/imports/apply.py`, `tests/engine/test_unchanged_replay.py`,
  `tests/integration/test_inventree_replay.py`.
- Execution path: Add the observed case as a failing test for each path. Then settle which durable
  record says that a run of this installation archived the batch before its load, and reuse the
  start of the package history when it fits.
- Acceptance gates: After a failed first load two rebuilds give no claim on each path, and the
  replay of that batch then loads it. An archive without a history is loaded as a whole. `make ci`,
  `make ci-local` and `make test-inventree` pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#rebuild-from-raw).
```

## Failure cases

The first batch of a source is archived and its load fails. Each case holds for the HTTP, curated and
InvenTree path unless it names one.

- Order and time:
  - Two rebuilds give no claim, and the replay of that batch then loads it. Two more rebuilds keep it.
  - The first load was an empty listing, so the journal still knows no record of the source, and the
    next page fails (HTTP). Two rebuilds give no claim.
- Recovery:
  - The process stops between the archive and the load. The next run completes the batch, and two
    rebuilds keep it.
  - The archive came without its journal. A rebuild loads every batch, also one whose load failed.
  - The archive came without its journal, and a run of this installation fails before the first rebuild.
    The rebuild loads the batches that came with the archive and leaves out the failed one.
- Bad input: The file with the names is unreadable. A run stops before it fetches or archives, and a
  rebuild stops and changes nothing. After the file is deleted, both work again.
- Scale: The file grows by one run ID for each run until the first load that states a record. After
  that no run reads or writes it, and one indexed query decides that.

## Implementation and decisions

Work started from revision `ef23f19` with a clean checkout. No dependency was unmet.

- `kn.engine.first_runs` names each run of a source that the identity journal does not know, before
  the run archives anything, in `$DATA_DIR/identity/first-runs/<source-id>.json`. A rebuild leaves
  out what a named run archived, like an unnamed batch of a known source.
- Rejected: the start of the package history. That file is in the archive root, so an archive that was
  copied without its journal would bring the start along, and a rebuild would leave out all of it.
- Rejected: one mark for each source that says that its history started. After a failed run it would
  also leave out the batches that came with an archive without a history. The run IDs keep them.
- Rejected: an event in the identity journal, because a failed run states no identity.
- A run asks the database whether the journal knows the source (`kn.identity.store.knows_source`),
  so it does not read the whole journal once more. The database never knows more than the journal,
  and a name too many changes nothing.
- The package path is unchanged. The layout of `DATA_DIR` in the specification names the new directory.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/engine/snapshot.py` | Page X is loaded, an empty listing is archived and its load fails, and the source shows X again. Measured on the HTTP path with a temporary test: the live checkpoint stays at revision 1 and the next run is `not_modified`. After a rebuild the checkpoint is the empty listing at revision 2, and the same run ends `success` at revision 3 with 6 new journal events. Expected: the checkpoint of the live database. No claim is wrong. Root cause: a loaded page without records states nothing in the journal, so nothing durable tells it from a failed one. It also holds for a source that the journal knows, which the scope excludes, and the fix needs a durable record. | Task `empty-page-rebuild`. Acceptance: after a failed page without valid records two rebuilds give the live checkpoint, and the next unchanged run is `not_modified`. |

## Acceptance evidence

Status: accepted. D-1 is left to the task that the table names.

- Before the change 13 of the 23 focused cases failed. A rebuild held the claims of a failed first
  batch, on the HTTP, curated and InvenTree path. The other ten were four new cases that the earlier
  code already handled, and six existing ones.
- After a failed first load two rebuilds give no claim on each path. The replay of that batch then loads
  it, and two more rebuilds keep it (`tests/engine/test_failed_first_load.py`,
  `tests/integration/test_inventree_replay.py`).
- An archive without a history is loaded as a whole, on each path. A run that fails before the first
  rebuild keeps only its own batch out (HTTP and curated).
- Recovery: the next run completes a first load that stopped. An unreadable file stops a run before it
  archives, and stops a rebuild.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 5,267 unit tests. The first run stopped at the complexity gate, because `journaled_batches` had grown to 17. It was simplified, and every gate ran again |
| `make ci-local` | Its stages passed on unchanged content: `make ci`, 716 database tests, the recovery history and SKOS. They ran at the same time with `PYTEST_SHARE`, and the pass was recorded with the command of that target |
| `make test-inventree` | Passed: 28 tests |
| `make ci-task` | Passed |

After these gates only this record changed. `make ci-release` belongs to the group audit and did not
run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 199 tasks, 175 agent and 24 human, with 160 CLEAR and 16 from discovered work. After: the same
  counts. `failed-first-load-rebuild` left the plan and `empty-page-rebuild` joined with D-1. The group
  audit requires the new task instead of this one.
- Affected: `ingestion-engine` and `inventree-exchange`, rebuilds before the first load of a source,
  and the backup of `DATA_DIR/identity/`, which now includes `first-runs/`. Registry status and
  human prerequisites are unchanged.
- No contract or migration changed, so no `make db-rebuild` was needed.
