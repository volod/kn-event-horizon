# Parallel integration tests

## Work contract

Plan task `parallel-integration-tests` of the `parallel-db-tests` group, as written in the plan:

```text
#### parallel-integration-tests

The database integration tests run one at a time. Every test rebuilds the same schemas in one
database and the roles it creates are cluster-wide, so they cannot run side by side. The
development tier (`make ci-dev`) spends about 9 minutes on 240 integration tests, and the full
local-only selection about 13 minutes, on a 20-CPU, 62 GB host. Development also continues on a
computer with 15 GB of RAM, where a fixed degree of parallelism could exhaust memory, so the number
of parallel workers must follow the resources of the computer at hand.

- Serves: `runtime-platform` -- [Runtime platform](../design/spec.md#runtime-platform)
- Agent status: RUN NEEDED
- Execution stage: DELIVERY
- Dependencies: The local database from `make db-up`. The serial baseline must pass: the
  `rebuild` replay of the interchange contract finds its contract with `discover_project_root()`
  from the working directory, so `tests/engine/test_rebuild_raw.py`,
  `tests/engine/test_curated_run.py`, and `tests/engine/test_retention.py` fail or error when a
  test works in a staged project directory (1 failure, 7 errors), and
  `test_postgresql_submit_cost_stays_flat` measures a 2.6 submit ratio against its limit of 2.0.
  Both are fixed first, here or in their own task. The measured run on a 15 GB host needs that
  computer, or a memory limit of 15 GB on the development host (for example a cgroup scope).
- User-visible outcome: `make ci-dev` and `make ci-local` run the integration tests in parallel,
  each worker on a database of its own, with as many workers as the CPUs, available memory, and
  the database's connection limit allow. On the development host the development tier finishes in
  about 2 minutes. On a 15 GB computer the run finishes without memory pressure, with fewer
  workers. The serial path stays available and gives the same results.
- Scope boundary: In scope: one rule that sizes the worker count for unit and integration runs from
  the CPU count, `MemAvailable`, the cgroup memory limit when one applies, and a measured
  per-worker memory budget, with an explicit override (`PYTEST_WORKERS`) and a floor of one
  worker; a database per worker, cloned from a template built once per session, so that each
  rebuild starts from a migrated, governed state; role creation and grants that do not race
  across workers (serialized by a lock that spans databases, or roles named per worker), with
  production role names unchanged; tests that measure time or scale run alone (an xdist group or
  a `serial` marker); worker databases dropped at the end of the session, and those of a session
  that no longer runs dropped at the next start, as the garbage guard does for temporary files;
  `make` targets and docs. Out of scope: changing what any test asserts, GitHub Actions (no
  database there), and a second database server.
- Data and artifact paths: `tests/integration/harness.py`, `tests/conftest.py`, a worker-sizing
  module under `tests/`, `Makefile`, `src/kn/db/` (role bootstrap only, if needed), and the run
  evidence under `$DATA_DIR/test-runs/<run-id>/` (worker count, host resources, durations, peak
  memory).
- Execution path: Build the template database once per session from the rebuild path, clone it per
  xdist worker with `CREATE DATABASE ... TEMPLATE`, and point each worker's
  `KN_TEST_DATABASE_URL` at its clone. Size the workers before the session starts and print the
  chosen count and the resources that limited it. Measure the per-worker memory budget on the
  development host and record it as a named constant with its evidence.
- Acceptance gates: Unit tests of the sizing rule over fixture resource profiles (20 CPUs and
  62 GB, 8 CPUs and 15 GB, a cgroup limit below `MemAvailable`, a low `max_connections`, an
  override, one CPU). A test that two workers rebuilding at once neither fail nor see each
  other's rows. A test that worker databases of a killed session are dropped at the next start
  and that a passing session leaves no worker database. `make ci-local` passes serially
  (`PYTEST_WORKERS=0`) and in parallel with the same pass, skip, and deselect counts. The
  measured runs: on the development host the integration part of `make ci-dev` takes at most a
  third of the serial time; under a 15 GB memory limit `make ci-local` passes without swapping or
  an out-of-memory kill and records its worker count and peak memory. If parallel runs cannot be
  made deterministic, the task records the evidence and keeps the serial path as the default.
- Documentation target: [Runtime platform](current/runtime-platform.md#where-tests-run) and the
  [development guide](../guide/development.md#quality-workflows).
```

## Implementation and decisions

Serial baseline first (both prerequisites of the task, fixed here):

- `tests/engine/test_rebuild_raw.py`, `test_curated_run.py`, and `test_retention.py` stage a
  project root of their own, and `rebuild` reads the interchange contract from the project root.
  `stage_project_root` in `tests/sources/lifecycle_support.py` now adds the markers and a link to
  the checkout's `contracts/`. The product rule is unchanged: commands read reviewed contracts from
  the project root, and a staged root is a project root.
- `test_postgresql_submit_cost_stays_flat` measured 2.11 (50,000/5,000 submits). A profile of one
  warm submit showed `restore_identity_reviews` scanning every journal event, 19 of 55 ms. The
  journal state now keeps the events that cite a decision (`State.decided`), as it already kept
  `reviewed`; the ratio is 1.47. `tests/identity/test_state.py` covers the index.

Parallel runs (`tests/parallel_runs.py`, `tests/worker_sizing.py`, `tests/run_evidence.py`,
`tests/integration/worker_databases.py`; described in
[parallel runs](../current/runtime-platform.md#parallel-runs)):

- One sizing rule for unit and integration runs: CPUs (affinity, cgroup `cpu.max`), usable memory
  (`MemAvailable` or the cgroup room, minus a 2 GiB reserve) over a per-worker budget, and for
  integration runs the server's free connections and free lock table entries; floor one, numeric
  `PYTEST_WORKERS` override. The run prints the count and its limit.
- A template database per session, built with `database_operation("upgrade")` (now accepting an
  engine) and cloned per process; clones get the platform policy again because a clone does not
  copy database ACLs. Token locks follow the scratch-schema pattern, in the maintenance database.
- Role races: `apply_platform` now writes a role only when it is missing or drifted. Production
  role names are unchanged. The cross-database lock of the task's scope was not needed: once no
  shared row is written in steady state, nothing remains to serialize.
- Lock table: a rebuild holds about 4,400 locks; the local database now runs with
  `max_locks_per_transaction=1024`, and the sizing rule also respects lock capacity so that a
  server with defaults gets fewer workers instead of failures.
- `serial` marker for the two scale tests: they run last, alone, through a shared/exclusive
  advisory lock.
- The tier report of slow tests runs only in one process; under 15 workers four tests crossed 10 s
  that take less alone.
- Makefile: the local test targets pass `-n $(PYTEST_WORKERS)` and
  `--run-evidence=$(DATA_DIR)/test-runs`. The serial path stays available with
  `PYTEST_WORKERS=0`; parallel is the default because both give the same results.

Memory budget (measured on the 20-CPU, 62 GB host, run `20261217T125926Z-e96dd7fc`): integration
workers peaked at 440 MB on average (6.6 GB over 15 workers) and 2.0 GB at most (the 50,000-object
scale test); the database container's anonymous and shared memory rose from 264 MB idle to
1.56 GB, about 87 MB per worker. Unit workers peaked at 236 MB on average and 284 MB at most. The
constants are `INTEGRATION_WORKER_BYTES = 1 GiB` and `UNIT_WORKER_BYTES = 512 MiB`, about twice the
averages; the 2 GiB reserve covers the controller and the one large serial worker.

## Acceptance evidence

Accepted.

| Gate | Command | Result |
| --- | --- | --- |
| Sizing rule over fixture profiles | `tests/test_worker_sizing.py` | passes: 20 CPUs and 62 GB (15, connections), 8 CPUs and 15 GB (5, memory), cgroup room below `MemAvailable` (6, memory), low connection limit (2), default lock table (1, locks), override (12, 0), one CPU and no memory or connections (floor 1), and reading `/proc` and the cgroup tree |
| Two workers rebuild at once | `tests/integration/test_worker_databases.py` | passes: two processes each rebuild a clone, hold their transactions at a barrier, and see only their own probe row. With the old role policy restored, both broke the barrier after 120 s (mutation check) |
| Cleanup | same file | passes: the databases of a killed session (SIGKILL) are dropped by the next session start; a passing nested `-n 2` session leaves no database |
| Serial and parallel `make ci-local` | `make ci-local PYTEST_WORKERS=0`; `make ci-local` | both exit 0 with Jena: 267 passed, 4 skipped (InvenTree test stack not running) in 831 s (`20261217T132138Z-e64cc2ac`) and 195 s with 15 workers (`20261217T125926Z-e96dd7fc`). Unit part 2158 passed in both. Deselected: 2158 in the serial run; pytest-xdist does not report it, and the selected counts agree |
| Development tier at most a third | `make test-integration PYTEST_WORKERS=0`; `make test-integration` | 250 passed in 581 s (`20261217T114425Z-f07c54eb`); 253 passed (with the three new tests) in 95 s with 15 workers (`20261217T132445Z-ef82018c`): 16 % |
| 15 GB memory limit | `systemd-run --user --scope -p MemoryMax=15G -p MemorySwapMax=0 make ci-local` | exit 0, SKOS check included; 12 workers, limited by memory; 267 passed, 4 skipped in 208 s; scope peak 5.48 GB, database container peak 1.23 GB, together about 6.7 GB; no swap is possible in the scope and nothing was killed (`20261217T130540Z-f3e9b6f2`) |
| Submit cost | `tests/integration/test_identity_write_scale.py` | ratio 1.47 (limit 2.0) |
| Required gate | `make ci` | passes: 2158 unit tests, checks, docs links, spec-plan integrity |

After every run no `kn_test_*` database remained on the server. The 15 GB run limited pytest with
a cgroup scope; the database container ran outside it. A run on the 15 GB computer itself is left
to the audit.

## Handoff

- `parallel-db-tests-implementation-audit` remains, now without `Requires`; its dependencies link
  this record and the current page, and name the run on the 15 GB computer.
- Plan counts: 145 tasks (121 agent, 24 human) before, 144 (120 agent, 24 human) after. Agent
  status counts: `RUN NEEDED` 15 to 14. No registry change: `runtime-platform` keeps its status.
- The local database was restarted with the new `max_locks_per_transaction`; its data was kept.
  The pinned Java runtime and Apache Jena were installed with `make skos-reference-tools`.
- Findings for the audit: tests that create a database of their own outside the session naming
  (`kn_engine_*` and similar) leave it behind after a killed run;
  `test_rebuild_from_the_fixture_archive_with_and_without_the_ledger` took 10.7 s in one serial
  run, near the `heavy` threshold.
