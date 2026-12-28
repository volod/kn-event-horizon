# Rebuild and autovacuum deadlock

## Work contract

```markdown
#### rebuild-autovacuum-deadlock

`kn db rebuild` sometimes ends with a database deadlock when autovacuum analyzes a table that the
rebuild is about to drop, so a rebuild or a full local run fails without a defect in the data.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: The integration database and
  [record 0141](records/0141-adhoc-plan-sequence-and-test-cost.md), discovered work D-1. Observed:
  in `make ci-local`, `test_cli_merge_split_rebuild_and_reclassify` failed in `_drop_schemas` of
  `src/kn/db/rebuild.py` with `DeadlockDetected`. The server log names
  `DROP TABLE system.source_catalogue` and `autovacuum: ANALYZE system.source_catalogue`.
  `apply_platform` changes the grants of existing tables, which writes their catalog rows, before
  the tables are locked for the drop. `ANALYZE` then holds a table lock and waits for that row. A
  two-table reproduction deadlocks in that order, and it does not when the tables are locked first.
- User-visible outcome: A rebuild waits for a running `ANALYZE`, or cancels an automatic one, and
  then completes.
- Scope boundary: The order of locks in `rebuild` and `apply_platform`, and the fast rebuild of the
  tests. Autovacuum stays on, and a failed rebuild is not repeated automatically. A session that
  writes under the identity or review lock must not deadlock with the new order.
- Data and artifact paths: `src/kn/db/rebuild.py`, `src/kn/db/platform.py`,
  `tests/integration/fast_rebuild.py`, `tests/integration/`.
- Execution path: Add a failing regression that starts `ANALYZE` of a KN table from a second session
  between the grants and the drop. Then lock the existing KN tables before the first change to them,
  after the identity and review locks.
  Remove the replacement `_lock_and_apply_platform` from the fast rebuild of the tests.
- Acceptance gates: The regression deadlocks before the fix and passes after it, for a full and a
  fast rebuild. A concurrent identity write and a rebuild both finish. A failed rebuild still
  restores the previous schemas. `make ci-task` passes.
- Documentation target: [Data contracts](current/data-contracts.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 165 tasks, 143 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10. Work started
from revision `5f48a6d`.

- Order and time: `ANALYZE` starts between the grants and the replacement. Both finish, for a full and
  a fast rebuild (`test_an_analyze_that_starts_after_the_grants_cannot_deadlock_with_the_rebuild`).
- Order and time: a rebuild starts while a session holds the identity lock, the review lock, or the
  shared platform lock of a source run, or while a package import or an `ANALYZE` runs. The rebuild
  waits and both finish (`test_a_rebuild_waits_for_a_running_session_and_both_finish`).
- Recovery: a rebuild that fails after it took the table locks restores the previous schemas, also
  when the caller catches the error (`tests/integration/test_rebuild.py`).
- Bad input: a database without KN tables has nothing to lock
  (`test_rebuild_from_empty_is_identical_and_loads_seeds_as_loader`); a statement without tables is
  refused, and unusual names are quoted (`test_tables_are_locked_together_and_quoted`).
- Scale: one statement locks the tables that the rebuild drops anyway, so the number of locks does not
  grow.

## Implementation and decisions

- `rebuild` takes the platform lock, the identity lock, the review lock and then `ACCESS EXCLUSIVE` on
  every KN table, and only then runs `apply_platform`. `lock_platform` and `lock_tables` in
  `src/kn/db/platform.py` are new; `LockTables` in `src/kn/db/statements.py` renders the statement.
- The platform lock stays first. A source run holds it in shared mode when it takes the identity lock,
  so a rebuild that took the identity lock first would deadlock with it.
- `apply_platform` does not lock tables itself: `kn db upgrade` and `make db-up` run it too, and they
  must not stop every reader.
- Package import read `evidence.claims` before it took the identity lock and deadlocked with a rebuild
  in the earlier and in the new order. The scope boundary promises that a session that writes under the
  identity lock does not deadlock, so `_apply` in `src/kn/interchange/importer.py` now takes the lock
  first. The other callers of the identity and review locks take them before their first read, or run
  under the platform lock of a source run.
- The replacement `_lock_and_apply_platform` is removed from the fast rebuild of the tests. It took the
  table locks before the identity and review locks and deadlocked with writers.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: A session that reads several tables in one transaction without a KN lock can deadlock with a rebuild, before and after this change. Two reads, of `system.source_catalogue` and then `evidence.claims`, around the start of a rebuild give `DeadlockDetected`; the reviewer reproduced it with `read_snapshot` of the interchange export. Affects `data-contracts`. | [`rebuild-reader-deadlock`](0155-data-contracts-rebuild-reader-deadlock.md), in `compact-keys`; the [order of locks](../current/data-contracts/rebuild.md#readers) describes the result |
| D-2: `governed_migrations` in `src/kn/db/governance.py` changes the grants of existing tables before the revisions run. The baseline alters no existing table, but a later revision that does has the order of locks that this task removes from the rebuild. Found by reading the code. | New acceptance check of [`release-migration-mode`](../plan.md#release-migration-mode), which adds the first such revision |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| The regression deadlocks before the fix and passes after it, for a full and a fast rebuild | `test_an_analyze_that_starts_after_the_grants_cannot_deadlock_with_the_rebuild[full]` and `[fast]`: `DeadlockDetected` with the earlier `src/` and without the replacement in the tests; both pass with the fix |
| A concurrent identity write and a rebuild both finish | `test_a_rebuild_waits_for_a_running_session_and_both_finish`: identity writer, review writer, source run, package import and a running `ANALYZE`. The package import deadlocked before the fix |
| A failed rebuild still restores the previous schemas | `tests/integration/test_rebuild.py`: seed failure, SQL error, damaged baseline, external dependents and an unsupported view |
| `make ci-task` passes | Exit 0 on the final tree: 3215 unit tests and 13 database tests |

- Changes to the order of locks fail a test: no table locks, table locks after the grants, before the
  identity lock or before the review lock, the platform lock after the identity lock, and an import
  without its first lock.
- `make test-integration` with the tests of the rebuild, its CLI, the fast rebuild, package import, the
  registry and the bootstrap: 17 passed.
- Not observed: a real autovacuum worker that a rebuild cancels. The tests use a manual `ANALYZE`; the
  cancellation is documented PostgreSQL behavior.
- Not run: `make ci-local` and `make ci-release`. No gate names them.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `5f48a6d`. It opened this
record before its verdict and says so; it checked the claims with its own mutations and probes. First
verdict: pass, with one minor finding. Recheck of its fix: pass.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | A session that only reads can deadlock with a rebuild, as on the base revision, while the docstring of the new tests excluded every session and the rebuild page did not name the limit. Reproduced with `read_snapshot` | Fixed in the docstring and the page; the behavior is D-1 |

## Handoff

Remaining work: `rebuild-reader-deadlock`.

Plan: `rebuild-autovacuum-deadlock` removed from `compact-keys`, and `rebuild-reader-deadlock` added.
The `Requires` of `compact-keys-implementation-audit` names the new task in place of the old one.
Before and after: 165 tasks (143 agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN
NEEDED=15; DELIVERY=155, MODEL=10). Priority agent task: `identity-write-scale-variance`. Capability
`data-contracts` keeps its registry status.
