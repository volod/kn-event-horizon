# UTC database sessions

## Work contract

```markdown
#### utc-database-sessions

A stored time near either end of the calendar cannot be read in a database session whose time zone is
not UTC, and KN does not choose the zone of its sessions.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Dependencies: The integration database and
  [record 0148](records/0148-data-contracts-out-of-range-source-instants.md), discovered work D-1.
  Observed: `engine_from_env` in `src/kn/db/connection.py` sets no time zone, so a session takes the
  zone of the server or of `PGTZ`. psycopg converts a loaded time to that zone. It raises `DataError`
  for `9999-12-31T23:59:59.999999Z` in `Europe/Kyiv` and for `0001-01-01T00:00:00Z` in
  `America/New_York`. Every input accepts both values. The Compose server uses UTC, so its reads work.
  The owner requires this task, because correct time zone handling is essential
  ([record 0152](records/0152-adhoc-task-growth-control.md)).
- User-visible outcome: Every accepted time can be read back, whatever zone the server or the
  environment of the command sets.
- Scope boundary: The sessions that KN opens. Stored values, accepted input and SQL sessions outside
  KN stay unchanged.
- Data and artifact paths: `src/kn/db/connection.py`, `tests/integration/`.
- Execution path: Add a failing case that reads both ends of the calendar through `engine_from_env`
  with `PGTZ` set to each of the two zones. Then set the session zone where KN opens the connection.
- Acceptance gates: The case fails without the fix and passes for both zones. A search for
  `create_engine` in `src/kn/` finds no connection that skips the setting. `make ci-task` passes.
- Documentation target: [Data contracts](current/data-contracts.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 166 tasks, 144 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=129, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=156, MODEL=10. Work started
from revision `4bc07e5`.

The cases are in `tests/integration/test_session_time_zone.py` unless another file is named.

- Order and time: with `PGTZ` set to `Europe/Kyiv` or `America/New_York`, a session of
  `engine_from_env` returns the first and the last UTC instant.
- Order and time: two sessions that are open at once both return them.
- Recovery: a session returns them after its first transaction rolled back, and so does a session
  that replaces a closed one.
- Bad input: the setting reads no input. Values outside the calendar are refused before they are
  stored, by the existing tests of each input. A URL or password that is missing or wrong fails as
  before (`tests/contracts/test_governance.py`).
- Scale: one statement for each new connection, whatever the number of rows.

## Implementation and decisions

- `engine_from_env` in `src/kn/db/connection.py` registers a listener that sets the zone of each new
  session to UTC. It is the only place in `src/kn/` that opens a connection.
- A statement sets the zone. The connection option `-c timezone=UTC` is not enough: with
  `PGTZ=Europe/Kyiv` such a session still had the zone `Europe/Kyiv`. An option would also replace the
  options that `PGOPTIONS` or the URL gives.
- The listener commits. Without it, the rollback of the first transaction undoes the setting.
- The statement is a compiled SQLAlchemy construct, because the specification allows no SQL text.
- A new check in `tests/contracts/test_statements.py` fails when another module opens a connection. It
  makes the search of the acceptance gate permanent.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: Database targets still fail on the local development database, as in [record 0155](0155-data-contracts-rebuild-reader-deadlock.md), discovered work D-2: `make test-integration` ended with `E_DATABASE` before its first test. | Dropped: expected after a contract edit. The runs of this task used a separate `DATA_DIR`. The owner then approved `make db-reset`: the old database held only seed rows, and `make db-verify` and the new test pass on the new one. |

## Acceptance evidence

Status: accepted.

| Gate | Evidence |
| --- | --- |
| The case fails without the fix and passes for both zones | `test_every_kn_session_reads_both_ends_of_the_calendar`. Before the fix: `DataError`, `timestamp too large (after year 10K)` in `Europe/Kyiv` and `timestamp too small (before year 1)` in `America/New_York` |
| No `create_engine` in `src/kn/` skips the setting | The only use is in `engine_from_env`. `test_production_code_opens_database_sessions_in_one_module` repeats the search and covers other ways to connect |
| `make ci-task` passes | Exit 0 before the review and again after its fix. It widened to the group gate: 3952 unit tests, 370 database tests, the recovery history and the SKOS check with Jena |

- Broken behavior fails the test: no setting, no commit, a setting for the transaction only, and a
  setting for only the first connection.
- The zone of the database: a session of a database with `timezone='America/New_York'` was in UTC when
  `engine_from_env` opened it.
- Normal entry point: with an attempt stored at the last instant and `PGTZ=Europe/Kyiv`,
  `kn source status` ended with `E_DATABASE` before the fix, and prints the time after it.
- The runs used a separate PostgreSQL. Logs: `$DATA_DIR/utc-database-sessions/`.
- Not run: `make ci-release`, `make test-inventree` and the other heavy tests. No gate of this task
  names them.

## Task review

Reviewer: a fresh subagent, `claude-opus-5-6`, on the uncommitted tree over `4bc07e5`. Its request also
named the disposable `DATA_DIR`. It printed this record before its verdict and says so; it repeated the
main results itself. First verdict: pass, with one minor finding. Recheck of the fix: pass, no new
finding.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| F-1 | minor | The check for one module that opens connections missed `from psycopg import connect`. Reproduced in a temporary copy | Fixed: the check refuses every import of psycopg in another module, and fails for that line |

## Handoff

Remaining work: none.

Plan: `utc-database-sessions` removed from `compact-keys` and from the `Requires` of
`compact-keys-implementation-audit`. No task added. Before: 166 tasks (144 agent, 22 human; BLOCKED BY
HUMAN=9, CLEAR=129, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=156, MODEL=10). After: 165 tasks (143
agent, 22 human; BLOCKED BY HUMAN=9, CLEAR=128, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=155, MODEL=10).
Priority agent task: `substitute-relation-grouping`. Capability `data-contracts` keeps its registry
status.
