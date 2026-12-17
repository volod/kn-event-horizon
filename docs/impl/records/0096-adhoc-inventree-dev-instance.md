# InvenTree development instance and access targets

## Work contract

Direct request: check whether the vl-itree documentation covers what
`provide-inventree-instance-access` needs. The InvenTree used for development is built from a local
vl-itree checkout and runs on the local host with Docker Compose, reachable on loopback and on
non-standard ports, so that another PostgreSQL or HTTP service on the host keeps its ports. If
needed, add a Make target that takes the vl-itree checkout path and prepares it, so that
`run-itree.sh up` gives a reachable instance. Production is a separate node and endpoint, so the
access settings are variables, and the guide covers both setups.

## Implementation and decisions

Review of the vl-itree documentation at `v1.0.0` against the access task:

| Need | vl-itree | Result |
| --- | --- | --- |
| HTTPS site URL | `INVENTREE_SITE_URL`, `INVENTREE_BIND_ADDR`, `INVENTREE_HTTPS_PORT`, `INVENTREE_HTTP_PORT` (`docs/network-tls.md`) | Covered; ports 18443 and 18080 for development |
| CA root and fingerprint | `run-itree.sh export-ca [FILE]` prints the SHA-256 fingerprint | Covered |
| PostgreSQL port | Not published; only the proxy is | No host conflict; KN never reads the InvenTree database |
| `kn-exchange` with view-only `part_category`, `part`, `purchase_order` | `docs/kn-api-user.md` lists `bom`, `stock`, `stock_location` and makes `purchase_order` optional | Gap: fixed on vl-itree branch `vli-03-kn-roles`, for the next release |
| Scripted account and token | Web UI only ("No script does this") | Gap for development: `make inventree-dev-access` |
| Token on the KN side | "Store it in KN's secret store" | Gap: `KN_INVENTREE_TOKEN_FILE`, default `$DATA_DIR/secrets/inventree/token` |
| Allowed resources | Not a vl-itree concern | Stays with the access task and its profile |

KN adds `scripts/shared/inventree.sh` (variables and `make inventree-check`, for any node),
`scripts/shared/inventree-local.sh` (preparing and granting access to a stack on this host), and
`scripts/shared/inventree-stacks.sh` (the development and test profiles and their Make targets),
`.env.example` variables, the [setup guide](../../guide/inventree-instance.md) for development and
a separate node, and the [InvenTree exchange](../current/inventree-exchange.md) current-state page.

The account step runs in the server container through `manage.py shell`. InvenTree marks that
command read-only, so its signals skipped the user profile and `update_group_roles`: the first two
attempts failed with an unknown-role error and then a missing profile. The code now clears the
`read_only` and `shell` command flags for that session and creates the profile when missing.
The user has an unusable password, so only its token authenticates. A token is issued only when the
token file is missing, and earlier `kn-exchange` tokens are revoked then.

Owner decisions after the first delivery:

- Publish the InvenTree PostgreSQL for a local database client. vl-itree gains
  `INVENTREE_DB_HOST_PORT` (empty by default) and the overlay `docker/docker-compose.db-port.yml`,
  which binds `127.0.0.1` only. Development uses 15433 and the test stack 25433. KN code still
  reads InvenTree only through its API.
- Keep the running instance as the development stack, and run an isolated test stack beside it.
  vl-itree gains `ITREE_INSTANCE`: empty keeps project `docker` and containers `inventree-*`; a
  name sets the project, network and container prefix. Compose service names stay fixed, so the
  stack's internal host names do not change. The scripts now use service names
  (`ITREE_SVC_*`) for Compose commands and container names (`ITREE_CT_*`, written to the runtime
  `.env`) for `docker exec`, `cp` and `inspect`. `COMPOSE_PROJECT_NAME` moved from a template-only
  key to a computed one. The test stack is a copy of the checkout's deployable files under
  `$DATA_DIR/inventree-test/vl-itree/` with instance `kn-inventree-test` and ports 28443, 28080
  and 25433.

These vl-itree changes, and the corrected `kn-exchange` roles, are on its branch
`vli-03-instances` and need a release. `inventree-test-service` now builds on the test stack; its
seed catalogue, candidate instance and `deploy/versions.yaml` pins remain.

`provide-inventree-instance-access` stays open for the production node. Its dependencies name the
development setup, and its execution path uses the new variables and `make inventree-check`.

## Acceptance evidence

Status: accepted on 2026-12-16.

- `make inventree-dev-prepare VL_ITREE_DIR=/mnt/lvdata/src/vl-itree`: wrote `.env.local` (mode
  600) and `inventree-volume/` (mode 755); `run-itree.sh check` passed.
- `bash run-itree.sh up`: all five containers healthy; only `127.0.0.1:18443` and
  `127.0.0.1:18080` published; image `inventree/inventree:1.7.6@sha256:f41bf1b3...7521a`.
- `make inventree-dev-access`: stored the token (mode 600, directory 700) and reported
  `InvenTree 1.7.6 (API 570) at https://localhost:18443, user kn-exchange`, view-only
  `part, part_category, purchase_order`. A rerun kept the token. CA fingerprint
  `A2:A3:60:A1:68:33:CD:DB:BE:D6:C2:BD:C9:13:A6:68:E8:C9:68:98:36:4C:44:07:28:17:06:A5:74:3D:95:DA`.
- With the token over verified TLS: `GET` 200 on companies, manufacturer parts, supplier parts,
  price breaks, parts and categories; 403 on stock and sales orders; `POST` to categories 403;
  a request without the CA is refused.
- `uv run pytest tests/scripts/test_inventree_shell.py`: 12 passed, with stubbed `docker`,
  `curl` and launcher.
- vl-itree `bash tests/test-launcher.sh` on `vli-03-instances`: 41 passed, with new cases for
  the database port on loopback, a named instance's project and container names, the default
  instance's names, and refusals of a bad instance name and a bad or colliding database port.
  `shellcheck` passed.
- After `make inventree-dev-prepare` added `INVENTREE_DB_HOST_PORT=15433` and `run-itree.sh up`,
  `inventree-db` publishes `127.0.0.1:15433`. `make inventree-test-prepare`, `inventree-test-up`
  and `inventree-test-access` started `kn-inventree-test-{db,cache,server,worker,proxy}` on
  network `kn-inventree-test_default` beside the development stack, with
  `127.0.0.1:28443`, `127.0.0.1:28080` and `127.0.0.1:25433`, and reported InvenTree 1.7.6
  (API 570) with view-only access. The test token got 401 from the development stack, and the
  development CA was refused by the test stack. A database client logged in on 15433 and 25433
  and read 118 tables in each.
- `make ci`: passed every check and 2,079 lightweight tests (261 local-only deselected).

## Handoff

The plan keeps 144 tasks and its statuses. `provide-inventree-instance-access` remains for the
production node. `inventree-test-service` was rewritten around the test stack. The vl-itree branch
`vli-03-instances` waits for the owner's merge and release; then KN pins that release.
