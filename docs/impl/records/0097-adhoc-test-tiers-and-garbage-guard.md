# Test tiers and the test garbage guard

## Work contract

Direct requests from the owner:

1. Design tests that ensure no system garbage is left by temporary test artifacts, and delete the
   old Docker volumes.
2. Investigate whether such heavy tests are needed. Split them into a minimal GitHub CI tier, a
   regular development tier, and a full long-running suite.
3. Open a plan task for running the database tests in parallel. Some development happens on a
   computer with 15 GB of RAM, so the parallelism must adapt to the resources of the computer at
   hand.

4. Move Docker's data out of the home directory, keep InvenTree data in its configurable data
   directory, and stop services that a test run started. `/mnt/lvdata` is mounted by hand and is
   sometimes missing at boot.
5. InvenTree also runs as a production configuration: make sure no repository logic can delete
   its data by mistake while testing.

## Implementation and decisions

Garbage found on the host and removed: seven anonymous Docker volumes (552 MB, PostgreSQL 18 data
directories) left by containers whose image declares a `VOLUME` without a mount, pytest's
`/tmp/pytest-of-<user>` retention (165 MB), and temporary files of earlier agent runs. The overlay
mounts under the Docker root are the root filesystems of running containers, one per container. The
isolated InvenTree test stack (`kn-inventree-test`, five containers) was stopped with
`make inventree-test-down`; its data is kept.

Garbage guard:

- `tests/garbage_guard.py` gives each pytest session a private directory outside the checkout. Its
  `tmp/` is `TMPDIR`; anything left in it fails the session and is removed. pytest's `tmp_path`
  directories live in its `basetemp/`, removed after a passing session. Nested pytest sessions run
  inside `nested_session_environment()`. With pytest-xdist the controller owns the session.
- `deploy/versions.yaml` records every `VOLUME` of each pinned image. `tests/deploy/test_compose.py`
  checks that each is mounted exactly, and `tests/deploy/test_image_volumes.py` (integration)
  checks the record against the pulled image.
- vl-itree got the same rules in its own suite (`tests/run.sh`): a private `TMPDIR` that must end
  empty, and no new Docker container, volume, network, or image.

Test tiers, measured on the 20-CPU, 62 GB development host:

| Tier | Command | Before | After |
| --- | --- | --- | --- |
| Minimal, GitHub Actions | `make ci` | about 5 min | 29 s |
| Regular development | `make ci-dev` (new) | not available | 9.5 min |
| Full | `make ci-local` | about 21 min | about 13.5 min |

- Unit tests: half of their time went to linting the same unchanged contracts again and again,
  each time reparsing and rechecking the pinned schemas. `src/kn/contracts/schemas.py` now caches
  the checked schemas and their validators by content, and `lint_contract` records the accepted
  documents by schema and canonical content digest. The pins are still verified on every call, and
  a rejected document is always checked again. Unit time fell from 277 s to about 105 s in one
  process.
- The unit tests run in parallel processes (pytest-xdist, `PYTEST_WORKERS`, default `auto`): 22 s.
- The CLI golden tests ran 41 CLI processes one after another. Independent runs now go at once
  through `run_cli_concurrently`, still one process each.
- Integration tests of 10 s or more carry the `heavy` marker (12 tests), so the development tier
  leaves them out. `make test-integration` now selects `integration and not heavy`, and
  `make test-heavy` runs the heavy tests. `make ci-local` keeps its meaning, so the plan gates that
  name it stay valid. `tests/tier_report.py` lists slow tests without the marker; it never fails a
  run.
- The archive crash test starts its child with `spawn`, because forking a threaded xdist worker
  can deadlock.

`uv.lock` gains only pytest-xdist and execnet. It was written with uv 0.13; the installed uv 0.11
would downgrade the lock format, so the lock was refreshed with a newer uv.

Docker and InvenTree data:

- Docker's data-root moved from `/home/user/docker-data` to the default `/var/lib/docker` on the
  root file system (a rename; images stay in `/var/lib/containerd`). The stale earlier
  `/var/lib/docker` is kept as `/var/lib/docker.stale-before-2026-11-20`, and the old
  `/etc/docker/daemon.json` as `daemon.json.before-data-root-move`. No container mount is under
  the home directory any more.
- Every InvenTree mount is a bind mount into `ITREE_DATA_DIR` (or the repository's Caddyfile and
  the owner TLS files). vl-itree now declares each with `create_host_path: false`: before, Docker
  created a missing source, so a boot without `/mnt/lvdata` would have started an empty database
  and a new CA on the root disk. `make down` (`--volumes`) cannot remove data: no named volume
  exists, and a test enforces that every mount is such a bind mount.
- The vl-itree tests' `docker` shim passed any compose call that contained the word `config`; it
  now passes only the `version` and `config` subcommands, with a test of the refusals.
- KN: the test stack commands refuse unless the stack names instance `kn-inventree-test`, and
  preparing it refuses a test directory that overlaps the checkout. The integration harness
  refuses a database whose schema `public` holds tables of another application (InvenTree uses
  Django tables there). The local test targets start a stopped KN database and stop it when the
  run ends (`kn_with_test_database`); a running one stays up. The InvenTree test stack is stopped;
  `inventree-test-service` now requires its tests to stop what they start.

## Acceptance evidence

Accepted for the direct requests.

- `make ci`: 2093 passed in 22.9 s of tests, 29 s in all; no temporary file left.
- `make ci-dev`: unit part as above; integration part 240 passed, 1 failed, 7 errors in 544 s.
  The failures exist without this change (see Handoff). The tier report listed no slow test
  without the `heavy` marker.
- Local-only selection (`integration or heavy`): 778 s, down from 1194 s.
- `tests/test_garbage_guard.py`: a leaky nested session fails and is cleaned, also with two xdist
  workers; a clean session leaves nothing.
- vl-itree `make ci`: all suites passed (2, 46, 22, 9); the guard reported no temporary file and
  no new Docker object.
- After the data-root move and the mount change: `make inventree-check` in KN passes against the
  development stack with the stored CA; the data and the CA are unchanged.
- With the KN database stopped, `kn_with_test_database` started it, `test_harness_guard.py` and
  `test_image_volumes.py` passed, and the database was stopped again.

## Handoff

- `parallel-integration-tests` and `parallel-db-tests-implementation-audit` were added to the plan:
  146 tasks (122 agent, 24 human), up from 144 (120 agent, 24 human). The new group comes first in
  the sequence; no registry change.
- Existing failures, not caused by this work and still open: `rebuild` loads the interchange
  contract from `discover_project_root()`, so `tests/engine/test_rebuild_raw.py`,
  `tests/engine/test_curated_run.py`, and `tests/engine/test_retention.py` fail or error when a test
  works in a staged project directory. `test_postgresql_submit_cost_stays_flat` measured a submit
  ratio of 2.6 against its limit of 2.0 on two runs. `parallel-integration-tests` names both as
  prerequisites of its serial baseline.
- The InvenTree development stack and the KN database keep running as development services.
