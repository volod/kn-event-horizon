# Runtime Platform

This page owns the local Compose stack and its database service. It serves the
[`runtime-platform`](../../design/spec.md#runtime-platform) capability. The stack has one service
so far, PostgreSQL with PostGIS. The [integration test harness](#integration-tests) runs database
tests against it on the development host; GitHub Actions runs no database test. Kestra, Superset,
the proxy, and inference are still in the [forward plan](../plan.md).

## Commands

Each target sources `scripts/shared/common.sh`, runs `kn_load_env`, and calls one `kn_db_*`
helper. The targets refuse to run as root and need Docker Engine with the Compose v2 plugin.

| Command | Behavior |
| --- | --- |
| `make db-up` | Creates the default password files and `$DATA_DIR/postgres/` if they are missing, starts the service, waits up to 180 s for server readiness, then runs Python platform governance, Alembic upgrade, contract and privilege verification, and prints the host address and the password file path. When the service does not become healthy, it prints the last 30 log lines and a hint about a taken port or a failed first initialization, and exits 1. |
| `make db-down` | Removes the containers and the networks. `$DATA_DIR/postgres/` is kept. |
| `make db-reset` | Runs `db-down`, deletes `$DATA_DIR/postgres/`, then runs `db-up`. The password files and the rest of `$DATA_DIR` are kept. It refuses a `DATA_DIR` that is empty, relative, or `/`, and refuses `KN_ENVIRONMENT=released`. |
| `make db-upgrade` | Runs `alembic upgrade head`, whose environment converges the Python platform policy, then verifies the installed contract. |
| `make db-rebuild` | Recreates all disposable KN schemas from compiled DDL when `KN_ENVIRONMENT=development`; runs reviewed seed hooks and verifies the catalog. See [rebuild](data-contracts/rebuild.md). |
| `make db-verify` | Checks roles, grants, contracts and structure as `kn_reader`. It prints `Database schemas and roles verified.` on success and exits nonzero on drift. |
| `make test-integration` | Runs the tests marked `integration` and not `heavy` against the database. A database that is not running is started for the run and stopped after it. See [Integration tests](#integration-tests). |
| `make ci-local` | Runs the group checks, including isolated recovery and SKOS. See [Where tests run](#where-tests-run). |

For the local CLI, run `source scripts/shared/common.sh && kn_load_env`. The helper exports
`KN_DATABASE_URL` as `postgresql://127.0.0.1:15432/kn` with the configured port. The address must
omit credentials and query options. Each command selects its
[login and password file](#schemas-and-roles). For an administrative session, use `postgres`. With a
host `psql`, the helpers give the configured port and file:

```bash
source scripts/shared/common.sh; kn_load_env
PGPASSWORD="$(cat "$(kn_db_password_file)")" \
  psql -h 127.0.0.1 -p "$(kn_db_host_port)" -U postgres -d kn
```

Without a host `psql`, run
`source scripts/shared/common.sh; kn_load_env; kn_compose exec postgres psql -U postgres -d kn`.
`kn_compose` passes the runtime user ID, the password file path, the host port and the connection
limit to `docker compose --file deploy/compose.yaml`. `kn_db_psql` runs a non-interactive `psql` as
the superuser in `kn` inside the service.

The host port is `15432` by default, so a PostgreSQL that uses the standard port `5432` on the same
host, such as a system server or another Compose stack, runs beside KN. Set `KN_POSTGRES_HOST_PORT`
in `.env` to change it. Every helper refuses a value that is not a port from 1 to 65535 before
Docker runs. A second checkout on the same host needs its own `COMPOSE_PROJECT_NAME`,
`KN_POSTGRES_HOST_PORT`, and `DATA_DIR`.

## Service

`deploy/compose.yaml` defines project `kn-event-horizon` (override with `COMPOSE_PROJECT_NAME`)
and service `postgres`.

| Item | Value |
| --- | --- |
| Image | `docker.io/postgis/postgis:18-3.7@sha256:fe440a27...`, from `deploy/versions.yaml` |
| Versions | PostgreSQL 18.7, PostGIS 3.7.0, Debian 13, `linux/amd64` only |
| Database | `kn`, UTF8, builtin locale provider with `C.UTF-8` collation |
| Superuser | `postgres`, password from the secret file at `/run/secrets/postgres_password` |
| Data | `$DATA_DIR/postgres/` bound to `/var/lib/postgresql`; the cluster is in `18/docker/` |
| Runtime user | The invoking host user (`KN_UID:KN_GID`), so every file under `$DATA_DIR` stays theirs |
| Hardening | Read-only root file system, tmpfs for `/tmp` and the socket directory, all capabilities dropped, `no-new-privileges`, no Docker socket |
| Host port | `127.0.0.1:15432` (`KN_POSTGRES_HOST_PORT`) to container port 5432; no other host address |
| Networks | `internal`: internal, no IPv6, `gateway_mode_ipv4: isolated`, for traffic between services. `loopback`: not internal, no IPv6, `host_binding_ipv4: 127.0.0.1`, `enable_ip_masquerade: false`; it carries only the published port |
| Outbound traffic | None. TCP to outside addresses times out, because `loopback` has no source NAT. `dns: [127.0.0.1]` makes Docker's embedded resolver forward unknown names to the container's own loopback, so external names do not resolve, while service names on the stack networks still do |
| Health | TCP `pg_isready` to `127.0.0.1`; `make db-up` subsequently requires successful governance and verification |
| Restart | `unless-stopped`, 1 min stop grace period, 256 MB shared memory |

The default password files under `$DATA_DIR/secrets/` are `postgres-password`, `loader-password` and
`reader-password`. Override their paths with `KN_POSTGRES_PASSWORD_FILE`, `KN_LOADER_PASSWORD_FILE`
and `KN_READER_PASSWORD_FILE`. Custom files must exist. `make db-up`, `make db-upgrade` and
`make db-rebuild` generate missing defaults with 64 random hex characters each and mode `0600` in a
private directory. Empty or shared passwords fail deployment. The image initializes the superuser
password only on an empty volume. To rotate either application password, replace its file and run
`make db-upgrade`. CLI upgrade and rebuild apply both through libpq in the deployment transaction.
Passwords stay out of SQLAlchemy URLs and statement logs.

Authentication: TCP connections need a SCRAM password, through the host port and also from inside
the container. Unix socket connections inside the container are trusted, and only
`docker compose exec` reaches them. The host port has no TLS, because it listens on loopback only.

## Schemas and roles

`src/kn/db/platform.py` reads the schema and role policy from
`src/kn/contracts/resources/platform.json`. `make db-up` starts the server, then invokes
`kn db upgrade` through the host virtual environment. The mounted init directory contains only
`.gitkeep`, replacing the image's own init SQL so `kn` has no `topology` schema or
`template_postgis` database. Deployment has no SQL files and sends no SQL text: the policy uses
the typed statements of `src/kn/db/statements.py` (roles, grants, default privileges, the extension,
schema owners, and role switches), SQLAlchemy `CreateSchema` and `DropSchema`, and Core queries
over the system catalogs in `src/kn/db/catalog.py`. `tests/contracts/test_statements.py` fails when
production code sends a SQL string.

`kn db upgrade` is `alembic upgrade head` on one caller transaction, followed by verification. The
Alembic environment (`src/kn/db/migrations/env.py`) converges the platform policy before and after
the revisions on every run, so an image update or a new schema reaches an existing database. The
policy first takes transaction-level advisory lock `(0x4B4E4253, 0)`; concurrent deployments
serialize.
Failures return nonzero and roll back governance changes; server readiness alone is not successful
deployment. Retry `make db-upgrade` after correcting the error. Contract digest drift during
development needs an explicit guarded rebuild and source backfill, described under
[data contracts](data-contracts.md#development-baseline-and-release-evolution).

- PostGIS is installed in schema `public`, and every run updates it to the version of the image
  (`ALTER EXTENSION postgis UPDATE`). `PUBLIC` keeps `USAGE` on `public` but not `CREATE`.
- Schemas: `system`, `semantic`, `identity`, `evidence`, `supply`, `interchange`, `space`,
  `gdelt`, `microelectronics`, `roboai`, `distedge`, and `analytics`. The domain schemas match the
  packages under `domains/`; a domain schema can exist before its contracts register tables.
- Each schema has three `NOLOGIN` group roles without elevated attributes, and each has
  `CONNECT` on `kn`. `PUBLIC` has no privilege on `kn` and none on the KN schemas.

| Role | Privileges |
| --- | --- |
| `kn_<schema>_owner` | Owns the schema, so it can create, alter, and drop objects in it |
| `kn_<schema>_loader` | Schema usage, table reads and inserts, sequence usage and reads. Only declared projections can be updated or deleted. No DDL, truncation or temporary tables |
| `kn_<schema>_reader` | Schema usage and table reads |

The two application logins inherit their matching groups across all schemas. Only the deployment,
rebuild and retention commands use the database administrator. Give each worker access only to the
password file it needs.

| Login | Work |
| --- | --- |
| `kn_reader` | Source list and status, review list and target inspection, lineage, package export and database verification |
| `kn_loader` | Source runs and replays, SATCOM import, identity changes, review decisions and replay, InvenTree plan and apply. Both InvenTree commands can finish interrupted identity changes |
| `postgres` | Bootstrap, upgrade, development rebuild, the retention sweep, which deletes withdrawn claims, and the administrative test harness |

Owners create tables under `SET ROLE kn_<schema>_owner`. Default grants allow the loader to append.
The policy in `src/kn/db/access.py` keeps migration and contract markers read-only and lists update
and delete exceptions separately. Claims, lifecycle events and review decisions remain append-only.
Reviews lock rows that can be updated and take a shared table lock on deletable targets without
update rights. The schema owner's fixed, argument-free `identity.lock_lifecycle_events()` lets the
loader exclude concurrent writers during checkpoint validation without granting general maintenance
or event changes.

Bootstrap replaces grants on managed tables and sequences for their schema groups, both logins and
`PUBLIC`. It installs required memberships. Unexpected memberships or grants left over from manual
changes fail verification. Correct the reported drift as administrator before retrying deployment.
Cluster roles and their memberships are shared by all databases.

## Integration tests

`make test-integration` sources the shared helpers, and `kn_db_test_env` exports two variables
that `tests/integration/harness.py` reads:

| Variable | Value |
| --- | --- |
| `KN_TEST_DATABASE_URL` | `postgresql://postgres@127.0.0.1:<KN_POSTGRES_HOST_PORT>/kn`, a libpq URI without a password. Any libpq connection string or URI works when pytest runs directly |
| `KN_TEST_DATABASE_PASSWORD_FILE` | The superuser password file. A relative path resolves from the project root, and trailing newlines are dropped, as the image entrypoint drops them. Optional when pytest runs directly |

Selection, skips, and failures:

- `tests/conftest.py` marks `integration` every test under `tests/integration/` and every test that
  uses the `integration_database` fixture, directly or through another fixture. `make test`, and so
  `make ci`, deselects it (see [Where tests run](#where-tests-run)), so the
  unit suite never connects, even when the variables are set.
- Without `KN_TEST_DATABASE_URL`, the integration tests skip with the reason
  `no integration database configured: KN_TEST_DATABASE_URL is not set`. The pytest options include
  `-rfEs`, which prints skip reasons, and `--strict-markers`.
- With the variable set, a missing or empty password file, an invalid connection string, or a
  database that does not answer stops the run at the first integration test with exit code 1 and
  one message. The message names the server as `user@host:port/database` and gives the
  `make db-up` hint. No message contains the password.
  `tests/test_integration_harness.py` checks that the message appears once without a chained
  exception.

| Fixture | Scope | Provides |
| --- | --- | --- |
| `integration_database` | session | This process's database: in a test session a clone private to the process (see [Parallel runs](#parallel-runs)), otherwise the configured database, checked once. `connect(**overrides)` opens a psycopg 3 connection with a 10 s connect timeout and `application_name` `kn-integration-tests`; keyword arguments override libpq parameters |
| `scratch_schemas` | session | `schema(name)` creates `kn_test_<token>_<name>` unless it exists and returns the name. Every schema of the session is dropped with `CASCADE` when the session ends |
| `db_connection` | test | A new connection outside autocommit. It is closed after the test, so work the test does not commit is rolled back |

Scratch schemas: each session draws a random 31-bit token and holds the session-level advisory
lock `(0x4B4E5453, token)` on its own autocommit connection. Before it creates anything, a session
drops every `kn_test_*` schema whose token lock is free, which removes what a killed run left
behind, and it never touches the schemas of a live session. A drop waits at most 10 s for a lock
(`lock_timeout`), so a test that leaves a connection open fails the teardown instead of hanging it,
and the next session drops the rest. Logical names are lowercase identifiers of at most 46
characters. All tests of a session share its schemas, so a test that needs its own uses its own
logical name. The tests connect as `postgres`, so the scratch schemas belong to the superuser. No
product schema is created.

`IntegrationDatabase` keeps the password out of its representation, so the arguments that pytest
prints for a failing test never show it.

The smoke tests in `tests/integration/test_database.py` check that the server version, the PostGIS
library, and the installed PostGIS extension equal the manifest components, and that the only
extensions are `plpgsql` and `postgis`. They also check that a TCP login without a password is
refused, that a scratch table round-trips a PostGIS point and Ukrainian text, and that scratch
sessions are private and cleaned up.

`tests/integration/test_roles.py` acts as each KN role in one transaction per test that is always
rolled back, with probe names that carry a random suffix, so parallel runs never collide. For every
schema the owner creates a table, the loader inserts through the default privileges and is denied
deletion, and the reader selects. The loader is refused `CREATE` and `TRUNCATE`, the reader `INSERT`
and `CREATE`, and every role `CREATE` in `public`, temporary tables, and any access to the next
schema of the list. A temporary login in `kn_system_reader` cannot `SET ROLE` to the superuser or to
any other KN role. The test fails when a probe object outlives its transaction. Actual TCP login
checks cover refused DDL, claim changes and reader writes. `test_review_operator.py` checks the
session user on import, review and reads. `test_curated_run.py` exercises the source writer with the
loader login. These checks also need the two application password files exported by `kn_load_env`.

`tests/integration/test_bootstrap.py` applies the Python platform policy as `make db-up` does: four concurrent
SQLAlchemy connections run it three times each, and the installed PostGIS version afterwards equals the
image's default version and the manifest. The tests change nothing on a database that
`make db-up` started, because the platform policy converges to its declared state.

## Where tests run

| Stage | Command | Evidence |
| --- | --- | --- |
| Task | `make ci-task` | Static checks and affected tests selected by changed inputs ([Task tests](#task-tests)) |
| Merge and GitHub Actions | `make ci` or `make ci-github` | Static checks and all lightweight unit tests |
| Optional development run | `make ci-dev` | `make ci` and ordinary integration tests |
| Group gate | `make ci-local` | `make ci`, ordinary transaction checks, `make test-history` and Jena SKOS, with a [recorded pass](#full-suite) |
| Group audit and release | `make ci-release` | Group checks, or their [recorded pass](#full-suite) for the same content, then the remaining heavy tests and the seeded local InvenTree gate, [together](#shared-runs) when memory allows it |

GitHub Actions runs only lightweight unit tests: no test there needs a service endpoint, large
memory, or a long run time. Its workflow has the `quality` job alone, which runs `make ci-github`
on Python 3.12 and 3.13, and no job starts a service or a job container.

| Marker | Meaning | Runs in |
| --- | --- | --- |
| none | A lightweight unit test | `make test`, `make ci`, `make ci-github` (GitHub Actions), `make ci-dev`, `make ci-local`, `make coverage` |
| `integration` | Needs the integration database. Set by directory and by fixture use | `make test-integration`, `make ci-dev`, `make ci-local` and `make coverage` (unless also `heavy`); a few in `make ci-task` |
| `heavy` | Needs large memory or a long run time, about 10 seconds or more for one test. Set by `@pytest.mark.heavy` | `make test-heavy`, `make ci-release` |
| `inventree` | Needs the seeded InvenTree test stack. Set by `@pytest.mark.inventree`, which also adds `integration` and `heavy`; skips without the stack's variables | `make test-inventree`, which starts and stops the stack ([InvenTree exchange](inventree-exchange.md#kn-stacks)) |

The unit selection is `-m "not integration and not heavy"`, the development selection
`-m "integration and not heavy"`, the heavy selection `-m "heavy"`, and the coverage selection
`-m "not heavy"`. `make ci-local` runs the development selection, then the isolated history. Release
runs the remaining heavy cases and handles the live adapter separately. `tests/conftest.py` defines
them as `UNIT_SELECTION`, `DEV_SELECTION`, `HEAVY_SELECTION`, and `COVERAGE_SELECTION`, and the
`Makefile` as `UNIT_TESTS`, `DEV_TESTS`, `HEAVY_TESTS`, and `COVERAGE_TESTS`.
`tests/deploy/test_ci_workflow.py` reads the targets with `make -n` and checks that they agree, that
`make ci-github` runs only the unit selection, and that the workflow runs only `uv sync` and
`make ci-github`.

Local database checks use pytest-xdist with a clone for each worker
([Parallel runs](#parallel-runs)). `PYTEST_WORKERS=<n>` sets the worker count and `PYTEST_WORKERS=0`
runs one process with the same results.

A named gate needs evidence from the tier that runs the required test. A skipped adapter or an
omitted scale case cannot satisfy it.

The local test targets (`make test-integration`, `make test-heavy`, `make coverage`, `make ci-dev`,
`make ci-local`) leave the services as they found them. When the database is not running, the run
starts it with `make db-up` and stops it with `make db-down` when it ends, also after a failure or
Ctrl-C (`kn_with_test_database` in `scripts/shared/common.sh`). A database that was already running
stays up. The harness refuses a database whose schema `public` holds tables that no extension owns,
such as the InvenTree database published on the same host: integration tests drop and rebuild
schemas and run only against the KN database.

### Parallel runs

`tests/parallel_runs.py` is a pytest plugin that the local targets use through `-n auto`:

- Worker count: `tests/worker_sizing.py` takes the smallest of the CPUs this process may use (its
  affinity and a cgroup `cpu.max` quota), the usable memory divided by a per-worker budget, and,
  when a database is configured, the server's free connections divided by
  `CONNECTIONS_PER_WORKER` and its free lock table entries divided by `LOCKS_PER_WORKER`; never
  fewer than one. Usable memory is `MemAvailable`, or the room left under the tightest cgroup
  `memory.max` of the process when that is smaller, minus a 2 GiB reserve; where the system
  reports neither (no `/proc/meminfo`), memory sets no limit. The budget is 0.5 GiB for unit runs,
  1 GiB for database runs and 2.5 GiB for runs that can select `heavy` tests.
- Small computers: with less than 24 GiB in total (`MemTotal`, or a tighter cgroup limit) a run that
  can select `heavy` tests uses one worker, so those tests run one after another.
- Memory check: a database run needs 1.5 GiB of free memory and a heavy run 3 GiB, one worker and
  the controller. With less, the run stops before its first test and says so. A numeric
  `PYTEST_WORKERS` replaces the rule and skips the check. The run prints, for example,
  `test workers: 6 workers, limited by memory (cpus 12, usable memory 3.3 GiB of 14.7 GiB, free
  database connections n/a, free locks n/a)`.
- Databases: the controller draws a random 31-bit token and holds the session-level advisory lock
  `(0x4B4E5444, token)`. The first process that needs a database builds `kn_test_<token>_template`
  with the deployment upgrade (`kn db upgrade`) under the lock `(0x4B4E5442, token)`, loads the
  reviewed seeds and closes it to connections. Every process clones it as `kn_test_<token>_w<pid>`
  with `CREATE DATABASE ... TEMPLATE`, converges the platform policy on the clone (database
  privileges are not copied), and points `KN_TEST_DATABASE_URL` at it, also for the programs that
  tests start. A process drops its clone when it ends, and the session drops every database of its
  token. A starting session drops the databases of every token whose lock is free, the leftovers of
  a killed run. All these advisory locks live in the maintenance database `postgres`, so a nested
  test session configured with a clone still sees them. When the controller cannot open a session
  (for example, a server without `postgres`), a pytest-xdist worker stops at its first integration
  test with that reason instead of sharing the configured database; in one process the tests use the
  configured database as before.
- Tests that commit share one more database of the process, `committed_engine` in `tests/conftest.py`:
  it is created on first use, and each test starts with a rebuild that empties it.
- A heavy test that needs a database of its own uses `scratch_database(database, label)` from
  `tests/integration/worker_databases.py`, or adds `governed=True` for a clone of the template: it
  creates `kn_test_<token>_<label>_<suffix>`, yields the name, and drops the database afterwards.
  Under the session token, a database that a killed run never dropped is swept by the next session
  like the clones.
- Roles: the platform policy writes a role only when it is missing or its attributes differ.
  Roles are shared by every database of the cluster; an `ALTER ROLE` in a rebuild transaction
  that is rolled back at the end of a test blocked every other worker's rebuild until then, and
  failed it with `tuple concurrently updated` when the first committed.
- `serial` tests, which measure time, run after the other tests. In a parallel run each
  test holds the shared advisory lock `(0x4B4E5458, token)` and a `serial` test takes it
  exclusively; PostgreSQL queues lock requests in order, so it is not starved.
- `--run-evidence=DIR` writes `DIR/<run-id>/run.json`: worker count, sizing and host resources,
  duration, outcome counts, and peak memory of the controller, of each worker, and of the run's
  cgroup. The local targets write to `$DATA_DIR/test-runs/`. pytest-xdist workers deselect on
  their own; each reports its count, which is the same in every worker because each collects the
  whole suite, so serial and parallel records compare the same counts.
- The local database runs with `max_locks_per_transaction=1024` (`deploy/compose.yaml`): a
  development rebuild holds about 4,400 locks in one transaction, and the default of 64 per
  connection gives the whole server 6,400. `tests/deploy/test_compose.py` checks that the setting
  fits a rebuild for every worker that the connection limit allows.
- The connection limit follows the computer: 6 for each CPU and 10 more, from 100 to 800
  (`kn_db_max_connections` in `scripts/shared/common.sh`). So the CPUs or the memory limit a database
  run, up to 131 workers. `KN_POSTGRES_MAX_CONNECTIONS` in `.env` replaces it. A database that already
  runs gets a new limit at the next `make db-up`, which restarts it.

### Fast rebuilds

Ordinary cases use `seeded_connection` on the worker clone with an isolated temporary directory and
a transaction that rolls back. A test that commits or reconstructs state needs a separate reset.
`tests/integration/fast_rebuild.py` replaces those two steps in tests (`_recreate_schemas` and
`_verify_schemas` in `src/kn/db/rebuild.py`): when the schemas are intact, it empties every table
but the contract marker and the migration version. Platform policy, seeds, journal and archive
replay run as in production.

- Intact means that a fingerprint of the catalog equals the one that the template database of the
  test session carries, taken after its verified upgrade. It covers owners, privileges, columns,
  defaults, constraints, indexes, triggers and their state, functions, views, comments and the
  installed contracts.
- The full rebuild runs for the first rebuild of a process outside a test session, for changed or
  missing schemas, for other contracts than the installed ones, and when a test replaced a step of
  the rebuild.
- Tests marked `full_rebuild` never use the fast one. A rebuild that a test starts as a program is
  always full.
- A fast rebuild takes its locks as a full one does, in the
  [order of locks](data-contracts/rebuild.md#order-of-locks) of production.

`tests/integration/test_fast_rebuild.py` compares the rows of every table with those of a full rebuild
and damages the schemas in several ways that the fingerprint must notice.

### Full suite

The group gate keeps ordinary database tests alongside a separate clean recovery scenario.
`tests/integration/test_integrity_history.py` loads a public source and imports a scripted InvenTree
instance. It interrupts the first import, completes it by a rebuild and checks that a repeated run
adds nothing. It then loads a corrected name and an emptied field, merges two companies by a review,
and loads a late name of the merged record. It checks explicit claims, facts, the private price, the
public ZIP and the decision ID across two further full rebuilds. It also compares SQL projections
and durable input bytes. The test passes the complete snapshot, including identifiers, to
[package export](data-interchange.md#package-export) for both audiences.

`make ci-local` records the time and the tested content digest of its pass in
`$DATA_DIR/cache/full-suite.json`. The file stays outside Git, so each computer has its own pass and
a missing one only means another run. Input changes during the run prevent recording.
`make plan-status` and `make plan-task` report whether the pass covers the current inputs. Group
audits require `make ci-release`. A task needs a pass only when it names that gate. Both that gate
and `make ci-task` call `tests/task_gate.py`, which reuses a pass that covers the content and then
repeats only the static checks. The heavy and adapter tests of `make ci-release` always run. There
is no periodic task counter.

### Shared runs

`tests/shared_runs.py` runs `release-heavy` and `test-inventree` at the same time when the computer
has at least 24 GiB of memory in total and each run would have room for one heavy worker, its
controller and the reserve. Otherwise it runs them in turn and stops at the first failure. Together,
each run writes `$DATA_DIR/test-runs/shared/<target>.log`, every run finishes, and one failure fails
the gate.

`PYTEST_SHARE=<percent>` gives a run its part. `tests/worker_sizing.py` then takes that part of the
CPUs, free memory, connections and lock table. The heavy tests get 75 and the InvenTree gate, which
is one process, 25. On the 16-CPU, 30 GiB development host the stage took 4.5 minutes together and
about 6.3 minutes in turn. Equal halves left the heavy tests 3 workers and saved nothing. A run with
a share refuses `serial` tests, because the lock that keeps them alone belongs to one run. A run
that started the database leaves it running while another client is connected, and says so.

### Weak computers

`src/kn/quality/host.py` calls a computer with less than 24 GiB of memory in total weak. Heavy tests
run one at a time there, and the plan offers tasks marked `Host: STRONG` last.

`tests/memory_pause.py` protects a parallel run whose memory is taken by other programs after the start.
Before each test a worker reads the free memory. With less than the budget of one worker it waits until
memory is free again or until it holds the permit that one worker at a time can take. Running tests
finish, so the run becomes slower and does not stop. The summary says how many tests waited.

### Task tests

The [task selection rules](../../guide/development.md#how-a-task-selects-tests) are shared with the
template. KN defines its checks in `src/kn/quality/task_policy.py`. For example, an identity store
edit runs identity units and the rollback and concurrent writer cases. A translation edit selects
localization tests. A change to the schema, a shared journal or an unmapped input requires the group
gate. Pinned adapter checks are additional and use only the disposable test stack.

## Verification

| Check | Command | Expected result |
| --- | --- | --- |
| Compose and manifest rules | `make test` | `tests/deploy/test_compose.py` passes: digest pins match the manifest, only the database publishes one port and only on `127.0.0.1`, only publishing services join `loopback`, the other networks are internal and isolated, the database resolves no external name, unprivileged services, secret files, the volume under `DATA_DIR`, and the schema lists cover `domains/` |
| `DATA_DIR` in make | `make test` | `tests/deploy/test_make_data_dir.py` passes: in a copy of the project, `make -n` gives the pytest cache below the `DATA_DIR` of `.env` or the environment, as one argument when the path contains a space |
| Shell helpers | `make test` | `tests/scripts/test_common_db.py` passes against a stubbed `docker`, including the default and configured host port, the refused port values, and the test connection |
| Harness without a database | `make test` | `tests/test_integration_harness.py` passes: configuration, deselection of `integration` and `heavy` tests, the skip reason, the failure for an unreachable database without the password, and marking by fixture use |
| GitHub runs unit tests only | `make test` | `tests/deploy/test_ci_workflow.py` passes: no job starts a service or a job container, the workflow runs only `uv sync` and `make ci-github`, and `make -n` shows the unit selection for `ci-github`, the added development selection for `ci-dev`, and the added local-only selection for `ci-local` |
| Integration tests | `make test-integration` | `49 passed`; afterwards no `kn_test_*` schema and no advisory lock remain |
| Every test | `make db-up`, then `make ci-release` | all required checks execute and pass, including the adapter |
| Choice of tests | `make test` | `tests/quality/test_task_tests.py` passes: affected paths select the right tier and missing or skipped cases fail |
| State of the full suite | `make test` | `tests/quality/test_full_suite.py` and `tests/quality/test_plan_summary.py` pass: content-based reuse, group scheduling and ordering on a weak computer |
| Fast rebuilds | `make test-integration` | `tests/integration/test_fast_rebuild.py` passes: the rows of a full rebuild, and 13 kinds of damage that end the fast one |
| Memory pause | `make test` | `tests/test_memory_pause.py` passes: tests wait while memory is short, and one worker always goes on |
| Parallel runs | `make test`; `make ci-local` and `make ci-local PYTEST_WORKERS=0` | `tests/test_worker_sizing.py`, `tests/test_run_evidence.py`, and `tests/integration/test_worker_databases.py` pass (two workers rebuild at once in isolation, a killed session's databases are dropped at the next start, a passing parallel session leaves none); both runs give the same passed and skipped counts, and afterwards no `kn_test_*` database remains |
| GitHub gate from a fresh copy | In a copy of the tracked and untracked, not ignored files, for 3.12 and 3.13: `uv sync --locked --extra dev --python <version>`, then `make ci-github PYTHON_VERSION=<version>` | both exit 0 without Docker or a database |
| Healthy from empty | `make db-reset` | exits 0 with the container `Healthy` |
| Roles and privileges | `make db-verify` | the `Database schemas and roles verified.` notice |
| Loopback only | `docker port <container>`; `pg_isready` to the host LAN address and, from a container on the default bridge, to the container addresses and the bridge gateway | `5432/tcp -> 127.0.0.1:15432`; every other probe reports `no response` |
| Password required | `psql -w -h 127.0.0.1 -p 15432 -U postgres -d kn` | `fe_sendauth: no password supplied` |
| No outbound traffic | In the container: `timeout 5 bash -c 'exec 3<>/dev/tcp/1.1.1.1/53'` and `getent hosts one.one.one.one` | both fail, while a container on the default bridge connects and resolves |

`src/kn/db/privileges.py` reads PostgreSQL catalogs to check role attributes, memberships and their
options, schema owners, database and schema grants, existing table, column and sequence grants,
owner defaults and the identity lock function. This check needs no DDL. The role tests plant extra
rights and check refusal or repair. `verification.py` compares the installed structure to contract
metadata. `governance.py` checks the Alembic head and installed contract digests.

## Image updates

Change the tag, the digest, the component versions, and the pin date in `deploy/versions.yaml` and
the image reference in `deploy/compose.yaml` together; `make test` checks that they agree.

- Same PostgreSQL major: `make db-up` recreates the container on the existing volume, and the
  bootstrap updates the installed PostGIS extension to the new library. The smoke test fails while
  the installed version differs from the manifest.
- New PostgreSQL major: the cluster lives in `$DATA_DIR/postgres/<major>/docker/`. The entrypoint of
  an 18 or later image refuses to start when it finds a cluster of another major, so `make db-up`
  fails after its 180 s wait with that error in the log tail. In the
  [development phase](../../design/spec.md#development-and-release-phases) the path is
  `make db-reset` and a rebuild; see [Known limitations](#known-limitations).

## Durable findings

- A local database with older contracts makes `make db-up` and the local test targets fail with
  `E_CONTRACT` and rule `contractDigest` or `contractBaseline`. It needs `make db-rebuild`.
- Governance now runs after TCP server readiness. A failed policy or migration rolls back and
  makes `make db-up` fail; the running server can still be healthy. Retry `make db-upgrade` after
  fixing the cause. Readiness is not permission to load an unverified schema.
- `pg_isready` reports `no attempt` for a user ID without a passwd entry unless `--username` is
  given. The healthcheck passes it explicitly.
- On Docker Engine 29.9.3, an `internal: true` network still gives the host a bridge address that
  reaches container ports. `gateway_mode_ipv4: isolated` removes it. Engines without bridge
  gateway modes are untested. On such an engine the host could reach the container address,
  still behind SCRAM authentication.
- Docker publishes no port of a container that is attached to internal networks only. On Engine
  29.9.3, `docker run --network <internal> -p 127.0.0.1:15499:5432` starts and records the
  binding, but nothing listens on the host. The database therefore also joins `loopback`.
- On `loopback`, `host_binding_ipv4: 127.0.0.1` binds a port written without an address to
  loopback as well. `docker-proxy` serves the loopback port, so it works without IP masquerade.
- pytest deselects by `-m` in the `pytest_collection_modifyitems` hook of its mark plugin. The
  conftest hook that adds the `integration` marker is `tryfirst`. Without it, a test outside
  `tests/integration/` that uses a database fixture is not deselected; a mutation check confirmed
  this.
- In a `postgis/postgis` container that runs the image's own init script, `make db-verify` still
  passes. Only the smoke test's extension check fails, on `postgis_topology`.
- With psycopg 3, `password=""` and a `passfile` that does not exist make libpq send no password,
  so the refusal check does not depend on `PGPASSWORD` or `~/.pgpass`.
- The image entrypoint looks for a `PG_VERSION` file in `/var/lib/postgresql/*/docker` and exits
  with `there appears to be PostgreSQL data in: /var/lib/postgresql/18/docker` when the cluster
  belongs to another major. Measured by starting the pinned image with `PG_MAJOR=19` on an 18
  volume. It creates an empty `19/` directory before it exits.
- After an image update within one major, the library is new at once, but `pg_extension` keeps the
  old PostGIS version until `ALTER EXTENSION postgis UPDATE`. `postgis_lib_version()` alone does
  not show the drift.
- Concurrent `GRANT` and `ALTER DEFAULT PRIVILEGES` on the same objects fail with
  `tuple concurrently updated`. Two `make db-up` at once failed in 5 of 5 rounds before the
  bootstrap took its advisory lock.
- Docker's embedded resolver at `127.0.0.11` forwards unknown names to the host's resolvers for a
  container on a non-internal network, even without source NAT. With `dns: [127.0.0.1]` it forwards
  them to the container's own loopback, where nothing answers, and it still answers service names.
- `SET ROLE` is checked against the session user, not the current role, so a superuser session
  that runs `SET ROLE kn_x_reader` can still `SET ROLE postgres`. A test of role escalation acts
  as a login role through `SET SESSION AUTHORIZATION`.
- pytest prints the arguments of a failing test with `repr()`. A dataclass field with a secret
  needs `repr=False`.
- A killed server process restarts under `restart: unless-stopped` and is healthy again after
  about 3 s of crash recovery. Docker does not restart a container that is only unhealthy.
- A service restart during a test fails that test with `AdminShutdown` at once, and the teardown
  of `scratch_schemas` reports the same error. The next session drops the schemas left behind.
- The builtin `C.UTF-8` collation sorts by code point, so the Ukrainian letters U+0490, U+0404,
  U+0406, and U+0407 (Ghe with upturn, Ie, I, and Yi) sort outside the alphabet. Display order
  uses `COLLATE "uk-UA-x-icu"`, which is available in the image. The builtin collation never
  changes with the C library of a new image digest.
- Advisory locks belong to one database. A test session whose configuration named a worker
  clone did not see the controller's lock in `kn` and took live worker databases for leftovers
  (`cannot drop the currently open database`); the test locks therefore live in `postgres`.
- A development rebuild holds about 4,400 locks in one transaction (measured with `pg_locks`), and
  the server-wide lock table holds `max_locks_per_transaction x (max_connections +
  max_prepared_transactions)` entries, 6,400 by default: a second concurrent rebuild failed with
  `out of shared memory` and the hint to raise `max_locks_per_transaction`.
- `ALTER ROLE` writes the shared `pg_authid` row even when nothing changes. Another database's
  `ALTER ROLE` of the same role waits until that transaction ends and then fails if it committed.
  A concurrent-rebuild test with the old policy broke its barrier after the timeout.
- `CREATE DATABASE ... TEMPLATE` does not copy the database ACL: the `CONNECT` grants of the KN
  roles are missing on a clone until the platform policy runs on it.
- Alembic keeps its migration context in a module global, so two rebuilds on threads of one
  process interfere (`permission denied to change default privileges`). Parallel rebuilds need
  processes, as pytest-xdist runs them.
- pytest-xdist resolves `-n auto` through `pytest_xdist_auto_num_workers` before
  `pytest_configure` runs, and the project's `-q` hides the report header, so the plugin prints
  its choice at session start.
- pytest reads the command line before it loads the plugin that defines an option: with
  `--run-evidence DIR` as two arguments it took an existing `DIR` for a test path and its
  rootdir. The Makefile writes `--run-evidence=DIR`.
- The user systemd instance on the development host delegates only the `cpu`, `memory`, and
  `pids` controllers, so `systemd-run --user -p AllowedCPUs=...` is ignored without a message and
  the process keeps every CPU. `taskset` limits the affinity that the sizing rule reads.

## Known limitations

Each entry names the open task that owns it.

- Outbound traffic was measured on one host with a default route. TCP to an outside address times
  out and external names do not resolve. Whether packets leave the host with their private source
  address was not measured, only that no reply returns. No firewall rule blocks egress, because
  Compose cannot set one. The planned task `security-test-suite` owns this.
- A new PostgreSQL major has no upgrade path that keeps data: the entrypoint refuses the old
  cluster, and the development phase runs `make db-reset` and a rebuild from the durable inputs.
  This is on purpose while the database is a reproducible projection of those inputs.
  `release-migration-mode` owns the upgrade after a release: `pg_upgrade --link`, which the single
  mount at `/var/lib/postgresql` allows, or a dump and restore.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- The host reaches the container address on `loopback` directly, as on any non-internal bridge.
  That path needs the password like the published port. Containers on other Docker networks and
  other hosts on the LAN got no response.
- GitHub Actions runs no database test, so a change that breaks the database or the harness passes
  there. Only `make ci-local` or `make test-integration` on a development host catches it, and the
  local-only tests run on one Python version, the one of `.venv`.
- The image is published for `linux/amd64` only. Another architecture needs a different image,
  recorded in the manifest as a fallback.
- Adding a schema to the bootstrap reaches an existing volume on the next `make db-up`. Removing
  one needs `make db-reset`.
- A `serial` test waits until the running tests finish, and the other workers wait while it runs.
  No test carries the marker: the scale tests count work instead of time.
- The memory budget per worker was measured on the 20-CPU development host. The small computer
  was simulated there using `taskset -c 0-7 systemd-run --user --scope -p MemoryMax=15G
  -p MemorySwapMax=0 make ci-local` chose 8 workers and peaked at 4.5 GB in the scope. The
  database container, whose memory grows by about 87 MB per worker, ran outside the scope, and the
  simulation shares the development host's disk and CPU speed. A run on the 15 GB computer itself
  would confirm the budget there; a memory kill or swapping on that computer reopens the budget.
- Two tests take about 10 s in one process without the `heavy` marker
  (`test_cli_merge_split_rebuild_and_reclassify`, 10.5 s, and
  `test_rebuild_from_the_fixture_archive_with_and_without_the_ledger`, 10.4 s). They stay in the
  development tier, which runs in parallel in about 95 s; the tier report lists them in serial
  runs. A test that grows well past the threshold is marked.

The Python governance replacement, development baseline and initial space dataset are documented
in [data contracts](data-contracts.md).
