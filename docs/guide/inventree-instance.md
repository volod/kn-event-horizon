# InvenTree Instance Setup

KN reads InvenTree only through its REST API, over HTTPS with certificate verification, as the
view-only `kn-exchange` user with a token. The InvenTree stack itself comes from the
[vl-itree repository](https://github.com/volod/vl-itree) at the release that pins the
[target release](../design/integrations/inventree.md#target-release). Two setups use the same KN
variables:

- **Development**: a vl-itree checkout on the KN host, on loopback and non-standard ports, prepared
  and given KN access by Make targets.
- **Test stack**: the pinned vl-itree release, extracted from its tag under
  `$DATA_DIR/inventree-test/`, with its own instance name, containers, network, data, ports, CA and
  token, so it runs beside development. A **candidate stack** runs another release the same way
  for the upgrade check.
- **Separate node**: vl-itree on its own machine and endpoint. The owner deploys it and creates
  the KN account there, and KN is configured with its URL, CA and token.

## KN variables

Set these in `.env` (see `.env.example`). Relative paths resolve from the project root. The
defaults reach the development instance.

| Variable | Default | Meaning |
| --- | --- | --- |
| `KN_INVENTREE_URL` | `https://localhost:18443` | The instance's HTTPS site URL, exactly as its certificate names it |
| `KN_INVENTREE_CA_FILE` | `$DATA_DIR/secrets/inventree/root-ca.crt` | The CA that issued the server certificate. For a certificate from a public CA, the system bundle, such as `/etc/ssl/certs/ca-certificates.crt` |
| `KN_INVENTREE_CA_SHA256` | unset | Optional SHA-256 fingerprint of the CA file, with or without colons. `make inventree-check` refuses another CA |
| `KN_INVENTREE_TOKEN_FILE` | `$DATA_DIR/secrets/inventree/token` | File holding the `kn-exchange` token, mode 600. Never put a token in `.env` |
| `KN_INVENTREE_DEV_HTTPS_PORT` | `18443` | Development only: HTTPS port on `127.0.0.1` |
| `KN_INVENTREE_DEV_HTTP_PORT` | `18080` | Development only: HTTP port on `127.0.0.1`, which redirects to HTTPS |
| `KN_INVENTREE_DEV_DB_PORT` | `15433` | Development only: the InvenTree PostgreSQL on `127.0.0.1`, for a database client |
| `KN_INVENTREE_TEST_HTTPS_PORT`, `KN_INVENTREE_TEST_HTTP_PORT`, `KN_INVENTREE_TEST_DB_PORT` | `28443`, `28080`, `25433` | The test stack's ports on `127.0.0.1` |
| `KN_INVENTREE_CANDIDATE_HTTPS_PORT`, `KN_INVENTREE_CANDIDATE_HTTP_PORT`, `KN_INVENTREE_CANDIDATE_DB_PORT` | `38443`, `38080`, `35433` | The candidate stack's ports on `127.0.0.1` |

`make inventree-check` uses the first four for either setup. It calls `GET /api/` and
`GET /api/user/me/roles/` with the token, prints the InvenTree and API versions, warns when they
differ from the target release, and fails unless the token can only view, with at least the
`part_category`, `part`, and `purchase_order` roles, and is neither staff nor superuser. The target
version comes from the `inventree` section of `deploy/versions.yaml`. The token reaches `curl`
through a private temporary file, never on a command line.

## Development instance

Prerequisites: Docker Engine with Compose v2.20 or newer, `curl`, `git`, and a vl-itree 2.x
checkout. Its `README` and `docs/upgrade.md` describe the one-time move of a 1.x checkout.

```bash
make inventree-dev-prepare VL_ITREE_DIR=/abs/path/to/vl-itree
make -C /abs/path/to/vl-itree up
make inventree-dev-access VL_ITREE_DIR=/abs/path/to/vl-itree
make inventree-check
```

1. `inventree-dev-prepare` writes the checkout's `.env` (mode 600) with a random database
   password, `INVENTREE_BIND_ADDR=127.0.0.1`, ports 18080 and 18443, the site URL
   `https://localhost:18443`, the internal CA, and `INVENTREE_DB_HOST_PORT=15433`. In an existing
   `.env`, for example one from vl-itree's `make init`, it adds a missing setting and stops on a
   different value, naming the line. It also runs vl-itree's `check`, which starts nothing.
2. vl-itree's `make up` pulls the pinned images by digest and starts the stack. The first start
   creates an empty database under the checkout's `.data/`. The web UI is at
   `https://localhost:18443`.
3. `inventree-dev-access` exports the internal CA root to `KN_INVENTREE_CA_FILE`, creates the
   `kn-read` group with view-only `part_category`, `part`, and `purchase_order` roles, and the
   `kn-exchange` user in that group only. The user has no password, so only its token works. When
   `KN_INVENTREE_TOKEN_FILE` is missing, or holds a token the instance refuses, it revokes earlier
   `kn-exchange` tokens, issues one, and stores it. It then runs the check. A rerun keeps a valid
   token and resets the roles.

Ports, all on `127.0.0.1`: the proxy on 18443 and 18080, and the InvenTree PostgreSQL on 15433
for a database client (user `inventree`, database `inventree`, password `INVENTREE_DB_PASSWORD`
in the checkout's `.env`). Redis stays on the Compose network. KN's own PostgreSQL uses 15432. KN
code reads InvenTree only through the API; the database port is a convenience for people. If a
port is taken, set the development port variables before `inventree-dev-prepare`, and edit the
matching lines of an existing `.env`.

The development stack is vl-itree's default instance: Compose project `docker`, containers
`inventree-db`, `inventree-server`, and so on. No KN test command acts on it.

Tasks: to issue a new token, delete the token file and rerun `inventree-dev-access`. For an admin
account in the web UI, follow the vl-itree `docs/kn-api-user.md`, "Admin access". Starting over
deletes the instance data; follow the vl-itree documentation. A new volume has a new CA, so rerun
`inventree-dev-access` afterwards.

## Test stack

The test stack runs the release that `deploy/versions.yaml` pins, beside the development stack.
`VL_ITREE_DIR` is a git checkout that has the release tag; KN extracts the tagged files with
`git archive`, so the checkout's branch and uncommitted changes do not matter.

```bash
git -C /abs/path/to/vl-itree fetch --tags
make inventree-test-prepare VL_ITREE_DIR=/abs/path/to/vl-itree
make inventree-test-up
make inventree-test-access
make inventree-test-seed
make inventree-test-check
make inventree-test-down
```

1. `inventree-test-prepare` checks that the pinned tag names the pinned commit, extracts the
   release's `Makefile`, `make/`, `scripts/`, `docker/`, and `.env.example` to
   `$DATA_DIR/inventree-test/vl-itree/`, and refuses a release whose `docker/versions.env`
   differs from the pins or that cannot name an instance. It records the tag and commit in
   `.kn-release` and writes `.env` with a random database password,
   `ITREE_INSTANCE=kn-inventree-test`, ports 28443 and 28080, the site URL
   `https://localhost:28443`, and `INVENTREE_DB_HOST_PORT=25433`. A rerun replaces the release
   files and keeps `.env` and the data in `.data/`.
2. `inventree-test-up` and `inventree-test-down` run vl-itree's `up` and `down` there. The
   project and network are `kn-inventree-test`, the containers `kn-inventree-test-db`,
   `kn-inventree-test-server`, and so on. Down removes the containers and keeps the data.
3. `inventree-test-access` does what `inventree-dev-access` does, with the CA and token in
   `$DATA_DIR/inventree-test/secrets/`. `inventree-test-check` checks the test stack. Neither
   reads the `KN_INVENTREE_URL`, `KN_INVENTREE_CA_FILE` or `KN_INVENTREE_TOKEN_FILE` of `.env`.
4. `inventree-test-seed` creates the test-only writer `kn-seed` (group `kn-seed-write`: view,
   add and change on the three KN roles, staff because only staff may create parameter
   templates, never superuser) with its token in `secrets/seed-token`, and loads the synthetic
   catalogue `tests/fixtures/inventree/seed/catalogue.json` through the API: categories,
   companies, parts, parameter templates, manufacturer parts, supplier parts, price breaks,
   parameters, and attachment links. Each object is found by its natural key first, so a rerun
   creates nothing. It then fails unless every catalogue entry matches exactly one API object.

Every command that acts on a named stack first checks that its `.env` names that instance and
keeps the data in the stack directory, and the seed checks that the server container belongs to
that Compose project. A `DATA_DIR` inside the vl-itree checkout, or the reverse, is refused.

Each stack has its own Django secret and CA, so a token or CA of one is refused by the other. To
start the test stack over, run `make inventree-test-down`, then remove
`$DATA_DIR/inventree-test/vl-itree/.data/volume` with the rights of the container users, for
example `docker run --rm --entrypoint sh -v "$DATA_DIR/inventree-test/vl-itree/.data:/d"
postgres:17.12 -c 'rm -rf /d/volume'`. The next access and seed replace the tokens that the new
volume refuses.

## Candidate stack

For the upgrade check, a candidate release runs as instance `kn-inventree-candidate` on ports
38443, 38080, and 35433, under `$DATA_DIR/inventree-candidate/`. `RELEASE` is any tag, branch or
commit of the checkout, and its pins may differ from `deploy/versions.yaml`.

```bash
make inventree-candidate-prepare VL_ITREE_DIR=/abs/path/to/vl-itree RELEASE=v2.1.0
make inventree-candidate-up
make inventree-candidate-access
make inventree-candidate-seed
make inventree-candidate-check
make inventree-candidate-down
```

The targets work like the test stack's, with the candidate's own CA, tokens, and data.
`inventree-candidate-check` warns when the candidate reports another InvenTree or API version
than the target.

## Test runs

`make test-inventree` runs the tests marked `inventree` against the seeded test stack. A stack
that is not running is started for the run, given access, seeded, and stopped when the run
ends, also after a failure or an interrupt; its data is kept. A stack that was already running
stays up. The tests read `KN_TEST_INVENTREE_URL`, `KN_TEST_INVENTREE_CA_FILE`,
`KN_TEST_INVENTREE_TOKEN_FILE`, `KN_TEST_INVENTREE_SEED_TOKEN_FILE`, and
`KN_TEST_INVENTREE_CATALOGUE`, and skip without them, so `make ci`, `make ci-dev`, and
`make ci-local` need no InvenTree.

## Separate node

The owner runs these steps on the node, in its vl-itree checkout, following that repository's
documentation:

1. Run `make init`, then set the network and TLS settings in `.env` (`docs/network-tls.md`):
   `INVENTREE_BIND_ADDR`, an `https://` `INVENTREE_SITE_URL` whose host name resolves to the node
   on the KN host, the HTTPS port, and `INVENTREE_TLS_MODE` `internal` or `owner`. Keep the strong
   `INVENTREE_DB_PASSWORD` that `make init` wrote (`docs/secrets.md`), then `make up`.
2. In `internal` mode, `make export-ca` and note the printed SHA-256 fingerprint.
3. Create the `kn-read` group with only the View permission on `part_category`, `part`, and
   `purchase_order`, and the `kn-exchange` user in that group only, neither staff nor superuser.
   Issue its token once (`docs/kn-api-user.md`).

On the KN host:

1. Copy the CA root to the KN host over a trusted channel, and compare its fingerprint with the one
   the node printed. In `owner` mode, use the CA that issued the owner certificate.
2. Store the token in a file with mode 600 outside the repository, or under
   `$DATA_DIR/secrets/inventree/`.
3. Set `KN_INVENTREE_URL`, `KN_INVENTREE_CA_FILE`, `KN_INVENTREE_CA_SHA256`, and
   `KN_INVENTREE_TOKEN_FILE` in `.env`, then run `make inventree-check`.

The development Make targets refuse a `KN_INVENTREE_URL` that names another node. Write access is
a separate owner approval, and nothing here adds write roles.
