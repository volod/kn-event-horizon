# InvenTree test service

## Work contract

```markdown
#### inventree-test-service

Compatibility claims need the target InvenTree release to test against, isolated from the owner's
instance.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: Docker Engine with Compose v2, and a vl-itree release with `ITREE_INSTANCE` and
  `INVENTREE_DB_HOST_PORT` (branch `vli-03-instances`, after `v1.0.0`). The joint target release is
  InvenTree `1.7.6` (API version 570). Its
  [target release](../design/integrations/inventree.md#target-release) table gives the InvenTree,
  PostgreSQL, Redis, and Caddy image tags and digests. The isolated test stack exists:
  `make inventree-test-prepare`, `inventree-test-up`, `inventree-test-access`,
  `inventree-test-check`, and `inventree-test-down` run a copy of the vl-itree checkout as
  instance `kn-inventree-test` beside the development stack
  ([InvenTree instance setup](../guide/inventree-instance.md#test-stack)).
- User-visible outcome: The test stack runs the target release from the vl-itree release tag that
  pins it, and a candidate release starts as a second named instance beside it for the upgrade
  check. A seed command loads one synthetic catalogue: companies, manufacturer parts, supplier
  parts, price breaks, parameter templates, parameters, categories, parts, and attachment links.
- Scope boundary: The seed script and its write account, which exists only in test stacks; the
  candidate instance with its own ports; and the four image tags and digests plus the `vl-itree`
  release tag in `deploy/versions.yaml`. Certificate verification uses each stack's internal CA.
  No connection to an owner instance. A test run that starts the test stack stops it when it ends,
  also after a failure or an interrupt, as `kn_with_test_database` does for the KN database; a
  stack that was already running stays up. Test commands act only on the instance named
  `kn-inventree-test`, never on the development or owner stack and their data.
- Data and artifact paths: `$DATA_DIR/inventree-test/`, `scripts/shared/inventree-stacks.sh`,
  `deploy/versions.yaml`, `tests/fixtures/inventree/seed/`, `Makefile`.
- Execution path: Prepare the test stack from the checkout of the pinning release tag, start it
  from empty volumes, and seed it through the API.
- Acceptance gates: The test stack reaches healthy from empty volumes beside the development stack,
  and `GET /api/` reports version `1.7.6` and API version 570. The seed loads the catalogue, and
  the API reports the expected counts. No port is published beyond loopback. After a test run
  that started the test stack, its containers are gone and its data directory is kept; the
  development stack's containers and data are unchanged. `make ci` stays green without Docker.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Implementation and decisions

The owner released `vl-itree` `v2.0.0` (tag commit `5cbbd3f`) and asked to finalize the task.
`v2.0.0` replaces the `run-itree*.sh` layout with `make` targets, `scripts/itree.sh`, `.env`,
`docker/defaults.env`, and one data directory, `.data/`, so the KN helpers moved to that layout.

- **Pin.** `deploy/versions.yaml` gains an `inventree` section: the release tag `v2.0.0`, its
  full commit, the target `1.7.6` with API 570, and the four image tags and digests copied from
  the tag's `docker/versions.env`. `kn.interchange.inventree.release` reads it for the shell
  (`tag`, `commit`, `version`, `api`, `check-pins FILE`), so `scripts/shared/inventree.sh` no
  longer repeats the target version and API number. A test checks that the design page's target
  release table agrees with the manifest.
- **Release extraction.** `make inventree-test-prepare` resolves the pinned tag in the
  `VL_ITREE_DIR` git checkout, refuses it unless it names the pinned commit, extracts the
  deployable files (`Makefile make scripts docker .env.example`) with `git archive` into a
  temporary directory, and refuses a release without `ITREE_INSTANCE` or with other image pins
  before anything in the stack is replaced. The checkout's branch and working tree do not matter.
  `.kn-release` records the ref and commit. A rerun keeps `.env` and `.data/`.
- **Profiles.** `scripts/shared/inventree-stacks.sh` now has DEV, TEST, and CANDIDATE.
  The candidate, `kn-inventree-candidate` on 38443, 38080, and 35433 under
  `$DATA_DIR/inventree-candidate/`, takes any `RELEASE` ref and no pin check, for the later
  `inventree-upgrade-check`.
- **Guards.** Every command on a named stack refuses a `.env` that does not name its instance or
  that sets `ITREE_DATA_DIR`, before any Docker call; the lifecycle wrapper checks this before
  its `docker ps`. The seed also refuses a server container whose Compose project label is not
  the instance, and the Python client accepts only `https://` on a loopback host. The overlap
  guard between `DATA_DIR` and the checkout is kept.
- **Accounts.** One Django snippet now serves both accounts with `KN_RIGHTS` (`view`, `add`,
  `change`) and `KN_STAFF`. `kn-exchange` stays view-only and non-staff. The test-only writer
  `kn-seed` (group `kn-seed-write`) has view, add, and change on the three KN roles and is staff:
  the first live run showed that InvenTree 1.7.6 lets only staff create parameter templates
  (`IsStaffOrReadOnlyScope`); parameters and attachments follow the linked model's permission.
  It is never superuser and is created only by `kn_inventree_seed` on a named stack. A stored
  token that the instance refuses with 401 (a token of an earlier volume) is replaced on access
  and seed.
- **Seed.** `tests/fixtures/inventree/seed/catalogue.json` is a synthetic catalogue (invented
  names, `example.com` links): 5 categories, 4 companies, 4 parts, 3 parameter templates,
  4 manufacturer parts, 6 supplier parts, 10 price breaks, 6 parameters, and 3 attachment links.
  `kn.interchange.inventree.seed` finds each entry by its natural key before creating it, and
  `verify` fails unless each entry matches exactly one API object.
  `seed_command` is the command line that `make inventree-<test|candidate>-seed` runs.
- **Lifecycle.** `kn_with_inventree_test_stack` in `scripts/shared/inventree-testing.sh` mirrors
  `kn_with_test_database`. A stopped stack is started, given access, and seeded. It is stopped
  after the run, also after a failure or an INT or TERM. A running stack stays up. `make
  test-inventree` runs `pytest -m inventree` inside it. The new `inventree` marker adds
  `integration` and `heavy`, so the four stack tests never run in `make ci` or `make ci-dev`, and
  they skip in `make ci-local` without the stack's variables.
- **Old test stack.** The 1.x copy at `$DATA_DIR/inventree-test/` (with `.env.local` and its
  volume, CA and tokens) cannot run under 2.x. It was moved, not deleted, to
  `$DATA_DIR/inventree-test.v1-layout-2026-12-17/`, and the test stack was prepared fresh.
- **Docs.** The InvenTree guide, the design page (target release, deployment facts,
  requirements table, permission fact), the current-state page, the runtime-platform marker
  table, the development guide, the README, and `.env.example` describe the 2.x layout, the
  candidate, the seed, and `make test-inventree`. Two stale runtime-platform rows that still said
  the integration targets do not start the database were corrected.

## Acceptance evidence

Accepted on 2026-12-17.

| Gate | Command | Result |
| --- | --- | --- |
| Test stack from the pinning release tag | `make inventree-test-prepare VL_ITREE_DIR=<vl-itree>` | `Ready: release v2.0.0 (5cbbd3fa2f601760d6e514e1d7375fa7f4903e26) as kn-inventree-test`; `.env` names the instance, ports 28443, 28080, 25433 |
| Healthy from empty volumes beside the development stack; `GET /api/` reports `1.7.6` and API 570 | `make test-inventree` with an empty `.data/volume` and the development stack running | Stack started in about 80 s; `InvenTree 1.7.6 (API 570) at https://localhost:28443`; `test_the_stack_reports_the_pinned_target_release` passed |
| Seed loads the catalogue and the API reports the counts | same run | `created N of N` for all nine sections, then `5, 4, 4, 3, 4, 6, 10, 6, 3 in the API, as expected`; `test_the_api_holds_the_seed_catalogue` passed. A second seed while running created `0 of N` in every section |
| View-only access | same run | `Access is view-only: part, part_category, purchase_order`; `test_the_kn_token_cannot_write` got 403 |
| No port beyond loopback | same run, and `docker ps` with three stacks up | `test_no_port_is_published_beyond_loopback` passed; every published port of the development, test, and candidate stacks is on `127.0.0.1` |
| After a run that started it: containers gone, data kept | `make test-inventree`, then `docker ps -a` by project label | `4 passed`, `Stopped the InvenTree test stack that this run started; its data is kept.`; 0 `kn-inventree-test` containers; `.data/volume` holds `pgdb`, `media`, `secret_key.txt`, and the rest |
| A running stack stays up | `make test-inventree` with the stack already up | `4 passed`; the same 5 container IDs before and after; no start or stop message |
| Development stack unchanged | container IDs and `StartedAt`, volume tree listing, and API counts before and after | Identical: the same IDs, start times and `healthy`, the same volume tree hash, and the same 0 parts, companies, and categories |
| Candidate beside the test stack | `make inventree-candidate-prepare VL_ITREE_DIR=<vl-itree> RELEASE=origin/main` (`d94ec75`), `-up`, `-access`, `-seed`, then `-down` and `inventree-test-down` | `InvenTree 1.7.6 (API 570) at https://localhost:38443`, seed counts as expected; 15 containers of three stacks ran together; afterwards 0 containers and no network for either named stack, 0 Docker volumes |
| Failure and interrupt paths | `tests/scripts/test_inventree_stacks_shell.py` | Started stacks stop after a failed command (status kept), a failed setup (status 1), and SIGINT (exit 130); refusals for another instance, `ITREE_DATA_DIR`, overlap, another commit, other pins, a missing tag, and a foreign server container |
| `make ci` green without Docker | `make ci`; `DOCKER_HOST=unix:///nonexistent/docker.sock make test` | `2140 passed`, ruff, mypy, plan, and research checks clean; `2135 passed` with Docker unreachable before the last client tests were added |

Other checks: `kn.interchange.inventree` unit coverage 99%; `pymarkdown` and `git diff --check`
clean. `make coverage` reports 80.72% against the 90% floor; that gap predates this task: including
the non-database `heavy` tests gives the same figure, and the new package adds 240 statements at
99%.

## Handoff

- Plan before: 146 tasks (122 agent, 24 human). After: 145 tasks (121 agent, 24 human).
- Removed `inventree-test-service` from the `Requires` of `align-vl-itree-release`,
  `inventree-schema-registry`, and `inventree-exchange-implementation-audit`, and refreshed their
  dependencies for `v2.0.0`. `inventree-upgrade-check` now names the candidate targets.
- `inventree-schema-registry` is now CLEAR without prerequisites and can build on
  `kn.interchange.inventree.client` and `make test-inventree`.
- The moved 1.x test stack under `$DATA_DIR/inventree-test.v1-layout-2026-12-17/` holds only
  synthetic test data; the owner may delete it (container users own some files).
- The test and candidate stacks are stopped; their data directories are kept.
- Outside this task: the vl-itree `v2.0.0` `docker/versions.env` header comment still names
  `run-itree.sh` and `.env.local`, and the `make coverage` floor is not met (see above).
