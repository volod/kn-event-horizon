# Kept instance imports that were not loaded

## Work contract

```markdown
#### unloaded-instance-imports

KN remembers only the InvenTree imports that it loaded, so a kept import that it did not load counts
for nothing when an older one is withdrawn.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Discovered in: [Record 0197](records/0197-ingestion-engine-withdrawn-content-recapture.md), D-7
- Dependencies: An import that says nothing new is archived and not loaded. The sweep loads such a copy
  only when it is newer than every loaded import, because the exchange ledger takes imports in the order
  of their captures. `kn.interchange.inventree.imports.recapture` reads the last capture of each record
  from the identity journal, which names loaded imports only. Observed with the fixture instance:
  - Import 1 is loaded and import 2 repeats it. Then an offer is deleted, and import 3 loads another
    change. Import 1 expires. The values of the deleted offer go away although import 2 is kept and states
    them, and no later run brings them back.
  - With an update cursor, an object is deleted and its last loaded capture expires. Each later run lists
    the resource in full, because no kept capture states the object. Four runs in a row did so.
- User-visible outcome: A value of an instance stays while any kept import states it, and an update cursor
  works again after one complete listing.
- Scope boundary: Imports of one instance that were archived and not loaded, and the listing after a
  withdrawal. No change of the order of the exchange ledger.
- Data and artifact paths: `src/kn/interchange/inventree/imports/kept.py`,
  `src/kn/interchange/inventree/imports/recapture.py`, `src/kn/interchange/inventree/imports/runner.py`,
  `src/kn/engine/kept_copies.py`, `tests/integration/test_inventree_recapture.py`.
- Execution path: Add both observed cases as failing tests, the first with a full listing and with a
  cursor. Then let the claims of a withdrawn import follow an older kept import without an entry in the
  exchange ledger, and let a complete listing without an object end the search for it.
- Acceptance gates: The deleted offer keeps its values, with the evidence of import 2, until import
  2 expires too. The run after one complete listing uses the cursor again, and an object that comes
  back is loaded. A repeated run adds nothing. Two rebuilds give identical claims, facts, journal
  and ledger. `make ci`, `make ci-local` and `make test-inventree` pass.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#capture-retention).
```

## Failure cases

"Gone" is a withdrawn capture. Imports 1 and 3 are loaded, import 2 lies between them and repeats
import 1. Each case also compares the live database, the journal and the ledger with two rebuilds.

- Order and time:
  - An offer was deleted before import 3, and import 1 is gone: the offer keeps its values with the
    evidence of import 2, until import 2 is gone too. Full listing and cursor.
  - Import 3 changed an object, and import 1 is gone: the earlier value stays with the evidence of
    import 2, and the current one is that of import 3.
  - Several kept imports state the value: the newest one that does stands for it, because it is kept
    longest.
  - Two companies were merged after import 3: import 2 still states what import 1 did.
  - An object is deleted and its captures are gone: one complete listing follows, then the cursor. The
    object comes back and is loaded.
  - An offer loses its stock reading and the capture of it is gone: the same, although the offer exists.
- Recovery: A second sweep adds nothing. A run after the sweep adds nothing and the ledger is as it was.
  A rebuild runs before the sweep. The file with the ended searches is missing or unreadable: one more
  complete listing. A run that fails or stops ends no search.
- Bad input: Import 2 has other content than import 1, or states an object that has no link any more:
  it adds nothing. A withdrawn import 2 is not read.
- Scale: A sweep reads a kept import only when it lies where a value is missing. A complete listing
  without an object ends the search in the archive too, so a deleted object does not make each sweep
  read every kept import.

## Implementation and decisions

Work started from revision `2b9f054` with a clean checkout. No dependency was unmet.

- `kn.interchange.inventree.imports.gaps` finds each time in which a record had one content that no named
  capture states any more. The sweep reads the kept imports of these times, newest first. The rule covers
  a deleted object, the earlier value of a changed one, and a part of an object such as its stock.
- An import that is older than a loaded one adds only its observations. The tracking already gives a
  late observation its place, so the withdrawn claims there get a stand-in with the evidence of that
  import. Rejected: an entry in the exchange ledger, which the scope excludes, and a second kind of
  claim.
- The journal names these observations with an actor of their own, `engine:retention-repeats`. A
  rebuild needs to know that the import was not loaded, and no other durable record says so.
  Rejected: to derive it from capture times, because a loaded import can name nothing in the
  journal.
- The import is read as of the load whose content it repeats. A supplier that was merged since would
  otherwise give the offer another content, and its values would go.
- The last capture of a record is the last one in time, not in the journal, because a sweep can now
  add an earlier observation later.
- A complete listing ends a search only for what a run looked for before it began to list. The file
  names captures and not times, so a clock that was set back does not matter, and an object that
  comes back starts a new search. Rejected: the digests in the import report, because an unchanged
  import writes none and they know no part of an object.
- The metadata of an object no longer asks for a complete listing, because no list returns it.
## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/inventree/imports/fingerprint.py` | After an import found that a bound object is gone, the next unchanged import was loaded again. It stated 0 claims and added an observation of every object to the journal. Expected: `not_modified`. Root cause: the content token held the missing objects, which only one import can report, because their binding ends. | Fixed: an import with a missing object is loaded, and the token leaves it out. `test_a_run_after_a_deletion_was_noticed_adds_nothing`. |

## Acceptance evidence

Status: open. The implementation is complete. `make ci-local` and `make ci-task` have no pass yet.

- The three first tests failed on the earlier code for the expected reasons: no copy was loaded for the
  deleted offer, with a full listing and with a cursor, and the cursor did not come back.
- `tests/integration/test_inventree_unloaded.py` holds the cases with a full listing and with a
  cursor. `tests/interchange/inventree/test_import_gaps.py` and `tests/engine/test_replay_order.py`
  hold the pure rules. The two database files of this task, the other InvenTree import tests, and
  the recapture and retention tests of the engine passed.
- Twenty random histories of edits, deletions, returns, runs, sweeps and rebuilds agreed with two rebuilds.
  After each sweep every pack quantity that a kept import states had a claim. The test was temporary.
- Six rules were taken out one at a time, and a case failed for each: the reading as of the first
  load, the link of the record, the ledger order, the recorded repeats, the equal content and the
  failed run.
- After these database runs `kept_imports` was split for the complexity gate, and the cursor
  functions moved from `runner.py` to `searches.py`. The later runs of `make test-inventree`, with
  26 tests, and `make ci-local` had the final code.
- The steps of `make ci` passed on the final code inside `make ci-local`: all checks and 5167 unit
  tests. A separate `make ci` beside `make test-inventree` had one timeout of 30 seconds in
  `test_cli_golden_paths`. The computer was overloaded, and the test passed alone.
- `make ci-local` was stopped by hand after 21 minutes, because the computer was shut down. Until
  then 625 of 632 database tests had passed and none had failed. The others, the recovery history
  and SKOS did not run. This is not a pass.

## Task review

Not required, the group audit reviews it.

## Handoff

The work continues on another computer. No design question and no finding is open. D-1 is fixed.

1. Check out the branch. The commit has to contain the new files: this record, `gaps.py`,
   `repeated.py` and `searches.py` in `src/kn/interchange/inventree/imports/`,
   `tests/integration/recapture_support.py`, `tests/integration/test_inventree_unloaded.py` and
   `tests/interchange/inventree/test_import_gaps.py`.
2. Prepare the computer with `make bootstrap` and `make db-up`. No contract changed, so this task
   needs no `make db-rebuild`.
3. Optional and quick: `make test-integration TESTS=tests/integration/test_inventree_unloaded.py`.
   It took 2.5 minutes with 16 workers.
4. Run `make ci-local` alone. Another gate beside it can cause timeouts. It includes `make ci`. It
   ran for more than 20 minutes here before it was stopped. A recorded pass stays in `DATA_DIR`, so
   none came along.
5. Run `make test-inventree` again only when code changes after this commit.
6. Close the task: set the status above to accepted with the results, remove the task from the plan
   and from `Requires` of `documented-limits-implementation-audit`, and remove `(open)` from the
   records index.
7. Run `make ci-task` on the closed record.

Not to run: `make ci-release`, which belongs to the group audit.

- Task counts: 201 before (177 agent, 24 human), and the same while the task is open. After it
  closes: 200 tasks, 176 agent and 24 human.
- Affected: capture retention of InvenTree instances, `kn raw enforce-retention`, update cursors, the
  repeated run after a deletion, and rebuilds.
