# InvenTree Exchange

The [InvenTree exchange](../../design/spec.md#inventree-exchange) capability is planned. What
exists is access to InvenTree instances and a test service: a local development stack from a
vl-itree checkout, a test stack that runs the pinned vl-itree release beside it, a candidate
stack for the upgrade check, a seed with a synthetic catalogue, and one view-only check for any
of them or a separate node. The [InvenTree instance setup guide](../../guide/inventree-instance.md)
has the steps and variables. Records [0096](../records/0096-adhoc-inventree-dev-instance.md) and
[0098](../records/0098-inventree-exchange-inventree-test-service.md) hold the acceptance evidence.

## Pinned counterpart

The `inventree` section of `deploy/versions.yaml` records the vl-itree release tag `v2.0.0`, its
commit, the target InvenTree `1.7.6` with API version 570, and the four image tags and digests.
`kn.interchange.inventree.release` reads it for the shell helpers, and
`tests/interchange/inventree/test_release.py` checks that it agrees with the
[target release](../../design/integrations/inventree.md#target-release) table.

## Instance access

| Target | Effect |
| --- | --- |
| `make inventree-dev-prepare VL_ITREE_DIR=/abs/path` | Writes the vl-itree 2.x checkout's `.env` (mode 600): a random database password, bind `127.0.0.1`, ports 18080 and 18443, site URL `https://localhost:18443`, internal CA, and `INVENTREE_DB_HOST_PORT=15433`. Adds missing lines to an existing file and refuses a different value. Runs vl-itree's `check` |
| `make inventree-dev-access VL_ITREE_DIR=/abs/path` | After vl-itree's `make up`: exports the CA root, creates the `kn-read` group with view-only `part_category`, `part`, and `purchase_order`, and the passwordless `kn-exchange` user in that group, issues a token when the token file is missing or refused, and runs the check |
| `make inventree-check` | `GET /api/` and `GET /api/user/me/roles/` over verified TLS with the token; prints versions, warns when they differ from the pinned target, and fails unless access is view-only with the three roles |

## Test service

| Target | Effect |
| --- | --- |
| `make inventree-test-prepare VL_ITREE_DIR=/abs/path` | Extracts the pinned tag's deployable files with `git archive` into `$DATA_DIR/inventree-test/vl-itree/` after checking the tag's commit and the release's image pins; writes `.kn-release` and `.env`: instance `kn-inventree-test`, ports 28443, 28080 and database 25433 |
| `make inventree-test-up`, `make inventree-test-down` | vl-itree's `up` and `down` in the test stack: project, network and containers `kn-inventree-test*`; down keeps the data |
| `make inventree-test-access`, `make inventree-test-check` | Access and check for the test stack, with its CA and token in `$DATA_DIR/inventree-test/secrets/` |
| `make inventree-test-seed` | Creates the test-only writer `kn-seed` and loads `tests/fixtures/inventree/seed/catalogue.json` through the API, then checks that each entry matches exactly one object |
| `make inventree-candidate-*` | The same for `RELEASE` of the checkout as instance `kn-inventree-candidate` on ports 38443, 38080 and 35433, under `$DATA_DIR/inventree-candidate/` |
| `make test-inventree` | Runs the `inventree` tests on the seeded test stack; starts and stops a stopped stack, also on failure or interrupt, and leaves a running one up |

Variables: `KN_INVENTREE_URL`, `KN_INVENTREE_CA_FILE`, `KN_INVENTREE_CA_SHA256`,
`KN_INVENTREE_TOKEN_FILE`, and the port variables `KN_INVENTREE_<DEV|TEST|CANDIDATE>_<HTTPS|HTTP|DB>_PORT`
(`.env.example`). Secrets live under `$DATA_DIR/secrets/inventree/` and each named stack's
`secrets/` (directory mode 700, token mode 600). Tokens reach `curl` through a private temporary
file and the seed through its token file, never a command line.

The shell code is `scripts/shared/inventree.sh` (any node and the manifest readers),
`inventree-local.sh` (preparing a stack on this host and its accounts), `inventree-stacks.sh` (the
development, test, and candidate profiles and the release extraction), and
`inventree-testing.sh` (the seed and the lifecycle of a test run). The Python code is
`src/kn/interchange/inventree/`: `release.py`, `client.py` (loopback HTTPS only, verified with the
stack's CA), `seed.py`, and `seed_command.py`. The server container name follows vl-itree's
naming: `<instance>-server`, or `inventree-server` for the default instance.

Guards: every command on a named stack refuses a `.env` that does not name its instance or that
moves its data out of the stack directory, before any Docker call. The seed also refuses a server
container from another Compose project, and the client refuses a non-loopback URL. Preparing
refuses a `DATA_DIR` that overlaps the vl-itree checkout.

The account step runs Django code in the server container through `manage.py shell`. InvenTree
treats that command as read-only and skips its user-profile and group-permission signals, so the
code clears those two command flags for the session. Saving the group then runs
`update_group_roles`, which grants the Django permissions. In 1.7.6 only staff may create
parameter templates, so the test-only writer is staff, never superuser; `kn-exchange` is neither.

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/scripts/test_inventree_shell.py tests/scripts/test_inventree_stacks_shell.py \
  tests/interchange/inventree
make test-inventree
```

## Known limits

- The InvenTree PostgreSQL is published on loopback (15433 development, 25433 test, 35433
  candidate) for people with a database client. KN code uses only the REST API.
- `make ci-local` does not start InvenTree; the `inventree` tests skip there and run through
  `make test-inventree`.
- A new volume has a new internal CA and server secret. Access and seed replace a stored token
  that the instance refuses.
