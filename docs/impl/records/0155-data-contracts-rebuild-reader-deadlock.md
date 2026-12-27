# Rebuild and reader deadlock

## Work contract

```markdown
#### rebuild-reader-deadlock

An export or a review listing that runs while `kn db rebuild` starts can end either command with a
database deadlock.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: The integration database and
  [record 0142](records/0142-data-contracts-rebuild-autovacuum-deadlock.md), discovered work D-1.
  Observed: `read_snapshot` in `src/kn/interchange/export/query.py` reads `identity.objects` and
  then the evidence tables in one transaction without a KN lock. A rebuild that starts between the
  two reads holds the evidence tables and waits for `identity.objects`, and PostgreSQL reports
  `DeadlockDetected`. No data is lost: a cancelled rebuild restores the previous schemas.
- User-visible outcome: A rebuild waits for a running export, listing or verification, and both
  finish.
- Scope boundary: The KN commands that read several tables in one transaction. A reader must not
  block other readers, writers or source runs, and an export stays read-only. SQL sessions outside
  KN are out of scope.
- Data and artifact paths: `src/kn/db/`, `src/kn/interchange/export/`, `src/kn/review/`,
  `tests/integration/test_rebuild_locks.py`.
- Execution path: List the commands that read several tables without a lock. Add each as a failing
  session to `test_a_rebuild_waits_for_a_running_session_and_both_finish`. Then let them share a lock
  that the rebuild takes exclusively before it locks tables.
- Acceptance gates: Each listed command and a rebuild both finish, and each case deadlocks before the
  fix. Two readers, and a reader with a source run, do not wait for each other. `make ci-task` passes.
- Documentation target: [Development rebuild](current/data-contracts/rebuild.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 167 tasks, 145 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=130, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=157, MODEL=10. Work started
from revision `f8050a7`.

- Order and time: a rebuild starts after a command read its first KN table and before it reads the
  next one. The rebuild waits and both finish
  (`test_a_rebuild_waits_for_a_running_session_and_both_finish`).
- Order and time: a command starts while a rebuild runs. It waits and then reads the rebuilt rows. An
  export reads one repeatable snapshot, so a snapshot taken before the wait would show it empty
  tables (`test_an_export_that_waits_for_a_rebuild_reads_the_rebuilt_rows`).
- Order and time: two readers, and a reader with a source run, do not wait for each other
  (`test_readers_and_a_source_run_share_the_platform_lock`).
- Recovery: a command that fails, or that waits for the operator, holds no lock
  (`test_a_failed_reader_and_an_open_prompt_hold_no_lock`).
- Bad input: the lock reads no input. An unknown review target or source fails as before, in the
  existing tests of each command.
- Scale: one shared lock for each command, whatever the number of rows.
- Order and time (added during the work): `kn source status` reads its tables with one statement. It
  locks them in the order of the rebuild, which only their names give, so it did not deadlock. It takes
  the lock as well (`test_a_rebuild_that_waits_for_a_source_status_has_locked_no_table`).

## Implementation and decisions

- `read_transaction` in `src/kn/db/connection.py` opens the one transaction of a reader command under
  the platform lock in shared mode. `share_platform` in `src/kn/db/platform.py` takes and releases that
  lock, and `source_lock` now uses it too, so one function owns the rule.
- The rebuild is unchanged: it already takes the platform lock exclusively before it locks tables.
- The commands were listed from every use of `engine_from_env`. Without a lock and with several tables:
  interchange export, the InvenTree export plan, lineage, `review list`, `review list --target`, the
  reading part of `review decide`, `db verify` and `source status`.
- Not changed: `source list` and the review items that an InvenTree apply records use one table. Identity
  changes, review writes and replay, package import, retention and the SATCOM import take the identity
  or review lock first. Source runs, upgrade and rebuild take the platform lock first.
- The session holds the lock, not the transaction. The export runs at `REPEATABLE READ`: with a lock
  inside its transaction it waited for a rebuild and then read 0 objects instead of 1.
- Consequence: a reader that starts while a rebuild waits for a source run waits for both. PostgreSQL
  queues it behind the exclusive request.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: The KN snapshot of an InvenTree export plan (`_snapshot` in `src/kn/interchange/inventree/export/prepare.py`) runs at `READ COMMITTED`, while the interchange export uses one repeatable snapshot. A source run that commits between its reads can give the plan rows of two instants. Found by reading the code. Affects `data-interchange`. | Dropped, below the threshold: no wrong plan was observed, a fact whose object was not read is skipped, and the plan is a dry run that the next one corrects. A plan with rows of two instants that an apply would write reopens it. |
| D-2: `make db-up` and every database target fail on the local development database, which was built before `compact-key-contract`: `installed_contracts.key_registry_digest` does not exist. | Dropped: expected after a contract edit. [Record 0154](0154-data-contracts-compact-key-adoption.md) names `make db-reset`, which deletes data, so it is left to the owner. |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| Each listed command and a rebuild both finish | `test_a_rebuild_waits_for_a_running_session_and_both_finish`: export, InvenTree plan snapshot, lineage, `review list`, `review list --target`, `review decide` and `db verify`; `source status` in its own test |
| Each case deadlocks before the fix | Without the shared lock, `DeadlockDetected` in each of the seven cases. `source status` did not deadlock; without the lock the waiting rebuild already held 139 tables |
| Two readers, and a reader with a source run, do not wait for each other | `test_readers_and_a_source_run_share_the_platform_lock`, with a lock timeout of 5 s |
| `make ci-task` passes | Exit 0 before the review and again after its fixes. It widened to the group gate and the InvenTree gate: 3951 unit tests, 368 database tests, the recovery history, the SKOS check with Jena and 25 InvenTree tests |

- Broken behavior fails a test: no lock, a lock inside the transaction, an exclusive lock, a lock
  that is not released, and an export that is not read-only or not repeatable.
- The first two runs of `make ci-task` ended with exit 2 because the separate `DATA_DIR` had neither
  the Jena tools nor a prepared InvenTree test stack. No test failed in them.
- The runs used a separate PostgreSQL and InvenTree test stack. Logs: `$DATA_DIR/rebuild-reader-deadlock/`.
- Not run: `make ci-release` and the other heavy tests. No gate of this task names them.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `f8050a7`. Its request also
named the disposable `DATA_DIR`. It printed this record before its verdict and says so; it listed the
commands again and used its own mutations. First verdict: pass, with two minor findings. Recheck of the
fixes, on `c6c94d4`: pass, no new finding.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | minor | The `review_decide` case passed when PostgreSQL cancelled the command instead of the rebuild, because both end with exit code 1. Reproduced without the lock and with a 2 s delay | Fixed: the case requires that the operator was asked |
| R-2 | minor | No test noticed an export without its read-only or `REPEATABLE READ` option. The gap is older than this change | Fixed: the export case reads both settings in the transaction of the command |

## Handoff

Remaining work: none.

Plan: `rebuild-reader-deadlock` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. No task added. Before: 167 tasks (145 agent, 22 human; BLOCKED BY
HUMAN=9, CLEAR=130, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=157, MODEL=10). After: 166 tasks (144
agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=129, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=156, MODEL=10).
Priority agent task: `utc-database-sessions`. Capability `data-contracts` keeps its registry status.
