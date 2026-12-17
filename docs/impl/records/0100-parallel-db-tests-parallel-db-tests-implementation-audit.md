# Parallel database tests implementation audit

## Work contract

Plan task `parallel-db-tests-implementation-audit` of the `parallel-db-tests` group, as written in
the plan:

```text
#### parallel-db-tests-implementation-audit

Parallel test runs touch shared server state, so isolation, cleanup, and resource limits must hold
before the faster tiers are trusted.

- Serves: `runtime-platform` -- [Runtime platform](../design/spec.md#runtime-platform)
- Agent status: CLEAR
- Execution stage: DELIVERY
- Dependencies: The accepted [task record](records/0099-parallel-db-tests-parallel-integration-tests.md)
  of the group, the current [parallel runs](current/runtime-platform.md#parallel-runs), and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks. The 15 GB run
  of the record limited pytest with a cgroup scope while the database container ran outside it;
  a run on the 15 GB computer itself confirms the sizing there.
- User-visible outcome: The audit record gives every check a result and every finding a
  disposition, and the current-state page lists known limitations.
- Scope boundary: Focus: isolation between workers, role and grant races, cleanup after a killed
  run, the sizing rule on a small host, and identical results between serial and parallel runs.
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: The task record and `$DATA_DIR/test-runs/`.
- Execution path: Reproduce the member gates from the record, including one parallel and one serial
  `make ci-local` and the 15 GB run.
- Acceptance gates: The six audit checks have results, and no blocker remains open.
- Documentation target: [Runtime platform](current/runtime-platform.md#where-tests-run).
```

## Implementation and decisions

The audit covered the group's one member, `parallel-integration-tests`
([record 0099](0099-parallel-db-tests-parallel-integration-tests.md)), against the
[runtime platform](../../design/spec.md#runtime-platform) specification and the current
[parallel runs](../current/runtime-platform.md#parallel-runs) page. It fixed five defects, each
from a failing regression test, and changed no product promise.

### Findings

| ID | Severity | Evidence | Consumer | Disposition |
| --- | --- | --- | --- | --- |
| PDT-1 | major | Nine sites in eight test files created a database of their own with a random name outside the session naming (`kn_engine_*`, `kn_book_*`, `kn_packages_*`, `kn_lineage_*`, `kn_rebuild_test_*`, `kn_identity_drop_*`, `kn_identity_concurrency_*`, `kn_lifecycle_*`, `kn_rebuild_kill_*`), each with its own create and drop: a killed run left them on the server for good, and the rule existed nine times | every local run | Fixed: `scratch_database` in `tests/integration/worker_databases.py` names them `kn_test_<token>_<label>_<suffix>`, which the next session sweeps; all nine sites use it. Regression: the killed-session test now also leaves a test database and expects three databases dropped; a new test checks the naming and the drop |
| PDT-2 | major | With a database configured, a controller that could not open its test session (`psycopg.OperationalError`, for example a server without the database `postgres`) left no token, and every pytest-xdist worker then used the configured database itself: parallel rebuilds of one database | `make ci-dev`, `make ci-local` | Fixed: a worker without a token stops at its first integration test with the reason and the `PYTEST_WORKERS=0` hint. Regression: `tests/test_integration_harness.py` |
| PDT-3 | minor | `test_the_databases_of_a_killed_session_are_dropped_at_the_next_start` waited for the killed session's lock in the worker's clone, while session locks live in `postgres`, so the wait passed at once and the next session could still see the lock held | the cleanup gate | Fixed: the test waits in `coordination(database)` |
| PDT-4 | minor | Without `/proc/meminfo` (not Linux), `host_resources` substituted 512 MiB, so the rule gave one worker | any non-Linux host | Fixed: unknown memory sets no limit and prints `usable memory unknown`. Regression: `test_unknown_memory_does_not_limit_the_count` |
| PDT-5 | minor | Parallel run records counted 0 deselected tests, because pytest-xdist workers deselect on their own, so a serial and a parallel record did not compare the same counts | identical-results gate | Fixed: each worker reports its count; the record takes it. Regression: `tests/test_run_evidence.py` and the nested `-n 2 -k` session in `test_a_passing_parallel_session_leaves_no_database`, which expects 1 |
| PDT-6 | minor | `systemd-run --user -p AllowedCPUs=0-7` left the run with 20 CPUs: the user systemd instance delegates only `cpu`, `memory`, and `pids`. The sizing rule read the CPUs the process could use, correctly | the small-host simulation | Fixed in the method: the simulation uses `taskset -c 0-7`; recorded as a durable finding |
| PDT-7 | minor | The 15 GB computer itself was not available; the small host was simulated with 8 CPUs and a 15 GB scope, with the database container outside the scope | small-host sizing | Accepted: known limitation on the current page, with the run that would reopen the budget |
| PDT-8 | minor | Serial run: `test_cli_merge_split_rebuild_and_reclassify` 10.5 s and `test_rebuild_from_the_fixture_archive_with_and_without_the_ledger` 10.4 s without `heavy` | development tier | Accepted: at the threshold, and the parallel development tier takes about 95 s; known limitation |
| PDT-9 | minor | `tests/integration/worker_databases.py` has 272 lines, over the soft limit of about 250 | maintainers | Accepted: one cohesive unit, the life of test databases (naming, session sweep, template, clone, test databases); no clear seam |

### Audit checks

1. Implementation validation: the member gates reproduce on the current tree (see Acceptance
   evidence): sizing unit tests, isolation and cleanup tests, serial and parallel
   `make ci-local` with the same counts, the development tier ratio, the small-host run, and the
   submit-cost ratio inside the `heavy` selection. The current page matches the Makefile targets,
   the `--run-evidence=DIR` option, the lock classes, the database names, and the messages.
2. Specification conformance: the runtime-platform section promises that integration tests run
   against the Compose database on the development host and that GitHub Actions runs no database
   test. Both hold: the clones live on the same Compose server, and `make ci-github` still runs
   only the unit selection (`tests/deploy/test_ci_workflow.py`). The section's boundary (one host)
   holds. Role bootstrap still creates owner, loader, and reader roles per schema; the change
   skips only writes of converged roles (`tests/contracts/test_platform.py`, `make db-verify` in
   `make db-up`). No consumer outside the test harness uses the new modules. Gap: none.
3. Design scope: the decisions that are expensive to change are the database names
   (`kn_test_<token>_template`, `_w<pid>`, `_<label>_<suffix>`), the advisory lock classes
   (`0x4B4E5444` session, `0x4B4E5442` template build, `0x4B4E5458` serial order, `0x4B4E5453`
   scratch schemas) and their home in the database `postgres`, the variables
   `KN_TEST_SESSION_TOKEN` and `PYTEST_WORKERS`, the `serial` marker, the `run.json` fields, and
   the server setting `max_locks_per_transaction`. New domains and contracts raise the lock count
   of a rebuild; `LOCKS_PER_WORKER` and the compose test bound it, and the sizing rule reads the
   real capacity. A second database server, other hosts, and GitHub Actions are outside the
   design, as the task scoped them.
4. Corner cases: empty selection (unit runs open no session), missing configuration (skip),
   unreachable server (one message), malformed token (refused before connecting), a server
   without `postgres` (PDT-2), killed session (swept, PDT-1, PDT-3), concurrent sessions (separate
   tokens; each sweeps only tokens whose lock is free), concurrent rebuilds (isolation test, with a
   mutation check in record 0099), a worker restarted by pytest-xdist (a new clone named by pid,
   dropped at session end), cgroup limits and quotas, unknown memory (PDT-4), override values, the
   floor, and a server with the default lock table (sizing by locks). Rebuild results from durable
   inputs are compared by the existing rebuild tests, which pass serially and in parallel.
   Unicode and time zones do not apply to this group.
5. Best practices: typed modules under `tests/`, named constants for budgets, lock classes, and
   retry limits, ASCII, no secrets in names or messages (the password stays out of `repr`), no
   network beyond the local database, failure paths covered (no session, malformed token, killed
   run), least privilege unchanged (the tests connect as the superuser, as before), and the
   observable choice printed at session start and recorded in `run.json`.
6. Debt: one implementation of test database creation and cleanup after PDT-1; no `TODO`, no
   skipped or weakened check. The tests assert behavior (rows seen, databases left, counts),
   except the platform unit test, which checks the generated statements by design.

## Acceptance evidence

Accepted.

All runs on the current tree, on the 20-CPU, 62 GB development host; run records under
`$DATA_DIR/test-runs/<run-id>/run.json`.

| Gate | Command | Result |
| --- | --- | --- |
| Parallel full suite | `make ci-local` | exit 0, SKOS check included; unit 2161 passed; local-only 268 passed, 4 skipped, 2161 deselected in 186 s with 15 workers, limited by connections (`20261217T141913Z-d115f03f`) |
| Serial full suite | `make ci-local PYTEST_WORKERS=0` | exit 0; 268 passed, 4 skipped, 2161 deselected in 865 s (`20261217T143941Z-6a46a855`): the same counts as the parallel run |
| Development tier at most a third | `make test-integration`; `make test-integration PYTEST_WORKERS=0` | 254 passed in 95 s with 15 workers (`20261217T144639Z-ec690829`) and in 626 s serially (`20261217T145707Z-72c0c5ac`): 15 %; 2179 deselected in both |
| 15 GB memory limit | `systemd-run --user --scope -p MemoryMax=15G -p MemorySwapMax=0 make ci-local` | exit 0; 12 workers, limited by memory; 268 passed, 4 skipped, 2161 deselected in 201 s; scope peak 5.60 GB, database container peak 1.21 GB (`20261217T142313Z-23e6bc99`) |
| Small host, 8 CPUs and 15 GB | `taskset -c 0-7 systemd-run --user --scope -p MemoryMax=15G -p MemorySwapMax=0 make ci-local` | exit 0; unit run 8 workers; 8 integration workers, limited by CPU; 268 passed, 4 skipped, 2161 deselected in 236 s; scope peak 4.50 GB, database container peak 0.87 GB, about 5.4 GB together; swap is impossible in the scope and nothing was killed (`20261217T144443Z-5fd8fa43`) |
| Isolation, races, cleanup | `tests/integration/test_worker_databases.py` (in every run above) | two processes rebuild at once without failing or seeing each other's rows; a killed session's clone, template, and test database are dropped at the next start; a passing `-n 2` session leaves no database and records 1 deselected test |
| Sizing rule | `tests/test_worker_sizing.py` (in `make ci`) | passes, including unknown memory (PDT-4) |
| Submit cost | `test_postgresql_submit_cost_stays_flat` (in the `heavy` selection) | passes in all four full runs (limit 2.0) |
| Leftovers | `SELECT count(*) FROM pg_database WHERE datname LIKE 'kn\_%'` after the runs | 0 |
| Required gate | `make ci` | passes |

The four skipped tests need the InvenTree test stack (`make test-inventree`), which was not
running.

## Handoff

- No remaining work in the group: the `parallel-db-tests` group leaves the plan.
- Plan counts: 144 tasks (120 agent, 24 human) before, 143 (119 agent, 24 human) after; `CLEAR`
  106 to 105. `runtime-platform` stays `shipped`; no other registry or dependency change.
- Accepted limitations (PDT-7, PDT-8) are listed on the
  [runtime platform](../current/runtime-platform.md#known-limitations) page; a run on the 15 GB
  computer itself would confirm the memory budget there.
