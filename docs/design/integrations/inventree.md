# InvenTree Exchange Design

This page details the [InvenTree exchange](../spec.md#inventree-exchange) capability. It builds on
[data interchange](../spec.md#data-interchange), [object identity](../spec.md#object-identity), and
the [part and supply model](../spec.md#part-and-supply-model).

## Counterparts

| Instance ID | Description | Release policy |
| --- | --- | --- |
| `vl-itree` | The owner's InvenTree deployment on the KN host, at `https://inventree.localhost:18443`, maintained in the [vl-itree repository](https://github.com/volod/vl-itree) | Released together with KN on one pinned target InvenTree release, the newest stable release at release time; currently `1.7.6` through the `vl-itree` release `v2.1.0` |

Other instances use the same profile shape, need their own owner approval, and are probed on every
session. Any instance can run a release other than the target.

## Target release

The joint target is set by the `vl-itree` release tag
[`v2.1.0`](https://github.com/volod/vl-itree/releases/tag/v2.1.0) (commit `ae70590`). Its
`docker/versions.env` is the source of the pins below. The `inventree` section of
`deploy/versions.yaml` in KN records the release tag, its commit, the target versions, and these
pins, and `tests/interchange/inventree/test_release.py` checks that this table agrees with it.
The KN test stack runs the same four images and refuses a release whose pins differ.

| Image | Tag | Digest |
| --- | --- | --- |
| `inventree/inventree` (server and worker) | `1.7.6` | `sha256:f41bf1b301a50533a07a9d83450284b19cdde0a3e586e5f8048d0122e5d7521a` |
| `postgres` | `17.12` | `sha256:b60e90042aa6b8dbecd58e224b3e36114dbf8ad754465264c2476ad58a86e45c` |
| `redis` | `7.4.12-alpine` | `sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe` |
| `caddy` | `2.11.9-alpine` | `sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0` |

The digests are multi-arch index digests. On 2026-12-16 the InvenTree `1.7.6` digest equalled the
floating `stable` tag. InvenTree `1.7.6` declares API version 570 in its `api_version.py`, as 1.7.3
did, and the probe confirms the value the instance reports. Between 1.7.3 and 1.7.6 the official
Compose recipe, `.env` template, `Caddyfile`, Django settings, and the company, part, and common
serializers are unchanged, and no database migration was added. The owner's
instance and KN's stacks run this tag. `v2.0.0` kept the images of
`v1.0.0` and changed the repository layout and commands. `v2.1.0` keeps the images of `v2.0.0`,
collects the web UI's static files on `make up`, adds `make verify`, and runs every container as
the user who runs `make`.

## The vl-itree deployment

The release `v2.1.0` adapts the official InvenTree 1.7.6 Compose recipe. Facts that affect the
exchange:

- `make` targets run `scripts/itree.sh`, which builds the runtime env
  (`ITREE_DATA_DIR/compose.env`) from `docker/defaults.env`, the untracked `.env`, and
  `docker/versions.env`, validates it, and then calls Docker Compose. `.env` cannot override the
  image pins. `INVENTREE_AUTO_UPDATE=True` stays on, so a changed pin migrates the database on the
  next start.
- Everything the stack writes is under the data directory, `ITREE_DATA_DIR` (default `.data/` in
  the checkout): the volume, the backups, the image cache, the runtime env, and the exported CA.
  Its bind mounts fail instead of creating a missing source directory.
- Every container runs as `ITREE_UID:ITREE_GID`, by default the user who runs `make`, with
  `no-new-privileges`, so the data volume belongs to that user. `make up` refuses a volume with
  files of another owner, such as one written by `v2.0.0`, and changes nothing. A command run in
  the server or worker by hand runs as that user (`docker exec -u`), or its files block the next
  start.
- `make up` waits until every container is healthy, then collects the static files of the web UI
  (`invoke static --clear`). `make verify` checks over the site URL, without a token, that
  `GET /api/` reports the pinned version and that the web UI bundle the page names loads.
- HTTPS listens on `INVENTREE_BIND_ADDR` (default `127.0.0.1`, port 8443), and plain HTTP binds
  only to `127.0.0.1` (port 8080) and redirects to HTTPS. A non-loopback bind with an `http://`
  site URL is refused. Clients must use the host name of `INVENTREE_SITE_URL`, which the
  certificate covers. `INVENTREE_DB_HOST_PORT` optionally publishes PostgreSQL on `127.0.0.1`.
- `ITREE_INSTANCE` names a second stack on the same host: the instance name becomes the Compose
  project and the container prefix. The default instance keeps project `docker` and containers
  `inventree-*`.
- Certificate mode `internal` uses Caddy's internal CA, whose root `make export-ca` exports with
  its SHA-256 fingerprint. Mode `owner` mounts an owner-supplied certificate and key.
- The launcher refuses a missing, placeholder, well-known default, or shorter than 16-character
  password, unless the loopback-only development mode (`make up-dev`) is used.
  `make rotate-db-password` changes the password of an existing database.
- `make backup` writes the database dump, a secret `keys.tar.gz` with `secret_key.txt`,
  `config.yaml`, `oidc.pem`, and the internal CA, and the assets. It fails when the secret key or
  `config.yaml` is missing.
- The `Caddyfile` is vendored from InvenTree 1.7.6, and its local changes are marked.
- The repository documents the upgrade (including the one-time move from 1.x), restore, and the
  `kn-exchange` user and token in `docs/`.
- No API user exists by default. The owner creates the `kn-exchange` user and its token.
- The `vl-itree` instance is the owner's vl-itree checkout on the KN host, on loopback with ports
  18443 and 18080 and the database on 15433. Its site URL is `https://inventree.localhost:18443`,
  its certificate comes from the internal CA, and the CA root is in the host's trust store. Names
  under `localhost` resolve to the host itself, so it needs no DNS or `/etc/hosts` entry. The owner
  runs, upgrades and administers it and creates the account there. KN reaches it with the CA
  and token in `$DATA_DIR/secrets/inventree/`. Writes need the approval of
  [record 0115](../../impl/records/0115-inventree-exchange-approve-inventree-write-exchange.md).
- KN runs its own disposable stacks from the pinned release, extracted from KN's own clone of the
  repository under `$DATA_DIR/inventree-release/`: the development stack `kn-inventree-dev` at
  `https://inventree-dev.localhost:48443`, the test stack `kn-inventree-test`, and, for the upgrade
  check, a candidate release as `kn-inventree-candidate`. Each has its own containers, network,
  data, ports, CA and token, so all run beside the owner's instance, and KN needs no vl-itree
  checkout. An instance on a separate node is supported through the same variables as the owner's,
  and its owner creates the account ([InvenTree instance setup](../../guide/inventree-instance.md)).
- KN never reads the InvenTree database directly; it uses only the REST API.

## vl-itree requirements

`vl-itree` runs on the KN host today and can move to another machine, so KN exchange requires the
following of it. The owner
applies these changes in the `vl-itree` repository. The last column shows how `v2.1.0` meets
each one.

| Requirement | Rule | In `v2.1.0` |
| --- | --- | --- |
| Pinned release | `inventree/inventree`, `postgres`, `redis`, and `caddy` are referenced by exact tag and digest. The InvenTree tag is the joint target release. The `Caddyfile` is vendored from the same InvenTree tag. | `docker/versions.env`; `docker/Caddyfile` from 1.7.6, checked against the upstream hash by the tests |
| TLS | A non-loopback listener serves HTTPS only. Plain HTTP binds to `127.0.0.1` or only redirects. The certificate is owner-supplied or from the proxy's internal CA, whose root certificate is exported for KN. Clients never disable verification. | Modes `internal` and `owner`; `make export-ca`; HTTP on loopback only |
| Bind address | Published ports bind to an address set in `.env`, `127.0.0.1` by default. A non-loopback bind with an `http://` site URL is refused. | `INVENTREE_BIND_ADDR` in `.env`; the database port only on `127.0.0.1` |
| Password guard | Secrets live in an untracked local file that the launcher never overwrites. A working instance refuses to start when a password is missing, a placeholder, a known default such as `inventree`, or shorter than 16 characters. Only an explicit loopback-only development mode skips the guard. Existing databases get a scripted password rotation. | `.env` (mode 600), checks in `scripts/itree.sh`, `make rotate-db-password`, `make up-dev` |
| Backups | The dump also holds the secret key and generated configuration files, and no secret appears in its metadata or in logs. | `keys.tar.gz` and `SHA256SUMS`; `metadata.txt` holds no secrets |
| Upgrade procedure | Offline backup, change the pinned tag, start, confirm `version` and `apiVersion` from `GET /api/`, and keep the backup until KN's checks pass. | `docs/upgrade.md` and `docs/backup-restore.md`; `make backup-before-upgrade` |
| Named instances | A second stack runs beside the first with its own project, containers, network, data, and ports, so KN tests never touch the owner's stack. | `ITREE_INSTANCE`, `INVENTREE_DB_HOST_PORT` |
| API user | A dedicated `kn-exchange` user with view-only roles: `part_category`, `part`, and `purchase_order`, plus `stock` and `stock_location` only for the optional availability read. Write roles are added only after write approval. | `docs/kn-api-user.md` creates a `kn-read` group with view on exactly `part_category`, `part`, and `purchase_order` |

## API facts the adapter relies on

These facts come from the InvenTree documentation read on 2026-11-21 (`latest`, API version 582)
and from the 1.7.3 source (API version 570), which 1.7.6 keeps. The facts that a profile uses were
[verified on the target release](#verified-on-the-target-release).

- `GET /api/` returns server information, including the software `version` and the integer
  `apiVersion`, also without a token. `GET /api/version/` returns `version.server` and
  `version.api` with commit details, and refuses the `kn-exchange` token with 403.
- The OpenAPI schema is generated with drf-spectacular and served at `GET /api/schema/`, as YAML or,
  with `Accept: application/json`, as JSON (2.4 MB). Its descriptions follow `Accept-Language`.
- Token authentication uses the header `Authorization: Token <token>`. A token is issued through
  `GET /api/user/me/token/` with basic authentication and is shown once. Basic authentication can be
  disabled on the server, and it is refused for users with MFA. OAuth2 scoped tokens are also
  available. From 1.6.0, tokens use a v2 format derived from the server secret, so a database
  restore without the matching secret invalidates tokens. A token expires within 365 days. Each
  issuance call with the same token name revokes the previous token, so KN never calls the
  issuance endpoint.
- Permissions in 1.7.6 come from roles. `part` covers parts, manufacturer parts, and supplier
  parts. `purchase_order` covers companies, manufacturer parts, supplier parts, supplier price
  breaks, and purchase orders. `part_category` covers categories. `pricing` covers only cached part
  pricing and sale and internal price breaks. Parameters, parameter templates, and attachments
  have no role of their own. Reading or writing a parameter or an attachment follows the permission
  of the model it is linked to, and only staff may create or change a parameter template
  (`IsStaffOrReadOnlyScope`; confirmed on 1.7.6 by the test service seed). From 1.7.4, reading a
  model's metadata needs only its `view` permission, so a view-only user can read metadata
  bindings.
- The three `kn-exchange` roles also cover data outside the boundary. On 1.7.6 a token with only
  them reads contacts, addresses, users, purchase orders, and `/api/audit/`, and is refused stock,
  stock locations, sales orders, and builds. The profile's resource allowlist, not the role, keeps
  KN away from them.
- The schema declares the `limit` query parameter of list endpoints as required, with offset
  pagination. The 1.7.6 server also answers without it. KN always sends it.
- `403` means permission denied. On 1.7.6 a locked part refuses a change of its parameters with
  `400` (`Cannot modify parameters of a locked part`), and `409` is answered only by the SCIM
  endpoints. KN reports `409` as `permission_denied` for a locked object. A write that is refused with
  `400` leaves out its object, and the apply continues. API throttling, `429` with `Retry-After`, maps
  to the `rate_limited` error code.
- A company that a create call leaves without roles is a supplier (`is_supplier` defaults to
  true), so KN states every role flag it owns when it creates a company.
- A manufacturer part needs a company with `is_manufacturer`, and a supplier part one with
  `is_supplier`. Otherwise a create, or an update that names the company, answers 400 with
  `object does not exist`. A part keeps its company when the flag is removed later.
- Parameters are generic: a parameter has `template`, `model_type`, `model_id`, `data`, and
  `data_numeric`. A template has `name`, `units`, `description`, `model_type`, `checkbox`, `choices`,
  `selectionlist`, `enabled`, and `unique`.
- Several resources expose an `updated` field (supplier parts, price breaks, parameters, stock
  items). Only stock items can be filtered by it (`updated_after`, `updated_before`). Supplier parts
  and parameters can be ordered by it, so a profile can read them newest first up to the last
  seen time. Price breaks can do neither. Every other resource is listed in full and compared by
  record hash.
- Creating a manufacturer part or a supplier part requires `part`, an existing InvenTree part.
  Creating a company requires `name` and `currency`.
- `/api/audit/` is a read-only audit log. It can supply an optional change feed.

## Resource mapping

The target-release profile, `interchange/inventree/profiles/api-570.yaml`, records the confirmed
endpoints and maps every field that KN reads to an interchange field ID, or gives the reason why not
([adapter profile](../../impl/current/inventree-exchange.md#adapter-profile)). A field without an
interchange field ID stays with the counterpart.

| InvenTree resource | Endpoint | KN class and fields | Default owner | Notes |
| --- | --- | --- | --- | --- |
| Company | `/api/company/` | Organization with roles from `is_manufacturer`, `is_supplier`, and `is_customer`; name, website, `tax_id` | `kn` for manufacturer and supplier facts; `counterpart` for `is_customer`, `is_internal`, currency, description, and link, which have no interchange field | Customer companies are read only as roles, and they are never exported. KN sets the currency once, because a create call needs it |
| Contact, Address | `/api/company/contact/`, `/api/company/address/` | Not exchanged, apart from a company's country | - | Personal data is excluded |
| ManufacturerPart | `/api/company/part/manufacturer/` | Manufacturer part: legal manufacturer and `MPN`, description; link as a document reference | `kn`, except the link (`counterpart`) | Identity key; `barcode_hash` is read-only. KN adds its documents as attachments. Single-valued compliance, lifecycle, physical, and trade fields go to parameters |
| SupplierPart | `/api/company/part/` | Supplier offer: supplier, `SKU`, packaging, `pack_quantity`, availability, `primary`, link | `kn`, except `primary` and availability (`counterpart`) | `primary` marks the owner's preferred supplier. Availability is an observation that becomes stale, so KN reads it and does not write it. InvenTree has no orderable variant: the offer names the manufacturer part of its variant |
| SupplierPriceBreak | `/api/company/price-break/` | Price observation: quantity, price, currency, observed time | `kn`, except the observed time, which the server sets | Read with customer class `account`, because it is the price that the owner gets. Allowlisted as `supplier_price_break`; exported only when the source licence permits redistribution; needs the `purchase_order` role, not `pricing` |
| ParameterTemplate, Parameter | Generic parameter resources | Attribute-dictionary field ID, unit, value, and qualifier, for parts, manufacturer parts, supplier parts, and companies | `kn` for templates KN creates; `counterpart` otherwise | Units must match the attribute dictionary or the value is reported. The qualifier, conditions, and limits go to the parameter's metadata. The conversion rule is a stated loss, because KN derives it from the units. A template name is unique without case, and an object has one parameter of a template, so a plan blocks each reading without a place |
| PartCategory | `/api/part/category/` | Concept in a KN classification scheme through an analyst crosswalk | `counterpart` | Category creation is off by default |
| Part | `/api/part/` | The owner's internal part, bound to a product model or manufacturer part; `IPN`, name, units, revision, `active`, `consumable` | `counterpart` | Part creation is off by default |
| Attachment | `/api/attachment/` | Document reference by link and hash | `kn` for links KN adds | The hash and the other document facts go to the attachment's metadata. Files are uploaded only when the licence permits |
| Tag | `/api/tag/` and `tags` fields | Tag concept | `counterpart` | List filter `tag_name` |
| StockItem, StockLocation | `/api/stock/`, `/api/stock/location/` | Optional read-only aggregate availability per part; not mapped in `api-570` | `counterpart` | The interchange contract observes only the stock of supplier offers. Never written; serials, owners, and customers are excluded |
| Orders, builds, users, notes | Various | Not exchanged | - | Outside the boundary |

The binding location is the model's plugin metadata under a `kn` key, `{"kn": {"kn_id": ...,
"binding_version": ...}}`, when the target release exposes metadata for that model, which 1.7.6 does
for every model that KN writes except the supplier price break. In every case the exchange ledger
holds the binding. The key proves nothing without the ledger binding of exactly that object: an
object whose metadata names a KN ID that the ledger binds to another object is reported as a copy,
also an internal part without a manufacturer part. On 1.7.6 the duplicate action of the web UI and
the API copies parameters and notes but not metadata, so such a copy arrives through a data import
or a plugin. A duplicated manufacturer part has the same natural key and is a conflict for that
reason; a duplicated internal part has no manufacturer part and is not imported. A metadata
`PATCH` merges the keys it sends into the stored metadata; KN never removes a key.

An import identifies objects by their natural keys, which make two records one object by
definition: the legal manufacturer and the exact MPN of a manufacturer part, the supplier and the
SKU of a supplier part, and the URI of a document. InvenTree has no orderable variant, so KN reads
the variant of a supplier part as its manufacturer part in the stated packaging. A company that
neither makes nor sells a listed part is a customer of the owner and is never imported. An internal
part stands for its one manufacturer part; with none or several, it binds to nothing. The
[read import](../../impl/current/inventree-exchange.md#read-import) has the rules.

Values the owner entered in InvenTree carry the `owner_entered` source rank, the highest in the
[update policy](../spec.md#update-policy). They win over manufacturer and distributor data and are
flagged `owner_override` where they differ from first-party values. Values that KN wrote to
InvenTree come back as echoes, not as owner entries, through the exchange ledger. For
counterpart-owned fields, InvenTree is the only source.

## Diff-classifier fixtures

No profile supports releases before the target. These documented InvenTree API changes are the kinds
of change a future release can bring, so each one is a schema-diff fixture for the classifier in
`tests/fixtures/inventree/schema-changes.json`, except the token format, which no schema describes.
API numbers come from the server's `api_version.py` history. Every entry except API 579 is part of
the 1.7.6 target (API 570). API 579 comes after it, so it is the first known change that the next
upgrade check meets. InvenTree 1.7.7, released on 2026-12-17, still has API 570 and the reviewed
schema digest. Its [upgrade check](../../impl/current/inventree-exchange.md#upgrade-check) passed on
2026-12-19.

| Version | Change | Expected class |
| --- | --- | --- |
| Release 1.2.0 | Part parameter models removed; generic Parameter and ParameterTemplate added | `breaking` for mapped parameter fields |
| API 456 | `default_supplier` removed from Part; `primary` added to SupplierPart | `breaking` (removal) and `compatible` (addition) |
| API 534 | List filter `tags` renamed `tag_name` | `breaking` (filter rename) |
| API 556 | `is_internal` added to Company | `compatible` |
| API 562 | Pricing endpoints moved under `/api/pricing/`; legacy paths return `308`; pricing fields need a role | `breaking` (endpoint move) |
| API 579 | `barcode_hash` became read-only on ManufacturerPart | `breaking` when the field is written |
| Release 1.6.0 | Token v2 format | Authentication change reported by the upgrade check |

## Verified on the target release

Checked on 2026-12-17 on the KN test stack with the view-only `kn-exchange` token. `make
test-inventree` repeats the checks of the version, image, digest, metadata, and undeclared fields.

| Item | Result on 1.7.6 |
| --- | --- |
| Version and image | `GET /api/` reports version `1.7.6` and API version 570. The server container runs the pinned tag and digest |
| Schema download | `GET /api/schema/` answers 200 with and without a token, and 401 with an invalid token. The test stack and `vl-itree` give the same normalized digest |
| Metadata | `GET /api/metadata/{model}/{id}/` answers 200 for `company`, `manufacturerpart`, `supplierpart`, `parametertemplate`, `parameter`, `partcategory`, `part`, and `attachment`. `supplierpricebreak` answers 500 because the model has no metadata, so its binding is only in the ledger. `tag` is not a metadata model |
| `updated` | Supplier parts, price breaks, parameters, and stock items have the field. See [the API facts](#api-facts-the-adapter-relies-on) for filters and ordering |
| Update cursors | The server orders supplier parts and parameters by `updated`, newest first |
| Undeclared fields | A supplier part list returns `available`, `availability_updated`, and `on_order`. The schema declares them only for an update, where `available` is writable |
| Tags | `tags` is in no list or retrieve by default. The part and supplier part lists and retrieves return it with `tags=true`. The schema declares that parameter for part lists and retrieves, and not for supplier parts |
| Read roles | The three view roles read the ten resources of the `vl-itree` profile. Stock and stock locations answer 403. The schema names the roles of each call as OAuth2 scopes |
| MFA | `GET /api/settings/global/LOGIN_ENFORCE_MFA/` is readable with the token and is `false` on the test stack |
| Locked part | Checked on 2026-12-19 with the seed writer: a `PATCH` of a locked part's parameter answers `400`; the part itself stays editable. No mapped endpoint answers `409` |
| Duplicate | `POST /api/part/` with `duplicate` copies parameters and notes. The copy's metadata is empty |
| Metadata update | `PATCH /api/metadata/{model}/{id}/` merges its keys into the stored metadata; `PUT` replaces it |
| Company defaults | A company created with a name and a currency is a supplier (`is_supplier` true) |
| Personal fields | Company lists return `contact`, `email` and `phone`; parameter lists `updated_by` and `updated_by_detail`; attachment lists `upload_user` and `user_detail`. `updated_by_detail=false` drops the parameter's user detail, but the schema does not declare that option; `user_detail=false` changes nothing for attachments |

The owner approved write exchange on 2026-12-19
([record 0115](../../impl/records/0115-inventree-exchange-approve-inventree-write-exchange.md)).
The `vl-itree` export profile creates parts and does not create categories. The fewest roles are
view on `part_category`, `part`, and `purchase_order`, plus add and change on `part` and
`purchase_order`. `kn-exchange` is staff so KN can create parameter templates, and is not
superuser. Delete is unused. `make inventree-write-access INSTANCE=vl-itree` grants those
roles on the local instance and stores a new token.

`LOGIN_ENFORCE_MFA` on `vl-itree` is `false`. Its URL, certificate mode, and CA fingerprint are in
[record 0101](../../impl/records/0101-inventree-exchange-provide-inventree-instance-access.md).
