# InvenTree Exchange

The [InvenTree exchange](../../design/spec.md#inventree-exchange) capability is planned. What
exists is access to InvenTree instances and a test service: a local development stack from a
vl-itree checkout, a test stack that runs the pinned vl-itree release beside it, a candidate stack
for the upgrade check, a seed with a synthetic catalogue, one view-only check for any of them or a
separate node, and the profile template that records what an instance allows. The owner's
`vl-itree` instance is the local development stack, at `https://inventree.localhost:18443`. The
[InvenTree instance setup guide](../../guide/inventree-instance.md) has the steps and variables.
Records [0096](../records/0096-adhoc-inventree-dev-instance.md),
[0098](../records/0098-inventree-exchange-inventree-test-service.md), and
[0101](../records/0101-inventree-exchange-provide-inventree-instance-access.md) hold the evidence.

## Pinned counterpart

The `inventree` section of `deploy/versions.yaml` records the vl-itree release tag `v2.0.0`, its
commit, the target InvenTree `1.7.6` with API version 570, and the four image tags and digests.
`kn.interchange.inventree.release` reads it for the shell helpers, and
`tests/interchange/inventree/test_release.py` checks that it agrees with the
[target release](../../design/integrations/inventree.md#target-release) table.

## Instance access

| Target | Effect |
| --- | --- |
| `make inventree-dev-setup VL_ITREE_DIR=/abs/path` | All steps below on a new or used host: link, prepare, up, access. Prints the commands that trust the CA |
| `make inventree-dev-link VL_ITREE_DIR=/abs/path` | Clones the pinned release, or fetches its tag with force and checks it out, and saves the path in `.env`. Refuses changed files and a tag that is not at the pinned commit |
| `make inventree-dev-prepare` | Refuses a checkout that is not at the pinned release or has changed release files. Writes the checkout's `.env` (mode 600): a random database password, bind `127.0.0.1`, ports 18080 and 18443, site URL `https://inventree.localhost:18443`, internal CA, and `INVENTREE_DB_HOST_PORT=15433`. Adds missing lines to an existing file and refuses a different value. Runs vl-itree's `check` |
| `make inventree-dev-up`, `make inventree-dev-down` | vl-itree's `up`, with the same release check, and `down`, which keeps the data |
| `make inventree-dev-access` | After `inventree-dev-up`: exports the CA root, creates the `kn-read` group with view-only `part_category`, `part`, and `purchase_order`, and the passwordless `kn-exchange` user in that group, issues a token when the token file is missing or refused, and runs the check |
| `make inventree-check` | `GET /api/` and `GET /api/user/me/roles/` over verified TLS with the token; prints versions, warns when they differ from the pinned target, and fails unless access is view on exactly the three roles |
| `make inventree-check INSTANCE=<id>` | First checks `interchange/inventree/instances/<id>.yaml` against the URL and the CA fingerprint, and sends no token when they differ. The profile's resources then decide whether the stock roles are required or refused |

## Test service

| Target | Effect |
| --- | --- |
| `make inventree-test-prepare` | Extracts the pinned tag's deployable files with `git archive` into `$DATA_DIR/inventree-test/vl-itree/` after checking the tag's commit and the release's image pins; writes `.kn-release` and `.env`: instance `kn-inventree-test`, ports 28443, 28080 and database 25433 |
| `make inventree-test-up`, `make inventree-test-down` | vl-itree's `up` and `down` in the test stack: project, network and containers `kn-inventree-test*`; down keeps the data |
| `make inventree-test-access`, `make inventree-test-check` | Access and check for the test stack, with its CA and token in `$DATA_DIR/inventree-test/secrets/` |
| `make inventree-test-seed` | Creates the test-only writer `kn-seed` and loads `tests/fixtures/inventree/seed/catalogue.json` through the API, then checks that each entry matches exactly one object |
| `make inventree-candidate-*` | The same for `RELEASE` of the checkout as instance `kn-inventree-candidate` on ports 38443, 38080 and 35433, under `$DATA_DIR/inventree-candidate/` |
| `make test-inventree` | Runs the `inventree` tests on the seeded test stack; starts and stops a stopped stack, also on failure or interrupt, and leaves a running one up |

The [instance profile template](../../guide/templates/inventree-instance.yaml) is a valid
`adapter_api` candidate for `kn source validate`: site URL, CA fingerprint, request budget,
read-only direction, and the resource allowlist, which includes `supplier_price_break`.
`interchange/inventree/instances/vl-itree.yaml` is the profile of the owner's instance: read-only,
ten resources, no stock. It stays a `candidate`, with placeholders for the parser and the schema
fingerprint, so it enables no import. It is the same on every host and holds no path or CA
fingerprint.

The vl-itree checkout is `KN_VL_ITREE_DIR` (default `../vl-itree`, relative to the project root), or
`VL_ITREE_DIR=/abs/path` on one `make` command. The owner's instance runs the pinned release
`v2.0.0` ([record 0102](../records/0102-inventree-exchange-align-vl-itree-release.md)).

Variables: `KN_INVENTREE_URL`, `KN_INVENTREE_CA_FILE`, `KN_INVENTREE_CA_SHA256`,
`KN_INVENTREE_TOKEN_FILE`, and the port variables `KN_INVENTREE_<DEV|TEST|CANDIDATE>_<HTTPS|HTTP|DB>_PORT`
(`.env.example`). Secrets live under `$DATA_DIR/secrets/inventree/` and each named stack's
`secrets/` (directory mode 700, token mode 600). Tokens reach `curl` through a private temporary
file and the seed through its token file, never a command line.

The shell code is `scripts/shared/inventree.sh` (any node and the manifest readers),
`inventree-local.sh` (preparing a stack on this host and its accounts), `inventree-stacks.sh` (the
test and candidate profiles, the ports, and the release extraction), `inventree-dev.sh` (the
vl-itree checkout of this host and the development instance), and `inventree-testing.sh` (the seed
and the lifecycle of a test run). The Python code is `src/kn/interchange/inventree/`:
`release.py`, `access.py` (the role and profile rules; it sends no request), `client.py` (loopback
HTTPS only, verified with the stack's CA), `seed.py`, and `seed_command.py`. The server container
name follows vl-itree's naming: `<instance>-server`, or `inventree-server` for the default
instance.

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
  tests/scripts/test_inventree_dev_shell.py \
  tests/interchange/inventree tests/sources
make test-inventree
```

## Known limits

- The InvenTree PostgreSQL is published on loopback (15433 development, 25433 test, 35433
  candidate) for people with a database client. KN code uses only the REST API.
- The three `kn-exchange` roles also let the token read contacts, addresses, users, purchase
  orders, and the audit log. InvenTree 1.7.6 has no narrower role; the resource allowlist is what
  keeps KN from requesting them.
- `make ci-local` does not start InvenTree; the `inventree` tests skip there and run through
  `make test-inventree`.
- A new volume has a new internal CA and server secret. Access and seed replace a stored token
  that the instance refuses.
