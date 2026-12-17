# InvenTree Exchange

The [InvenTree exchange](../../design/spec.md#inventree-exchange) capability is planned. What
exists is the [API schema registry](#api-schema-registry), which tells which InvenTree API an
instance has and whether it still matches the reviewed target, the
[adapter profile](#adapter-profile) that maps that API to the interchange contract, access to
InvenTree instances, and a test service: a local development stack from a
vl-itree checkout, a test stack that runs the pinned vl-itree release beside it, a candidate stack
for the upgrade check, a seed with a synthetic catalogue, one view-only check for any of them or a
separate node, and the profile template that records what an instance allows. The owner's
`vl-itree` instance is the local development stack, at `https://inventree.localhost:18443`. The
[InvenTree instance setup guide](../../guide/inventree-instance.md) has the steps and variables.
Records [0096](../records/0096-adhoc-inventree-dev-instance.md),
[0098](../records/0098-inventree-exchange-inventree-test-service.md),
[0101](../records/0101-inventree-exchange-provide-inventree-instance-access.md),
[0103](../records/0103-inventree-exchange-inventree-schema-registry.md), and
[0105](../records/0105-inventree-exchange-inventree-adapter-profiles.md) hold the evidence.

## Pinned counterpart

The `inventree` section of `deploy/versions.yaml` records the vl-itree release tag `v2.0.0`, its
commit, the target InvenTree `1.7.6` with API version 570, and the four image tags and digests.
`kn.interchange.inventree.release` reads it for the shell helpers, and
`tests/interchange/inventree/test_release.py` checks that it agrees with the
[target release](../../design/integrations/inventree.md#target-release) table.

## API schema registry

| Command | Effect |
| --- | --- |
| `kn inventree probe --instance <id>` | Reads `GET /api/` and the OpenAPI schema. Reports the software version, API version, schema digest, selected profile, target release, status, and what the schema allows. Stores nothing |
| `kn inventree schema capture --instance <id>` | Archives both responses in one WARC batch `inventree-schema` of the instance's source, and stores the normalized snapshot with its digest |
| `kn inventree schema diff BEFORE AFTER [--profile FILE]` | Classifies the mapped changes between two snapshots. Each is an API version, such as `570`, or a file |
| `kn inventree profile [ID]` | Checks an [adapter profile](#adapter-profile), by default that of the target release, and reports what InvenTree cannot hold. Sends no request |

The instance ID names a [profile](../../guide/inventree-instance.md#instance-profile). The host's
`KN_INVENTREE_*` variables give the CA file, its optional fingerprint, and the token file. A URL or
fingerprint that differs from the profile stops the command before any request. The connection is
HTTPS with certificate verification, follows no redirect, ignores proxy variables, and keeps the
profile's time and size limits. `GET /api/` is sent without the token. The token is sent only to the
schema endpoint of a host that answered as InvenTree.

**Snapshot.** `interchange/inventree/schemas/<api-version>/snapshot.json` holds the list, retrieve,
create, and update operations of the twelve exchanged resources and the metadata endpoint: path,
pagination, accepted authentication with OAuth2 scopes, query filters, and fields with type, format,
nullable, enum, and, for requests, required and read-only. The digest covers the API version and
these facts. It leaves out descriptions, which the server translates to the request language, and
every other endpoint, so a plugin or an order module is not drift. Field IDs are the wire names, so
a rename shows as a removal. An endpoint that moved is found again by its component name. A
snapshot whose content does not match its digest is refused.

**Review.** An [adapter profile](#adapter-profile) names the operations, fields, and filters that KN
maps, and the digest it was reviewed against. A snapshot counts as reviewed only when a profile
covers its API version and digest.

| Status | Meaning | Schema allows | Exit |
| --- | --- | --- | --- |
| `matched` (probe) | A profile covers this API version and digest. `profile` names it | read, write | 0 |
| `compatible` | The schema differs, and the mapped subset is compatible | read | 0 |
| `schema_drift` | The mapped subset needs review or is broken. The changes are listed | nothing | 1 |
| `unreviewed` (probe) | No reviewed snapshot exists to compare with | nothing | 0 |
| `captured` (capture) | First snapshot of this API version, written to the tracked directory. Its comparison with the target is in the output | | 0 |
| `unchanged` (capture) | The tracked snapshot has the same digest | | 0 |

The [drift policy](#drift-policy) makes this decision for an import and an export too.

A capture never replaces a tracked snapshot. A different digest is written to
`$DATA_DIR/inventree-schema/<run-id>/snapshot.json` and compared. To review a new one, delete the
tracked file, capture again, and update the profile. An instance is compared with the reviewed
snapshot of its own API version, or else of the target release.

Failures print `E_INVENTREE` with a reason and a hint. `configuration` comes before any request.
The others are ingestion error codes:

| Reason | When |
| --- | --- |
| `transient_network` | The host does not answer, a timeout, or HTTP 408, 500, 502, 503, or 504 |
| `permission_denied` | The certificate does not fit the host and CA, or HTTP 403 |
| `auth_failed` | The token file is missing, empty, or readable by others, or HTTP 401 |
| `rate_limited` | HTTP 429 |
| `payload_invalid` | The host is not InvenTree, a redirect, invalid JSON, or a schema that does not fit the API root |
| `budget_exhausted` | A response is larger than the profile's `max_response_bytes` |

The code is in `src/kn/interchange/inventree/`: `instance.py` (profile and host variables),
`session.py` (the two requests), `openapi.py` (normalization), `snapshots.py` and `profiles.py`
(storage, digests, comparison), `policy.py`, `capture.py`, and `command.py`. The classifier is the
[counterpart schema diff](data-interchange.md#counterpart-schema-facts).
`tests/fixtures/inventree/schema-changes.json` holds the documented InvenTree API changes and the
planted changes of the target. `openapi-570.json` there is the exchanged part of the recorded
schema, without descriptions and without the property names that the fixture check refuses.

```bash
source scripts/shared/common.sh && kn_load_env
uv run kn inventree probe --instance vl-itree
uv run kn inventree schema capture --instance vl-itree
uv run kn inventree schema diff 570 "$DATA_DIR/inventree-schema/<run-id>/snapshot.json"
uv run pytest tests/interchange/inventree tests/interchange/test_evolution_external_names.py
make test-inventree
```

## Adapter profile

`interchange/inventree/profiles/api-570.yaml` is the reviewed mapping of InvenTree 1.7.6. Its schema
is `kn.interchange.inventree.mapping`.

| Part | Content |
| --- | --- |
| `operations` | The calls, fields, and filters that limit a schema comparison. A create or update call carries the fields that KN owns, and no other |
| `resources` | Ten resources under the names that the [exchange ledger](data-interchange.md#exchange-ledger) uses: endpoint, interchange class, binding location, cursor, capabilities, and fields |
| `excluded` | `stock_item` and `stock_location`, with the reason |
| `losses` | The supply fields that InvenTree cannot hold, with the reason |

**Fields.** Every field in a list operation has an interchange field ID and an owner, or a reason
in `unmapped`. `reference` says that the value is the key of another mapped object. `values` gives
the enum values that a flag stands for. `scale` is the number of decimal places that the API stores,
which echo suppression needs: 6 for a price. `constants` are values that an import adds, such as the
customer class `account` of a price break. `declared: false` marks `available` and
`availability_updated`, which a supplier part list returns and its schema does not declare.

**Owners.** `InventreeProfile.field_owners` gives the default owner rows for `Session.own`. KN owns
a field only on the class that the resource is bound to. Records that an object also yields, which
are the availability of an offer and the link of a manufacturer part, are read only. `scope` limits
writes to templates and attachments that KN created, and to parameters of templates that KN created.
The internal part, categories, and tags have no interchange field, so KN owns nothing there.

**Cursors.** Supplier parts and parameters are listed newest first by `updated`. Everything else is
listed in full. An update cursor never shows that an object is gone, so finding deleted objects
needs a full listing of the keys.

**Binding location.** The ledger always holds the binding. Every bound resource except the price
break also has metadata for the KN ID.

**Loss report.** `kn inventree profile` derives it from the mapping, for every field of the
interchange catalog:

| Classification | Fields | Where |
| --- | --- | --- |
| `native` | 26 | A field of the resource. KN only reads three of them: the observed time of a price, and the quantity and time of an availability. `organization.role` has no place for `brand_owner` and `contract_manufacturer` |
| `parameter` | 38 | A parameter of the company, manufacturer part, or supplier part. Only single-valued fields |
| `metadata` | 20 | The metadata of the manufacturer part, parameter, or attachment |
| `not_representable` | 37 | Nowhere. The report gives the reason |

With `--json` the report has one entry for each field with its carriers, whether KN writes it, the
enum values that are lost, and the reason.

**Checks.** `profile_checks.check_profile` resolves every name in the snapshot and in the interchange
contract, and raises all problems together. The command prints the first one. It refuses, for
example, a field that the snapshot does not have, a listed field without a mapping or a reason, a
write of a field that KN does not own, a create call without a required field, a cursor that the
server cannot order by, and a supply field without a carrier or a stated loss. A new interchange
field therefore fails the check until the profile places it.

### Drift policy

`policy.authorize(comparison, direction)` returns the profile to use, or raises `DriftError` with the
code `schema_drift` and the comparison that explains it. A reviewed schema allows reads and writes.
Another schema allows reads with the nearest reviewed profile when the mapped subset is
`compatible`. `compatible_with_review`, `breaking`, and a schema without a reviewed neighbour allow
nothing. Writes also need the owner's approval, which is not part of this policy.

```bash
source scripts/shared/common.sh && kn_load_env
uv run kn inventree profile
uv run pytest tests/interchange/inventree/test_adapter_profile.py \
  tests/interchange/inventree/test_adapter_policy.py
```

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

- A schema diff sees only what the OpenAPI schema declares. On 1.7.6 a supplier part list also
  returns `available`, `availability_updated`, and `on_order`, which the schema declares only for an
  update. `make test-inventree` checks that this list has not changed. On a schema that is only
  `compatible`, a reader must treat a missing undeclared field as not stated.
- Nothing reads or writes through the adapter profile yet. The
  [read import](../plan.md#inventree-read-import) and the
  [write export](../plan.md#inventree-write-export) do.
- The ledger binds one price break for each offer and one parameter for each object, and a receipt
  does not know the 6 decimal places of a price.
  [`exchange-observation-bindings`](../plan.md#exchange-observation-bindings) removes both limits
  before the first write.
- Stock items and locations are not mapped, also when an instance profile allows `stock`: the
  interchange contract observes only the stock of supplier offers. Reopen when the contract has a
  class for the stock of a part.
- KN does not write the availability of a supplier part. It is an observation that becomes stale in
  the counterpart. Reopen when an owner asks for it.
- The schema does not say which models have metadata. The
  [verified facts](../../design/integrations/inventree.md#verified-on-the-target-release) list
  them.
- Nested objects, such as `template_detail`, are recorded as `object` without their fields. Length
  and number limits are not recorded.
- A probe or a capture does not retry. Run it again after `transient_network` or `rate_limited`.
- The test and candidate stacks use the host name `localhost`, and an instance profile needs a name
  with a dot, so the `kn inventree` commands do not reach them. The tests call the same functions.
- The InvenTree PostgreSQL is published on loopback (15433 development, 25433 test, 35433
  candidate) for people with a database client. KN code uses only the REST API.
- The three `kn-exchange` roles also let the token read contacts, addresses, users, purchase
  orders, and the audit log. InvenTree 1.7.6 has no narrower role; the resource allowlist is what
  keeps KN from requesting them.
- `make ci-local` does not start InvenTree; the `inventree` tests skip there and run through
  `make test-inventree`.
- A new volume has a new internal CA and server secret. Access and seed replace a stored token
  that the instance refuses.
