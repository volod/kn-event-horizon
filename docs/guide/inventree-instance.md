# InvenTree Instance Setup

KN reads InvenTree only through its REST API, over HTTPS with certificate verification, as the
view-only `kn-exchange` user with a token. The InvenTree stack itself comes from the
[vl-itree repository](https://github.com/volod/vl-itree) at the release that pins the
[target release](../design/integrations/inventree.md#target-release). Two setups use the same KN
variables:

- **Development**: a vl-itree checkout on the KN host, on loopback and non-standard ports, prepared
  and given KN access by Make targets. It is also the owner's `vl-itree` instance, recorded in
  `interchange/inventree/instances/vl-itree.yaml`.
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
| `KN_VL_ITREE_DIR` | `../vl-itree` | The vl-itree git checkout on this host, for the development, test and candidate stacks |
| `KN_INVENTREE_URL` | `https://inventree.localhost:18443` | The instance's HTTPS site URL, exactly as its certificate names it |
| `KN_INVENTREE_CA_FILE` | `$DATA_DIR/secrets/inventree/root-ca.crt` | The CA that issued the server certificate. For a certificate from a public CA, the system bundle, such as `/etc/ssl/certs/ca-certificates.crt` |
| `KN_INVENTREE_CA_SHA256` | unset | Optional SHA-256 fingerprint of the CA file, with or without colons. `make inventree-check` refuses another CA |
| `KN_INVENTREE_TOKEN_FILE` | `$DATA_DIR/secrets/inventree/token` | File holding the `kn-exchange` token, mode 600. Never put a token in `.env` |
| `KN_INVENTREE_DEV_HTTPS_PORT` | `18443` | Development only: HTTPS port on `127.0.0.1` |
| `KN_INVENTREE_DEV_HTTP_PORT` | `18080` | Development only: HTTP port on `127.0.0.1`, which redirects to HTTPS |
| `KN_INVENTREE_DEV_DB_PORT` | `15433` | Development only: the InvenTree PostgreSQL on `127.0.0.1`, for a database client |
| `KN_INVENTREE_TEST_HTTPS_PORT`, `KN_INVENTREE_TEST_HTTP_PORT`, `KN_INVENTREE_TEST_DB_PORT` | `28443`, `28080`, `25433` | The test stack's ports on `127.0.0.1` |
| `KN_INVENTREE_CANDIDATE_HTTPS_PORT`, `KN_INVENTREE_CANDIDATE_HTTP_PORT`, `KN_INVENTREE_CANDIDATE_DB_PORT` | `38443`, `38080`, `35433` | The candidate stack's ports on `127.0.0.1` |

`make inventree-check` uses the four access variables for either setup. It calls `GET /api/` and
`GET /api/user/me/roles/` with the token, prints the InvenTree and API versions, warns when they
differ from the target release, and fails unless the token has view on exactly the
`part_category`, `part`, and `purchase_order` roles, and is neither staff nor superuser. The target
version comes from the `inventree` section of `deploy/versions.yaml`. The token reaches `curl`
through a private temporary file, never on a command line.

`make inventree-check INSTANCE=<id>` also checks the
[instance profile](#instance-profile) `interchange/inventree/instances/<id>.yaml`. The profile must
be valid and name the same URL and CA as the variables, or the check stops before it sends the
token. Its resource list then decides the roles: `stock` in the list requires the `stock` and
`stock_location` view roles, and without it they are refused.

## Development instance

Prerequisites: Docker Engine with Compose v2.20 or newer, `curl`, `git`, `openssl`, and
`make bootstrap`. One command sets up the instance on any host, and is safe to run again:

```bash
make inventree-dev-setup VL_ITREE_DIR=/abs/path/to/vl-itree
```

It links the host to its vl-itree checkout, then prepares and starts the instance, gives KN access,
and prints the commands that [trust the CA](#trust-the-ca-on-this-host). The single steps are:

```bash
make inventree-dev-link VL_ITREE_DIR=/abs/path/to/vl-itree
make inventree-dev-prepare
make inventree-dev-up
make inventree-dev-access
make inventree-check INSTANCE=vl-itree
```

The checkout can be anywhere on the host. `inventree-dev-link` clones the
[vl-itree release](https://github.com/volod/vl-itree/releases/tag/v2.1.0) that
`deploy/versions.yaml` pins into the directory, or updates a checkout that is already there, and
saves the path as `KN_VL_ITREE_DIR` in KN's `.env`. Later commands need no path. Without
`VL_ITREE_DIR` the commands use the saved path, or `../vl-itree` beside the KN checkout. A path is a
setting of the host, so no tracked file holds it.

The link fetches the release tag with force, because a release can be published again under the
same tag and `git fetch --tags` then keeps the old one. It refuses a tag at another commit than the
pin, and changed files. A branch at another commit is switched away from and never moved; return to
it with `git switch`.
The vl-itree `README` and `docs/upgrade.md` describe the one-time move of a 1.x checkout.

1. `inventree-dev-prepare` writes the checkout's `.env` (mode 600) with a random database
   password, `INVENTREE_BIND_ADDR=127.0.0.1`, ports 18080 and 18443, the site URL
   `https://inventree.localhost:18443`, the internal CA, and `INVENTREE_DB_HOST_PORT=15433`. In an
   existing `.env`, for example one from vl-itree's `make init`, it adds a missing setting and
   stops on a different value, naming the line. It also runs vl-itree's `check`, which starts
   nothing. Like `inventree-dev-up`, it refuses a checkout that is at another commit than the
   pinned release or has changed release files. `inventree-dev-link` fixes the first.
2. `inventree-dev-up` runs vl-itree's `up`, which pulls the pinned images by digest, starts the
   stack, waits until every container is healthy, and collects the static files of the web UI.
   The first start creates an empty database under the checkout's `.data/`. Every container runs
   as the user who runs `make`, so the data belongs to that user; `up` refuses a volume with files
   of another owner ([From vl-itree 2.0.0](#from-vl-itree-200)). The web UI is at
   `https://inventree.localhost:18443`. `inventree-dev-down` stops it and keeps the data.
3. `inventree-dev-access` exports the internal CA root to `KN_INVENTREE_CA_FILE` and runs
   vl-itree's `verify` with it, which fails unless `GET /api/` reports the pinned version and the
   web UI bundle loads over that CA. It then creates, as the data owner, the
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
account in the web UI, follow the vl-itree `docs/kn-api-user.md`, "Admin access"; run every manual
command in the server as the data owner, `docker exec -it -u "$(id -u):$(id -g)" inventree-server
...`, because a root `docker exec` that writes files makes the next `make up` refuse the volume.
Starting over deletes the instance data; follow the vl-itree documentation. A new volume has a new
CA, so rerun `inventree-dev-access` afterwards, then replace the trusted root.

### From vl-itree 2.0.0

vl-itree 2.0.0 ran its containers as root and as the image users of PostgreSQL and Redis, and never
collected the static files, so its web UI showed INVE-E1. A volume it wrote must be handed to the
user who runs `make` once, before the first `make up` of `v2.1.0`; `up` refuses it until then and
changes nothing. With KN at the `v2.1.0` pin:

```bash
make inventree-dev-down          # still the 2.0.0 checkout
make inventree-dev-link          # moves the checkout to the pinned v2.1.0 tag
sudo chown -R "$(id -u):$(id -g)" /abs/path/to/vl-itree/.data/volume
make inventree-dev-up            # collects the static files
make inventree-dev-access        # exports the CA, runs verify, keeps a valid token
```

The path is the checkout (`KN_VL_ITREE_DIR`) with its data directory, `.data/` unless its
`ITREE_DATA_DIR` moved it. Without `sudo`,
the vl-itree `docs/upgrade.md`, "From 2.0.0 to 2.1.0", runs the same `chown` in a container of the
pinned Redis image. The owner change keeps the database, the secret key, the CA and the token. The
test and candidate stacks hold only disposable data, so start them over instead
([Test stack](#test-stack)).

### Trust the CA on this host

vl-itree's proxy generates the CA on the first start, issues the server certificate from it, and
renews that certificate. KN verifies with `KN_INVENTREE_CA_FILE` and needs nothing more. For `curl`
and other programs, add the root to the system trust store (Debian and Ubuntu):

```bash
sudo install -m 644 .data/secrets/inventree/root-ca.crt \
  /usr/local/share/ca-certificates/vl-itree-root-ca.crt
sudo update-ca-certificates
curl https://inventree.localhost:18443/api/
```

The host then trusts any certificate that this CA signs, so its key, in the checkout's
`.data/volume/caddy/`, must stay private. To undo it, delete the file and run
`sudo update-ca-certificates --fresh`. Firefox and Chrome keep their own stores: import
`root-ca.crt` as an authority in the browser's certificate settings.

An `.env` from before this name has `INVENTREE_SITE_URL=https://localhost:18443`. Change that line,
then run `make inventree-dev-setup` again. The CA and the token stay valid.

### Another development host

Git holds no InvenTree state. A new host has no images, stacks, CA, or tokens, and those of the
old host do not fit a new volume, so do not copy them. Run `make bootstrap` to bring `.venv` up to
the lock file, run `make inventree-dev-setup VL_ITREE_DIR=/abs/path/to/vl-itree`, trust the new CA
with the commands it prints, and run `make inventree-test-prepare`. `make test-inventree` starts,
seeds, and stops the test stack and confirms the result. The first start pulls four images.

`interchange/inventree/instances/vl-itree.yaml` is the same on every host: it has no path and no CA
fingerprint. To pin the CA of a host, set `KN_INVENTREE_CA_SHA256` in its `.env`.

To keep the development data, use the vl-itree backup and restore instead
(`docs/backup-restore.md` there), which also restores the secret key and the CA.

## Test stack

The test stack runs the release that `deploy/versions.yaml` pins, beside the development stack.
The checkout is the one of the development instance and needs the release tag; KN extracts the
tagged files with `git archive`, so the checkout's branch and uncommitted changes do not matter.

```bash
make inventree-test-prepare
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
   `https://inventree-test.localhost:28443`, and `INVENTREE_DB_HOST_PORT=25433`. The host name has a
   dot, so an instance profile can name the stack, and it resolves to this host without DNS. A
   stack prepared with the earlier site URL `https://localhost:28443` gets the new line; start it
   again afterwards. A rerun replaces the release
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
start the test stack over, run `make inventree-test-down`, then
`rm -rf "$DATA_DIR/inventree-test/vl-itree/.data/volume"`: from `v2.1.0` the data belongs to the
user who runs `make`. A volume written by `v2.0.0` holds files of other owners; remove it with
`sudo`, or with the same `rm -rf` in a container, for example `docker run --rm --entrypoint sh -v
"$DATA_DIR/inventree-test/vl-itree/.data:/d" postgres:17.12 -c 'rm -rf /d/volume'`. The next access
and seed replace the tokens that the new volume refuses.

## Candidate stack

For the upgrade check, a candidate release runs as instance `kn-inventree-candidate` at
`https://inventree-candidate.localhost:38443`, on ports 38443, 38080, and 35433, under
`$DATA_DIR/inventree-candidate/`. `RELEASE` is any tag, branch or commit of the checkout, and its
pins may differ from `deploy/versions.yaml`.

```bash
make inventree-candidate-prepare RELEASE=v2.1.0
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
`make ci-local` need no InvenTree. The import tests among them also need the KN database, which
`make test-inventree` starts like `make test-integration` does.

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

4. Record the [instance profile](#instance-profile) and run `make inventree-check INSTANCE=<id>`.

The development Make targets refuse a `KN_INVENTREE_URL` that names another node. Write access is
a separate owner approval, and nothing here adds write roles.

### Owner checklist

KN needs these from the owner of a separate node. Only the token is secret: hand it over through a
private channel, never in Git, `.env`, an issue, or a chat with an agent.

| Item | Where it goes |
| --- | --- |
| Instance ID, such as `vl-itree` | The profile's file name and `source_id` |
| HTTPS site URL, as `INVENTREE_SITE_URL` sets it. The host is a DNS name with a dot that resolves on the KN host, such as `inventree.lan`; a profile cannot hold an IP address or `localhost` | `KN_INVENTREE_URL`; the profile's `endpoints` and `allowed_hosts` |
| Certificate mode: `internal`, `owner`, or a public CA | Decides the next two items |
| The CA root certificate file (not secret) | `KN_INVENTREE_CA_FILE` |
| The SHA-256 fingerprint that the node printed, over another channel than the file | `KN_INVENTREE_CA_SHA256`; the profile's `ca_sha256` |
| The `kn-exchange` token, with its expiry date (365 days by default) | The file `KN_INVENTREE_TOKEN_FILE`, mode 600 |
| The resources KN may read | The profile's `resources` |
| Whether the availability read (`stock`) is allowed. The default is no | `resources`, and two more view roles on the node |

InvenTree's roles are wider than the resource list. In 1.7.6 the three view roles also let the
token read contacts, addresses, users, purchase orders, and the audit log. KN never requests those:
the profile schema has no name for them. The token itself can, so treat it as access to that data.

### Instance profile

`interchange/inventree/instances/<id>.yaml` holds the non-secret facts and the allowed resources.
Copy the [template](templates/inventree-instance.yaml), replace the example values, and remove the
resources the owner does not allow:

```bash
mkdir -p interchange/inventree/instances
cp docs/guide/templates/inventree-instance.yaml interchange/inventree/instances/<id>.yaml
uv run kn --json source validate interchange/inventree/instances/<id>.yaml
make inventree-check INSTANCE=<id>
```

The profile stays a `candidate`, so it records access and enables no import.

### Enable the import

An import reads the instance with `kn source run` and changes nothing in it
([read import](../impl/current/inventree-exchange.md#read-import)). It needs, besides the checked
profile:

1. the owner's review in `src/kn/sources/resources/microelectronics-lifecycle.yaml`: a registration of
   `microelectronics:<id>` and the decisions `investigating`, `approved`, and `enabled` with the
   profile path, and in the profile the same approver and reference, `rights` with the reviewer,
   time, licence, `permission: granted`, `export_policy: owner_private` and `retention_days`, and
   `verification` with the fixtures and a passing JUnit report of the import tests;
2. an override `{source_id: microelectronics:<id>, rank: owner_entered}` in
   `contracts/core/policies/source-ranks.yaml`, so the owner's values win;
3. `make db-upgrade`, which deploys the catalogue decision.

```bash
source scripts/shared/common.sh && kn_load_env
uv run kn source run interchange/inventree/instances/<id>.yaml
uv run kn source status interchange/inventree/instances/<id>.yaml
```

The output names what needs attention, and the report under `$DATA_DIR/exchange/<id>/` lists it by
key. `kn review list` shows the matches that wait for a person. The run keeps to the profile's
`request_budget`; the first run reads the metadata of every object, so it needs about one request
for each object besides the pages.

Check that the instance still has the reviewed API:

```bash
source scripts/shared/common.sh && kn_load_env
uv run kn inventree probe --instance <id>
```

`matched` means that the schema is the reviewed one. `schema_drift` lists what changed and exits
with 1. [API schema registry](../impl/current/inventree-exchange.md#api-schema-registry) has every
status and error.
