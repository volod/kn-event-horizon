# InvenTree Instance Setup

KN reaches InvenTree through its REST API, over HTTPS with certificate verification, as the
`kn-exchange` user with a token. KN's own stacks use a view-only token. The owner's `vl-itree`
profile is write-approved, and `make inventree-write-access` grants those roles on a local
instance. Every stack comes from
the [vl-itree repository](https://github.com/volod/vl-itree) at the release that pins the
[target release](../design/integrations/inventree.md#target-release). There are two kinds of
instance:

- **The owner's instance**: the owner's `vl-itree`, recorded in
  `interchange/inventree/instances/vl-itree.yaml`. On the development host the owner runs it from
  their own vl-itree checkout, on loopback at `https://inventree.localhost:18443`; it can also run
  on a [separate node](#separate-node). The owner deploys, upgrades and administers it and creates
  the KN account there. KN reaches it through the `KN_INVENTREE_*` variables. Writes go through
  an approved plan.
- **KN's own stacks**: disposable instances that KN runs beside the owner's, each with its own
  instance name, containers, network, data, ports, CA and token. The
  [development stack](#development-stack) `kn-inventree-dev` is for development work, the
  [test stack](#test-stack) `kn-inventree-test` for test runs, and the
  [candidate stack](#candidate-stack) `kn-inventree-candidate` for the upgrade check. Each
  extracts its release from [KN's release clone](#release-clone) under `$DATA_DIR/`.

No KN command checks out, starts, stops or upgrades the owner's checkout or instance, and KN
needs no vl-itree checkout on the host. After write approval,
`make inventree-write-access INSTANCE=<id>` grants the approved roles on a local instance.

## KN variables

Set these in `.env` (see `.env.example`). Relative paths resolve from the project root. The
defaults reach the owner's instance on this host.

| Variable | Default | Meaning |
| --- | --- | --- |
| `KN_INVENTREE_URL` | `https://inventree.localhost:18443` | The instance's HTTPS site URL, exactly as its certificate names it |
| `KN_INVENTREE_CA_FILE` | `$DATA_DIR/secrets/inventree/root-ca.crt` | The CA that issued the server certificate. For a certificate from a public CA, the system bundle, such as `/etc/ssl/certs/ca-certificates.crt` |
| `KN_INVENTREE_CA_SHA256` | unset | Optional SHA-256 fingerprint of the CA file, with or without colons. `make inventree-check` refuses another CA |
| `KN_INVENTREE_TOKEN_FILE` | `$DATA_DIR/secrets/inventree/token` | File holding the `kn-exchange` token, mode 600. Never put a token in `.env` |
| `KN_INVENTREE_DEV_HTTPS_PORT`, `KN_INVENTREE_DEV_HTTP_PORT`, `KN_INVENTREE_DEV_DB_PORT` | `48443`, `48080`, `45433` | The development stack's ports on `127.0.0.1` |
| `KN_INVENTREE_TEST_HTTPS_PORT`, `KN_INVENTREE_TEST_HTTP_PORT`, `KN_INVENTREE_TEST_DB_PORT` | `28443`, `28080`, `25433` | The test stack's ports on `127.0.0.1` |
| `KN_INVENTREE_CANDIDATE_HTTPS_PORT`, `KN_INVENTREE_CANDIDATE_HTTP_PORT`, `KN_INVENTREE_CANDIDATE_DB_PORT` | `38443`, `38080`, `35433` | The candidate stack's ports on `127.0.0.1` |

The four access variables describe one instance that KN does not run, such as the owner's. KN's
own stacks never read them: their URL, CA and token are their own, so one shell reaches the owner's
instance and every KN stack without editing `.env`.

`make inventree-check` uses the four access variables. It calls `GET /api/` and
`GET /api/user/me/roles/` with the token, prints the InvenTree and API versions, and warns when
they differ from the target release. When the URL matches one instance profile, the check uses
that profile: a write-approved profile needs add and change on `part` and `purchase_order`,
staff, view on `part_category`, and neither delete nor superuser. Any other URL without
`INSTANCE` fails unless the token has view on exactly the `part_category`, `part`, and
`purchase_order` roles, and is neither staff nor superuser. The target
version comes from the `inventree` section of `deploy/versions.yaml`. The token reaches `curl`
through a private temporary file, never on a command line.

`make inventree-check INSTANCE=<id>` also checks the
[instance profile](#instance-profile) `interchange/inventree/instances/<id>.yaml`. The profile must
be valid and name the same URL and CA as the variables, or the check stops before it sends the
token. Its resource list then decides the roles: `stock` in the list requires the `stock` and
`stock_location` view roles, and without it they are refused. With `INSTANCE=kn-inventree-dev`,
`kn-inventree-test` or `kn-inventree-candidate` the check runs on that KN stack with its own URL,
CA and token instead, like `make inventree-dev-check`.

## The owner's instance

The owner runs `vl-itree` from their checkout and follows that repository's documentation: its
`README`, `docs/upgrade.md`, and `docs/kn-api-user.md` for the `kn-exchange` account. KN needs from
it what a separate node gives: the site URL, the CA, and the `kn-exchange` token
([owner checklist](#owner-checklist)). After write approval the token needs the write roles of
[record 0115](../impl/records/0115-inventree-exchange-approve-inventree-write-exchange.md).
The first approved plan is applied with `kn inventree apply --plan <id>`
([record 0118](../impl/records/0118-inventree-exchange-vl-itree-write-acceptance.md)).
On the development host they stay at the defaults above, and the local grant applies them.
Grant and check with:

```bash
make inventree-write-access INSTANCE=vl-itree
make inventree-check INSTANCE=vl-itree
```

Earlier KN versions wrote the `.env` of this checkout, moved it to the pinned tag, started and
stopped the stack and created the account in it, with `make inventree-dev-link`,
`inventree-dev-setup` and the `KN_VL_ITREE_DIR` variable. Those commands are gone. Every
`make inventree-*` target prints a notice while `.env` still sets `KN_VL_ITREE_DIR`; delete that
line. The CA and token that KN exported then stay in `$DATA_DIR/secrets/inventree/` and stay valid,
so KN keeps its read access without an owner action. A new token, or a new CA after the owner
starts a new volume, comes from the owner as for a separate node, and replaces those files.

## Release clone

KN fetches vl-itree from the `repository` of the `inventree` section of `deploy/versions.yaml` into
its own bare clone, `$DATA_DIR/inventree-release/vl-itree.git`. It fetches every branch and every
tag with force, because a release can be published again under the same tag and a plain fetch
keeps the old one. A pinned stack accepts the release tag only at the pinned commit and refuses
it otherwise. The clone is fetched only when it lacks the pinned tag or holds it at another
commit, so the network is needed once, like the image pull. A stack extracts the release's
`Makefile`, `make/`, `scripts/`, `docker/`, and `.env.example` with `git archive`; nothing is
checked out.

## Development stack

Prerequisites: Docker Engine with Compose v2.20 or newer, `curl`, `git`, `openssl`, and
`make bootstrap`. The development stack runs the pinned release as instance `kn-inventree-dev`
under `$DATA_DIR/inventree-dev/`, at `https://inventree-dev.localhost:48443`:

```bash
make inventree-dev-prepare
make inventree-dev-up
make inventree-dev-access
make inventree-dev-seed       # optional: the synthetic catalogue of the test stack
make inventree-dev-check
make inventree-dev-down       # keeps the data
make inventree-dev-reset      # deletes the data, the CA and the tokens
```

1. `inventree-dev-prepare` extracts the pinned release from the [release clone](#release-clone)
   into `$DATA_DIR/inventree-dev/vl-itree/`, refuses a release whose `docker/versions.env` differs
   from the pins or that cannot name an instance, and records the tag and commit in `.kn-release`.
   It writes `.env` (mode 600) with a random database password, `INVENTREE_BIND_ADDR=127.0.0.1`,
   `ITREE_INSTANCE=kn-inventree-dev`, ports 48443 and 48080, the site URL
   `https://inventree-dev.localhost:48443`, the internal CA, and `INVENTREE_DB_HOST_PORT=45433`. In
   an existing `.env` it adds a missing setting and stops on a different value, naming the line.
   It runs vl-itree's `check`, which starts nothing. A rerun replaces the release files and keeps
   `.env` and the data.
2. `inventree-dev-up` runs vl-itree's `up`, which pulls the pinned images by digest, starts the
   stack, waits until every container is healthy, and collects the static files of the web UI.
   The first start creates an empty database under the stack's `.data/`. Every container runs as
   the user who runs `make`, so the data belongs to that user. The project, network and containers
   are `kn-inventree-dev`, `kn-inventree-dev-server`, and so on. `inventree-dev-down` removes the
   containers and keeps the data, so the next `up` continues with it.
3. `inventree-dev-access` exports the internal CA root to `$DATA_DIR/inventree-dev/secrets/` and
   runs vl-itree's `verify` with it, which fails unless `GET /api/` reports the pinned version and
   the web UI bundle loads over that CA. It then creates, as the data owner, the `kn-read` group
   with view-only `part_category`, `part`, and `purchase_order` roles, and the `kn-exchange` user
   in that group only. The user has no password, so only its token works. When the stack's token
   file is missing, or holds a token the instance refuses, it revokes earlier `kn-exchange` tokens,
   issues one, and stores it. It then runs `inventree-dev-check`. A rerun keeps a valid token and
   resets the roles.
4. `inventree-dev-seed` loads the [test stack](#test-stack)'s synthetic catalogue, and
   `inventree-dev-check` checks the stack against its tracked profile
   `interchange/inventree/instances/kn-inventree-dev.yaml` with the stack's CA and token.
5. `inventree-dev-reset` stops the stack and deletes its data and its `secrets/`; the release files
   and `.env` stay. The next `up` starts an empty instance with a new CA, and the next access
   issues a new token.

The profile `kn-inventree-dev.yaml` is a read-only `candidate` with the resources of the owner's
profile. `kn inventree probe` and `kn inventree schema capture` reach the stack with it, using the
stack's CA and token even when `.env` describes the owner's instance:

```bash
source scripts/shared/common.sh && kn_load_env
uv run kn inventree probe --instance kn-inventree-dev
make inventree-check INSTANCE=vl-itree
```

Ports, all on `127.0.0.1`: the proxy on 48443 and 48080, and the InvenTree PostgreSQL on 45433 for
a database client (user `inventree`, database `inventree`, password `INVENTREE_DB_PASSWORD` in the
stack's `.env`). The owner's instance keeps 18443, 18080 and 15433, and KN's own PostgreSQL uses
15432. If a port is taken, set the development port variables before `inventree-dev-prepare`, and
edit the matching lines of an existing `.env`. The tracked profile names port 48443, so on another
port `kn inventree probe` refuses the stack; `make inventree-dev-check` without the profile still
works.

For an admin account in the web UI, follow the vl-itree `docs/kn-api-user.md`, "Admin access", in
the stack's container, as the data owner: `docker exec -it -u "$(id -u):$(id -g)"
kn-inventree-dev-server invoke superuser`. A root `docker exec` that writes files makes the next
`up` refuse the volume.

### From vl-itree 2.0.0

vl-itree 2.0.0 ran its containers as root and as the image users of PostgreSQL and Redis, and never
collected the static files, so its web UI showed INVE-E1. From `v2.1.0`, `up` refuses a volume
with files of another owner. A KN stack holds only disposable data: `make inventree-<stack>-reset`
deletes such a volume, removing the files of other owners in a container of the release's pinned
PostgreSQL image, with no network, that sees only the stack directory. KN runs no `sudo`. The
owner's instance moves by the vl-itree `docs/upgrade.md`, "From 2.0.0 to 2.1.0".

### Trust the CA on this host

vl-itree's proxy generates a CA on the first start of each stack, issues the server certificate
from it, and renews that certificate. KN verifies with the stack's CA file and needs nothing more.
For `curl` and other programs, add a root to the system trust store (Debian and Ubuntu):

```bash
sudo install -m 644 .data/inventree-dev/secrets/root-ca.crt \
  /usr/local/share/ca-certificates/kn-inventree-dev-root-ca.crt
sudo update-ca-certificates
curl https://inventree-dev.localhost:48443/api/
```

The host then trusts any certificate that this CA signs, so its key, in the stack's
`.data/volume/caddy/`, must stay private. To undo it, delete the file and run
`sudo update-ca-certificates --fresh`. Firefox and Chrome keep their own stores: import
`root-ca.crt` as an authority in the browser's certificate settings. A reset creates a new CA, so
replace the trusted root afterwards.

### Another development host

Git holds no InvenTree state. A new host has no images, stacks, CA, or tokens, and those of the
old host do not fit a new volume, so do not copy them. Run `make bootstrap` to bring `.venv` up to
the lock file, then `make inventree-dev-prepare`, `make inventree-dev-up` and
`make inventree-dev-access`, and `make inventree-test-prepare`. `make test-inventree` starts,
seeds, and stops the test stack and confirms the result. The first prepare fetches the release
clone, and the first start pulls four images.

`interchange/inventree/instances/vl-itree.yaml` and `kn-inventree-dev.yaml` are the same on every
host: they have no path and no CA fingerprint. To pin the CA of the owner's instance on a host, set
`KN_INVENTREE_CA_SHA256` in its `.env`.

## Test stack

The test stack runs the pinned release as instance `kn-inventree-test` under
`$DATA_DIR/inventree-test/`, at `https://inventree-test.localhost:28443`.

```bash
make inventree-test-prepare
make inventree-test-up
make inventree-test-access
make inventree-test-seed
make inventree-test-check
make inventree-test-down
make inventree-test-reset
```

1. `inventree-test-prepare` does what `inventree-dev-prepare` does, with
   `ITREE_INSTANCE=kn-inventree-test`, ports 28443 and 28080, the site URL
   `https://inventree-test.localhost:28443`, and `INVENTREE_DB_HOST_PORT=25433`. The host name has
   a dot, so an instance profile can name the stack, and it resolves to this host without DNS. A
   stack prepared with the earlier site URL `https://localhost:28443` gets the new line; start it
   again afterwards.
2. `inventree-test-up` and `inventree-test-down` run vl-itree's `up` and `down` there. The
   project and network are `kn-inventree-test`, the containers `kn-inventree-test-db`,
   `kn-inventree-test-server`, and so on. Down removes the containers and keeps the data.
3. `inventree-test-access` does what `inventree-dev-access` does, with the CA and token in
   `$DATA_DIR/inventree-test/secrets/`. `inventree-test-check` checks the test stack.
4. `inventree-test-seed` creates the test-only writer `kn-seed` (group `kn-seed-write`: view,
   add and change on the three KN roles, staff because only staff may create parameter
   templates, never superuser) with its token in `secrets/seed-token`, and loads the synthetic
   catalogue `tests/fixtures/inventree/seed/catalogue.json` through the API: categories,
   companies, parts, parameter templates, manufacturer parts, supplier parts, price breaks,
   parameters, and attachment links. The seed resistor carries tag `KN-SEED-EVAL`, and its first
   supplier part carries tag `KN-SEED-OFFER`. Each object is found by its natural key first, so a
   rerun creates nothing. It then fails unless every catalogue entry matches exactly one API
   object and those tags are present.
5. `inventree-test-reset` starts the test stack over, like `inventree-dev-reset`.

Every command that acts on a KN stack first checks that its `.env` names that instance and keeps
the data in the stack directory, and the seed checks that the server container belongs to that
Compose project. Without the name, vl-itree would act on its default instance, the owner's.

Each stack has its own Django secret and CA, so a token or CA of one is refused by the other. After
a reset, the next access and seed replace the tokens that the new volume refuses.

## Candidate stack

For the upgrade check, a candidate release runs as instance `kn-inventree-candidate` at
`https://inventree-candidate.localhost:38443`, on ports 38443, 38080, and 35433, under
`$DATA_DIR/inventree-candidate/`. `RELEASE` is any tag, branch or commit of the manifest
repository, fetched into the release clone first, and its pins may differ from
`deploy/versions.yaml`. `VL_ITREE_SOURCE=/abs/path` takes it from a local git checkout instead,
read-only: KN reads the commit with `git archive` and changes nothing there, and refuses a
`DATA_DIR` that overlaps the checkout.

```bash
make inventree-candidate-prepare RELEASE=v2.1.0
make inventree-candidate-prepare RELEASE=my-branch VL_ITREE_SOURCE=/abs/path/to/vl-itree
make inventree-candidate-up
make inventree-candidate-access
make inventree-candidate-seed
make inventree-candidate-check
make inventree-candidate-down
make inventree-candidate-reset
```

The targets work like the test stack's, with the candidate's own CA, tokens, and data.
`inventree-candidate-check` warns when the candidate reports another InvenTree or API version
than the target. `kn inventree upgrade-check --release <tag>` runs those targets and writes the
compatibility report ([InvenTree upgrade check](inventree-upgrade.md)).

## Test runs

`make test-inventree` runs the tests marked `inventree` against the seeded test stack. A stack
that is not running is started for the run, given access, seeded, and stopped when the run
ends, also after a failure or an interrupt; its data is kept. A stack that was already running
stays up. The tests read `KN_TEST_INVENTREE_URL`, `KN_TEST_INVENTREE_CA_FILE`,
`KN_TEST_INVENTREE_TOKEN_FILE`, `KN_TEST_INVENTREE_SEED_TOKEN_FILE`, and
`KN_TEST_INVENTREE_CATALOGUE`, and skip without them, so `make ci`, `make ci-dev`, and
`make ci-local` need no InvenTree. The import tests among them also need the KN database, which
`make test-inventree` starts like `make test-integration` does.

### Release verification

During planned development use scripted API inputs and the pinned disposable development or test
instance only. The current contract is vl-itree v2.1.0, InvenTree 1.7.6 and API 570. Keep
`deploy/versions.yaml`, the reviewed profile and the full schema digest together. KN uses the API.
Never seed or reset the owner's installation. The local adapter gate requires executed schema,
permission, import, read-back, retry and recovery cases.

After planned implementation, before release, verify the real instance version, schema and
permissions read-only. Use an approved representative production subset on an isolated instance for
data-dependent checks and all writes. Compare expected ownership, bindings, prices, provenance,
visibility and repeat behavior. Record the revision, versions, digest and results without
credentials or private values. Resolve differences and rerun affected checks before approval. The
synthetic stack alone cannot certify a production installation.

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

Write access is a separate owner approval. For `vl-itree` the owner approved writes on
2026-12-19: add and change on `part` and `purchase_order`, view on `part_category`, staff,
never superuser, no delete. On a local instance,
`make inventree-write-access INSTANCE=vl-itree` grants those roles in the running server,
stores a new `kn-exchange` token, and runs the check. A remote node still needs the owner to
grant the roles and replace the token, then `make inventree-check INSTANCE=<id>` must pass.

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
| The time zone of the server, as `INVENTREE_TIMEZONE` sets it, `UTC` by default. The API does not state it | The profile's `timezone`; a wrong one shifts every time that KN stores |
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

A new profile stays a `candidate`, so it records access and enables no import. The owner's
`vl-itree.yaml` is already enabled.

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
