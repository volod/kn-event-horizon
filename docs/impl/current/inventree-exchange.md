# InvenTree Exchange

The [API schema registry](#api-schema-registry) checks an instance against the reviewed API. The
[adapter profile](#adapter-profile) maps its fields to the interchange contract.
[Read import](#read-import) brings catalogue data, categories and tags into KN through
`kn source run`. [Write export](#write-export) sends an approved plan back to the instance.

The [instance guide](../../guide/inventree-instance.md) separates the owner's enabled `vl-itree`
instance from KN's disposable development, test and candidate stacks. The
[upgrade guide](../../guide/inventree-upgrade.md) describes how to test a candidate release before
promotion.

## Pinned counterpart

The `inventree` section of `deploy/versions.yaml` records the vl-itree release tag `v2.1.0`, its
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

**Displayed digest.** The human lines of `kn inventree probe`, `kn inventree schema capture` and
`kn inventree upgrade-check` show the first 12 hexadecimal characters of the schema digest, enough
to compare two snapshots by eye. `--json` output, the stored snapshot and the upgrade report keep
the full 64-character digest. A profile's `schema_digest` takes the full value from `--json` or the
snapshot; a displayed prefix there is refused with `E_CONTRACT` at `$/schema_digest`, and no
command resolves a prefix. `tests/i18n/test_digest_display.py` holds the regressions
([record 0129](../records/0129-data-contracts-digest-display-policy.md)).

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
| `permission_denied` | The certificate does not fit the host and CA, HTTP 403, or HTTP 409 (a locked object) |
| `auth_failed` | The token file is missing, empty, or readable by others, or HTTP 401 |
| `rate_limited` | HTTP 429 |
| `payload_invalid` | The host is not InvenTree, a redirect, invalid JSON, a schema that does not fit the API root, or HTTP 400. An apply continues after a [refused object](#refused-objects) |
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
| `losses` | The supply fields that InvenTree cannot hold, with the reason. `partial: true` marks a field that has a carrier and is not always sent |

**Fields.** Every field in a list operation has an interchange field ID and an owner, a reason
in `unmapped`, or a `semantic` read. `reference` says that the value is the key of another mapped
object. `values` gives the enum values that a flag stands for. `scale` is the number of decimal
places that the API stores, which echo suppression needs: 6 for a price. `constants` are values
that an import adds, such as the customer class `account` of a price break. `declared: false`
marks `available` and `availability_updated`, which a supplier part list returns and its schema
does not declare. `semantic` names native fields that an import reads as concepts or entity tags,
such as a part's `category` and `tags`. `query` adds list and lookup parameters, such as
`tags=true`. A semantic field that the list schema does not declare, such as part or supplier-part
`tags`, is read without being a listed field.

**Owners.** `InventreeProfile.field_owners` gives the default owner rows for `Session.own`. KN owns
a field only on the class that the resource is bound to. Records that an object also yields, which
are the availability of an offer and the link of a manufacturer part, are read only. `scope` limits
writes to templates and attachments that KN created, and to parameters of templates that KN created.
The internal part, categories, and tags have no interchange field, so KN owns nothing there.
Categories and tags are semantic reads.

**Cursors.** Supplier parts and parameters are listed newest first by `updated`. Everything else is
listed in full. An update cursor never shows that an object is gone, so finding deleted objects
needs a full listing of the keys.

**Binding location.** The ledger always holds the binding. Every bound resource except the price
break also has metadata for the KN ID.

**Loss report.** `kn inventree profile` derives it from the mapping, for every field of the
interchange catalog:

| Classification | Fields | Where |
| --- | --- | --- |
| `native` | 26 | A field of the resource. KN only reads three of them: the observed time of a price, and the quantity and time of an availability. The organization roles have no place for `brand_owner`, `contract_manufacturer`, `finance_company` and `publisher` |
| `parameter` | 38 | A parameter of the company, manufacturer part, or supplier part. Only single-valued fields |
| `metadata` | 19 | The metadata of the manufacturer part, parameter, or attachment |
| `not_representable` | 38 | Nowhere. The report gives the reason |

`parameter.native_name` is native and has a reason too: a template has one name. When
`parameter.field_id` is known, it is that name and the native name is not sent. The command lists it
as `held in part`, and each plan has the reason in its `losses`.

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

## Read import

An enabled instance profile is an `adapter_api` source. `kn source run` reads the instance and
loads what it says as claims about KN objects; `kn source replay --archive-run-id` and
`kn db rebuild` load the archived import again without a network. A source run never writes to the
instance. Writes go through the [write export](#write-export).

```bash
source scripts/shared/common.sh && kn_load_env
uv run kn source run interchange/inventree/instances/<id>.yaml
uv run kn --json source replay interchange/inventree/instances/<id>.yaml --archive-run-id <run-id>
```

**Admission.** Before any request the run requires the deployed `enabled` catalogue decision, an
`owner_entered` override for the source in `contracts/core/policies/source-ranks.yaml`, the host's
`KN_INVENTREE_*` variables that describe the profile's URL and CA, and an exchange ledger whose field
owners agree with the profile. The profile itself must:

| Block | Rule |
| --- | --- |
| `identity.source_id` | `<domain>:<instance-id>`; the instance ID is also the counterpart ID: lowercase, starting with a letter |
| `parse` | `entry_point: kn.domains.microelectronics.inventree:parse`; `schema_fingerprint` is the `schema_digest` of a tracked adapter profile, which the check of `kn inventree profile` must pass |
| `mapping` | `record_key: [pk]` and `fields: []`: the adapter profile maps the fields |
| `cursor` | `snapshot_hash`, or `updated_since` with `field: updated` and `overlap_seconds` |
| `access.adapter` | `timezone`: the IANA time zone of the InvenTree server (`INVENTREE_TIMEZONE`, `UTC` by default). InvenTree states its times in this zone and never names it. A missing or unknown zone is refused |
| `access` | `offset` pagination with `limit`, no conditional requests, `redirect_policy: deny`, and at least one allowlisted resource that the adapter profile maps |
| `rights`, `raw` | export policy `owner_private` (the default for `adapter_api`), WARC captures |
| `quality.batch_stop` | without `quarantine_limit`: objects that wait for a person never stop a run |
| `exchange.field_ownership` | `{resource, field_id, owner}` with owner `kn` or `counterpart`, a change of the adapter profile's default owner for a field that it maps on that resource |

Failures before a request report `E_SOURCE_CONFIG` with rule `instanceProfile`, `sourceRank`,
`instanceAccess`, `ownership`, `catalogueState` or `lifecycleApproval`, and leave no attempt.

**Reading.** A run captures the schema as `kn inventree schema capture` does. The
[drift policy](#drift-policy) must allow reading, with the adapter profile that the instance profile
names. Then it lists each allowlisted resource that the adapter profile maps, in the profile's
order, with `limit` and `offset`, and with the resource's `query` when the profile names one. Part
and supplier-part lists and lookups send `tags=true`, because InvenTree 1.7.6 omits `tags` unless
that parameter is set. Each page of a full listing after the first starts with the last object of
the page before it. When another object stands there, a deletion moved the list, and the resource is
listed again. It is accepted when every page also reports the same count and the pages hold that
many different objects. After three passes that do not fit, the run fails with `integrity_lost`. A
plan reads its lists in the same way (`kn.interchange.inventree.paging`). With `updated_since`,
supplier parts and parameters are listed newest first and the listing stops after the page that
reaches the last `updated` time KN tracked for that resource, less the overlap. A page with a lower
count than the page before it starts the listing again. The overlap has to be longer than a full
listing takes, because an object that changes after its page was read is only shown by the next
cursor run. A resource that KN never read is listed in full. So is one with an object that the last
import left out and that can load without an edit, such as after a review: a cursor would never show
it again. So is one with an object whose captures were all
[withdrawn](ingestion-engine.md#the-same-content-again), once. What the complete listing does not
show is gone, and `$DATA_DIR/exchange/<instance>/ended-searches.json` names the captures that stated
it last. Only a run that ended writes the file. Without it each such resource is listed in full once
more.

The name and the unit of a parameter are in its template, and InvenTree does not change the time of a
parameter when its template changes. Templates are always listed in full. When one of them differs from
what the last loaded import read, the run lists the parameters in full as well, so the change costs one
full list. A run that fails leaves this to the next one.

**Times.** InvenTree states a time to the minute without an offset. The import reads it in
`access.adapter.timezone` and stores UTC. When a clock change repeats an hour, a time in that hour has
two meanings. It is the earlier one when KN got the answer before the later one. Otherwise it is
unclear: the field is reported as `time_unclear` and left out, the record has no event time, and an
update cursor does not stop at it. A local time that the clock change skips is no time.

For every listed company, manufacturer part, supplier part, internal part and attachment without an
active binding, the run reads `GET /api/metadata/<model>/<pk>/`. For every active binding of a
resource whose listing was complete and that lacks its object, it reads the object itself. Only a
404 there marks the binding `counterpart_missing`.

**Metadata of bound objects.** KN keeps some fields of a manufacturer part and of an attachment, such
as `part.description_long`, and the details of a parameter, such as `parameter.qualifier`, in the
metadata of the object, which no list returns. Of the parameters, only those with a detail that KN
wrote take part. When an update cursor left such a parameter out of the list, the run also reads the
parameter itself, which says what it describes, and this second request counts too. Each run reads the
metadata of the next bound objects in a fixed order, at most one tenth of
`request_budget.max_requests` and only while the budget has requests left, but always one. It
continues after the last object of the run before and starts again after the last object. An owner's
edit is therefore imported after at most `metadata_reads.runs` runs, which the JSON output states with
the number of `objects` and those `read`. With 500 requests a run reads 50 objects, so 1000 bound
objects take 20 runs. The position is `$DATA_DIR/exchange/<instance>/metadata-position.json`. It moves
only when a run ends, and without the file the turn starts again.

No other endpoint is requested: contacts,
addresses, users, orders, builds, notes and stock are never asked for.

Requests count against `request_budget.max_requests` and `rate_limit` in
`ingestion.source_http_requests`. HTTP 408, 429 and 5xx are retried four times with backoff, also
after `Retry-After`; a pause of more than two minutes ends the run with `rate_limited`. Every other
failure ends the run with its ingestion error code and a `hint`, and loads nothing. An answer that
repeats the token is refused with `payload_invalid`.

**Archive.** The responses go to batches `inventree-part-<attempt>-<nnnn>` of 256 captures, keyed
`page.<resource>.<nnnn>`, `metadata.<resource>.<pk>` for an object without a binding,
`turn.<resource>.<pk>` for the metadata of a bound one and `lookup.<resource>.<pk>`, with access
`owner_private`. The last batch, `inventree-import`, holds one manifest with the instance profile,
the adapter profile, the server facts and the names of the parts. Its commit is what makes the
import exist; a run that fails earlier leaves only unreferenced parts. A load reads only this
archive. A replay of an import requires the profile and code digests that archived it.

**Identity.** The source record of an object is the source ID with the key `<resource>:<pk>`, the
specification's `inventree:<instance>:<model>:<pk>`. Objects are matched in dependency order, each
through the identity resolver, so every decision is a match record in the identity journal:

1. an active ledger binding links the source record `<resource>:<pk>` to its KN ID;
2. a linked source record keeps its link;
3. a natural key, registered as an authoritative identifier of the object that already has it in
   its current readings: legal manufacturer plus `mpn-v1` MPN for a manufacturer part, supplier plus
   SKU for a supplier part, part plus casefolded packaging for a variant, and the URI for a
   document;
4. a scored match with the class's match profile, which goes to review while profiles are
   uncalibrated.

A company that neither makes nor sells a listed part is the owner's customer and is never imported.
An internal part stands for its one manufacturer part. With no manufacturer part, or several of
different KN objects, it is left out, and so are its parameters and attachments. InvenTree has no
orderable variant, so the variant of a supplier part is the manufacturer part in that packaging,
`manufacturer_part:<pk>/variant:<packaging>`. A manufacturer part's link is a product page,
`manufacturer_part:<pk>/link`. A changed MPN, SKU or domain on a linked record is identity drift:
the object waits for review. A match that waits for a person is asked once; it is asked again when
its attributes or candidates change. The object and everything that belongs to it stay out of the
import until the review links it.

The record of a retired object without a binding, such as a product page, is left out as
`object_retired`, and that of a bound one as `binding_conflict`. Both load again after the restoration.
A part whose class ended in KN loads with the next import that reads a change of it. The object gets
the class again, and its bindings open.

An object whose metadata names a KN ID under the `kn` key, without an active binding of that object,
is a copy, such as one that a data import made with its metadata; an internal part is one also when
it has no manufacturer part. It is left out. InvenTree 1.7.6 duplicates an object without its
metadata, so a duplicate is found by its natural key instead. When the KN ID is bound, the ledger
gets a `closed` binding of the copy and an open `duplicate_binding` conflict with reason
`metadata_without_binding`. A second object that resolves to a bound KN ID is the same: a closed
binding and a conflict with reason `same_object`, except for attachments, where two links to one
document are normal. When the first object is gone, the second one takes its binding over.

**Claims.** Each object is one tracked record. A price break, a parameter and the availability of a
supplier part are records of their own, whose parent is the object they describe. Evidence class is
`primary`, assertion type `declared`, rights `owner_private`, and the rank comes from the rank
table, so owner values win over manufacturer values and are flagged `owner_override`. Prices carry
the conditions `price.quantity`, `price.currency` and `price.customer_class`, the availability
`stock.kind`, and a parameter `parameter` with its template name. A parameter whose template name
is a field ID that the adapter profile keeps as a parameter of its object, such as
`compliance.rohs_status`, is a claim of that field. A template name that is an attribute-dictionary
ID gives `parameter.field_id` when its unit is admitted, and `unit_mismatch` otherwise. An
availability without `availability_updated` is not a reading. A value that does not fit its field
is reported as `value_invalid` and left out; the other fields of the object stay.

The fields in the metadata of an object are one record, `<resource>:<pk>/metadata`, whose parent is
the object. A field that KN wrote or the owner stated before, and that the metadata lacks now, is
empty. `exchange.unread_metadata` names each field there that has no usable value. The details of a
parameter are about the object that it describes, with the condition `parameter` of its value, so an
owner's qualifier and value are one observation. The numbers inside `parameter.conditions` compare by
value, and one that a float cannot hold exactly is kept as text.

A value that reads back as KN's last write for that field, from the ledger writes recorded by the
time of the import, is an echo and gives no claim. The last write of an apply that stopped may be in
place or not, so the value of the write before it is an echo too. A value that the owner set back to
KN's value after a claim of their own is a claim. The same rule holds for a field that KN wrote as a
parameter of its object, such as `compliance.rohs_status`.

A price break or a parameter that KN wrote is the exception, because it is one reading (`edits.py`).
Each import decides for all of it. It is KN's while every part reads back as KN's last write and it
stands where KN put it, and the owner's as soon as one part differs or the owner moves it:

| The owner edits | What KN gets |
| --- | --- |
| The price, quantity or currency of a price break | The price under its new conditions |
| The value of a parameter | The value, name and unit at once, and the details in their turn |
| The name or the unit, which are in the template | The same, for each parameter of that template |
| The supplier part of a price break, the object of a parameter, or its template | The whole reading for the new object or under the new name, with the details in their turn. Nothing stays at the old place |
| A detail: changes it, adds one or removes one | In its turn, the value, name and unit with every detail that is left |
| A detail or a quantity to something that KN cannot read, such as the quantity 2.5 | The report names it. A parameter is a claim without that detail, and a price is left out |
| Every part back to KN's | The reading ends: each field that it stated is emptied. Only KN's own reading is left |

An import without the turn of a parameter takes what the last turn found from the identity journal: the
value is a claim since before that turn, so an edit was there. After a value is set back, the whole limit
therefore stays a claim until the turn shows that its details are KN's. An empty value takes no detail
with it.

**Moved observations.** `places.py` compares the object of a price break or a parameter with the binding
that KN had at the time of the import, and the template with the `template_key` that the apply recorded
there. A merge or a split that gave another KN ID to the object moves nothing, and neither does an
identity change that gave the InvenTree object to another KN object. Only changes before the import
count, so a rebuild decides the same.

The claims of an observation follow it, also when its owner entered it. A claim names the
[record that it describes](object-identity.md#partial-update-tracking), so the same value at another
object is a new claim that ends the old one. Three cases end the claims at the old place without new
ones:

- The new object is not one that KN exchanges, or waits for a review. The report names it.
- The price at the new place cannot be read. The report names it too.
- The details of a parameter that moved between two turns. They return in the next turn.

A parameter that comes back to its place between two turns ends at once. When its owner also edited a
detail, the whole reading returns in its turn.

A field that a reading no longer has ends with it, such as the unit after the owner cleared it in the
template. A field of an object that KN wrote as a parameter follows the parameter too. Moved back, it
stays a claim, as any field does that the owner set back.

**Ledger.** After the load, the import appends in one batch: the field owners, a binding for every
matched object, `counterpart_missing` bindings with their conflicts, and the duplicates. Those
bindings are objects, so `series` is empty. Price breaks, parameters and templates are not bound
here. A binding that comes back gets the next binding version and resolves the open conflicts of
its key. The batch is refused whole when the ledger would not replay with it.

**Outcome.** `success` loads everything; `partial` leaves objects or fields out that need attention;
`not_modified` is an import that says nothing new after a successful one. An import says nothing new
when the records that KN reads and KN writes are the same as those of the last loaded one, when no
bound object is missing, and when a trial without a write gives the content that each record had and
the same objects that wait for the same reasons. After a `partial` import such a run is `partial`
again, loads nothing, adds nothing to the journals, and returns the report of that import. A decided
review changes the trial, so the next run loads the object. With an update cursor, the records that
the listing leaves out count as unchanged; the report keeps their digests. The checkpoint is
`snapshot_hash` over the listed content. JSON output adds `exchange` (bindings, echoes, loaded and
skipped counts, missing and duplicate keys) and `report`, the path of
`$DATA_DIR/exchange/<instance>/<run-id>/report.json`. The report lists every skipped object and
unread value by key and reason, the listing counts, which listings were complete, the allowlisted
resources that are not mapped, and every native field that KN does not read with its reason. An
empty listing still names the adapter profile's unmapped fields, so the report stays complete when
the instance holds no objects. Its presence also tells a replay that the import reached its end.

**Replay and rebuild.** A rebuild replays each `inventree-import` manifest in capture order with the
profiles it holds. A replay of an import that ended loads exactly the records it loaded, asks the
recorded questions again, and appends nothing to the identity journal or the ledger. An import that
was not loaded is not loaded by a rebuild either, also while a binding waits for one. An import with
an unchanged snapshot that ran only because a binding waited is repeated too, because the journal
names its captures. A withdrawn page leaves only its own objects out; the others resolve their
references through the recorded links. An import whose load was interrupted keeps its attempt open,
and the next run completes it from the archive.

**Categories and tags.** After the claims load, the import writes the instance's part categories
as concepts of a `native`, `unverified` scheme, with their parents, and the instance's tags as
concepts of a second native scheme. Concept codes are the InvenTree primary keys, so every run of
the same instance writes the same identifiers. Namespace codes replace hyphens in the instance ID
with underscores. A repeated category name uses the path string, and a repeated tag name uses the
slug, so preferred labels stay unique in the scheme. A category or tag that a later listing lacks
stays as a deprecated concept.

Tags of an imported internal part become entity tags of the manufacturer part it stands for.
Tags of a supplier part become entity tags of that offer. Both use method `InvenTree tag` and
verification `unreviewed`. A tag names its source record and follows it through a merge or a split. An
object that an import read and could not place, such as the second of two merged ones, keeps its tags
until it is settled. A withdrawn page takes its tags along.

`interchange/inventree/crosswalks.yaml` holds reviewed analyst crosswalks. A row names the
instance, the category path string, the target KN concept, the method and the review reference.
An instance has at most one row per path string, and the target must be a stored concept of a KN
classification scheme: a scheme of any origin but `native`. A file that breaks either rule is
refused with `E_CONTRACT`. An import never infers a mapping from a name. Only a mapped category
classifies its parts: the parts filed directly in it get an entity tag of the target concept with
method `reviewed analyst crosswalk`. Parts in its subcategories need a row of their own. An
unmapped category classifies nothing. A row whose path the instance no longer lists, for example
after the owner renamed or moved the category, classifies nothing and logs a warning that names
the path; its earlier mapping and classification tags are removed. The reviewed file currently has
no row. Adding a row
changes the content token, so the next import is not `not_modified`. A rebuild or a replay of an
archive that is not already applied writes the native schemes, tags and any current crosswalk
again. Replaying an already applied archive run stays `skipped`.

The fingerprint includes the semantic fields and the reviewed crosswalks of that instance.

The code is `src/kn/interchange/inventree/imports/`: `source.py` (admission), `acquire.py` and
`pages.py` (reading), `rotation.py` (the turns of the metadata), `times.py` (time zone), `batch.py`
(archive), `identify.py`, `objects.py` and `matched.py` (identity), `statements.py`, `claims.py`,
`edits.py`, `places.py`, `carried.py`, `wire.py` and `echo.py` (claims), `unchanged.py` (whether an
import says anything new), `native.py`, `classify.py`, `classify_rows.py` and `semantic_store.py`
(categories, tags and reviewed classification), `ledger.py`, `digests.py`, `fingerprint.py`,
`report.py`, `load.py`, `apply.py` and `runner.py`. `kn.interchange.inventree.crosswalks` reads the
reviewed file. `kn.engine.runner` sends `adapter_api` profiles there, and `kn.engine.replay`
restores `inventree-import` batches.

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange/inventree/test_import_reading.py \
  tests/interchange/inventree/test_import_rules.py \
  tests/interchange/inventree/test_native.py tests/interchange/inventree/test_crosswalks.py
kn_db_test_env && uv run pytest tests/integration/test_inventree_import.py \
  tests/integration/test_inventree_matching.py tests/integration/test_inventree_run.py \
  tests/integration/test_inventree_categories.py tests/integration/test_inventree_corrections.py
make test-inventree
```

The integration tests use a scripted instance that answers from
`tests/fixtures/inventree/import-570.json`, the list results recorded from the seeded test stack
without user details and company contact fields. The scripted instance omits part and
supplier-part tags unless the request asks for them. `make test-inventree` runs the same import
against the live test stack, rebuilds offline and confirms a missing object with a real 404.

An import loads about 50 claims a second on the development host: 3010 claims of 160 synthetic parts
took 77 seconds with profiling. The time goes to the engine's row-by-row evidence writes, not to
the adapter.

## Write export

`kn inventree plan` writes a dry-run plan. `kn inventree apply --plan <id>` sends that plan and
reads every write back. Nothing is deleted.

```bash
source scripts/shared/common.sh && kn_load_env
# Plan and apply use the loader login to recover pending identity changes.
uv run kn inventree plan --instance <id>
uv run kn inventree apply --plan <plan-id>
```

The plan file is `$DATA_DIR/exchange/inventree/<plan-id>/plan.json`. The plan ID is the SHA-256 of
the canonical document, so the same inputs write the same bytes. The exchange journal stays at
`$DATA_DIR/exchange/<instance-id>/`. `--profile` names
`interchange/inventree/exports/<id>.yaml`. When a write-approved instance profile names
`export_profile`, that is the default, and a different `--profile` is refused. The `supply`
profile leaves part and category creation off. The approved `vl-itree` profile creates parts
and leaves category creation off. A manufacturer part or a supplier part that needs an internal
part is blocked while `create_parts` is false and no part is already bound. A price break adds
its supplier part from the offer identity when the company, the manufacturer part and the part
are ready.

A new company needs a permitted, nonblank name. A website alone leaves it blocked with
`missing organization.name`. An existing company can still receive a website update. A manufacturer
part cannot be created without its manufacturer. KN has no owner for a document reference, so a new
attachment is blocked with `missing owner`. Apply continues with the other objects and records the
plan's reviews.

A parameter observation belongs to the resource of its subject. Companies, manufacturer parts and
offers use `company`, `manufacturer_part` and `supplier_part` respectively. The adapter profile
supplies the InvenTree model type. The owner must be bound or created in the plan. An offer can
supply its supplier part from its identity as for a price break. A missing owner or missing
`parameter.raw_value` blocks the create. Only parameters that can be created need a new template.
InvenTree keeps the value of a parameter as text and refuses a JSON boolean. A number or a flag of an
object, such as `offer.authorized`, is therefore sent as its JSON text, which the import reads back as
the same value.

The value of a parameter holds the raw value only. Its qualifier, conditions, minimum, typical value,
maximum, native code, normalized unit and text go to the metadata of the parameter, one write for
each. `parameter.conversion_rule` is a stated loss, because KN derives it from the two units. A plan
lists each of them like a native field.

A price break or a parameter that KN knows only from this instance is not planned. InvenTree has it
already, or its owner removed it, and an import binds none.

A price break or a parameter of KN that its owner moved to another object, or to another template,
is blocked with `its owner moved this object in InvenTree; move it back or delete it`. A value of KN
about the first object would be wrong there. KN does not move it back and creates no second one.
When it is moved after the plan was made, apply leaves each of its fields alone and lists them under
`changed`. The estimate counts one request for each field that an update of a price break or a
parameter changes. The next plan after the owner moved it back writes KN's values again.

**One place for a name and for a parameter.** InvenTree refuses a second template whose name differs
at most in case, and a second parameter of one template on one object. The plan gives each place to
one reading and lists every other one under `blocked`, by its KN ID and series:

| Reason | Case |
| --- | --- |
| `another template has this name, which InvenTree compares without case` | A template of the owner, also in place of a deleted one of KN, or another name of KN |
| `InvenTree keeps one value of a parameter, and another reading of KN has the place` | For example a limit and a recommended range of one field |
| `InvenTree has this parameter already, without a binding of KN` | The owner entered it with a template of KN |
| `longer than InvenTree accepts: <field>` | A name above 100, a unit above 25 or a value above 500 characters |

The reading that is bound, or whose create an apply has begun, keeps the place. Otherwise a value goes
before a recommended range, and that before an absolute maximum, because InvenTree shows the value
without its qualifier. Then a reading without `parameter.conditions` goes first, and then the series
decides, which does not change with the value. A reading that is blocked for another reason takes no
place. No supplier part is created for a blocked parameter. A template of the owner is never used or
changed. Only after a stopped create or a deletion, apply binds an unbound template with the same name,
unit and model type and without a checkbox or choices. `unique.py` holds these rules, and
`test_parameter_places.py` checks them.

A unit on a new or bound parameter template applies to every value that uses it. The planner expects
a decimal number, optionally in scientific notation, with no suffix, the stated unit, or a unit that
KN knows measures the same quantity. It keeps the original text. For example, `3.3` and `3300mV` fit
a template in volts. The text `C` is blocked with
`parameter.raw_value incompatible with parameter.unit`. Conflicting unit declarations for one
template block its parameters with `conflicting parameter.unit`. A unitless template can still hold
text. `test_parameter_units.py` checks these cases.

A price break is created only with its quantity, its unit price and its currency. InvenTree would take
a missing currency from its own settings. When one of them is restricted, empty or not stated, or the
counterpart owns it, the price break is blocked, the reason names the missing fields, such as
`missing price.unit_price`, and no supplier part is created only for it. A bound price break still
updates its other fields.

A company, part, manufacturer part or supplier part that InvenTree no longer has is blocked, with what
refers to it, until the next import ends its binding. What belongs to it, such as the price breaks of
the supplier part, is blocked with `missing owner`.

**Values that KN no longer has.** A source can take a price back, or a capture can be withdrawn. KN then
has nothing to send, and its last value stays in InvenTree and looks current. The plan lists each such
object under `blocked` with
`InvenTree still has what KN wrote, and KN has no value to send for it now: <fields> (key <pk>)`. The
owner clears the fields or deletes the object there. The entry goes when the value is gone, the owner
replaced it, or KN has a value again. The check reads the metadata of an object with such a field, one
request for each. `outdated.py` holds the rule, and `test_outdated_values.py` checks it.

**Deleted price breaks, parameters and templates.** An import does not look for these, so the plan does.
It lists a deleted one as a create, whose `counterpart_key` names the object that it replaces. InvenTree
deletes the parameters of a template together with it, so the plan then creates the template and each
parameter. One that KN knows only from this instance is blocked with
`InvenTree no longer has this object, and KN has its values only from there`.

Apply reads the old object first. When the answer is HTTP 404, apply records the create, ends the
old binding as `counterpart_missing`, looks for an object that the owner entered in its place, and
creates one only when there is none. An object that it finds is bound and keeps its values: a
different one is listed under `changed`, and the next plan lists it as a conflict. When the old
object is there after all, its binding stays. An apply that stops at any point resumes with one
object, and so does a new plan. When one of these is deleted after the plan was made, apply leaves
it out, and a new parameter of a deleted template too. It continues with the other objects and
prints
`not written, it or its template was deleted since the plan; make a new plan: <resource> <KN ID> <series>`.
The JSON output lists them under `gone`. The estimate counts two requests for each replaced object
and one for each existing template that a new parameter names. Another object that is deleted after
the plan ends the apply with `payload_invalid` when apply reads or updates it. A create that names it
is [refused](#refused-objects) alone. The next plan blocks both.

The plan lists each field change and its owner, conflicts, blocked objects, the loss report of
values InvenTree cannot hold, how many readings rights excluded, and a request estimate. It also
lists the undecided fields: mapped fields without a planned value, or planned from their reading
without conditions, because their readings tie, the readings of another source beside the one that
an observation holds, and the members of a set field that InvenTree has no place for. Each role with
a flag sets it. Another role is listed with the reason
`InvenTree has no flag of its own for this value`, and each tax ID after the first with
`a record holds one value of a set field`. An entry names the object, the field, the reason and how
many values it stands for, and no value. The rules are those of
[package export](data-interchange.md#package-export). A parameter template has the rights that all
its parameters share, otherwise `owner_private`. Rights follow package export: a value the audience
may not receive is absent from the document. So are the names of an object, which follow
[their evidence](data-interchange.md#evidence-of-names). An object without a complete key that the
audience may read is listed under `blocked` with the reason
`the object has no complete identity attributes of this class`, and so is what belongs to it.
`--audience` and `--permit` select that audience.

Plan reads the instance only where the [drift policy](#drift-policy) allows reading. Apply refuses
an instance profile with no `exchange.write_approval_reference`, a plan whose export profile is
not the one the instance approved, a schema that is not the reviewed profile, a plan built for a
different schema digest, and an estimate above `access.request_budget.max_requests`. It creates
companies, parameter templates, then parts and categories when the export profile allows them,
then manufacturer parts, supplier parts, price breaks and parameters. A second
apply finds the receipts and sends nothing. A number that comes back rounded to the field's scale
reads back equal. A counterpart edit of a KN-owned field becomes an owner claim and an
`owner_override` review item, and is not overwritten.

**Edits after the plan.** Apply reads each field right before it updates it, and replaces only the
value that the plan shows in `before`. A field with another value keeps it. The command prints
`kept, changed since the plan: <resource> <key> <field>`, the JSON output lists it under `changed`,
and apply continues with the other fields and objects. The next plan lists the edit as a conflict.
When InvenTree already holds KN's value, nothing is sent and the field counts as unchanged. A field
that the owner emptied before the next import is a conflict too when KN has its value only from this
instance. A write that stopped, or whose read-back was still the old value, is no owner edit: each
next plan offers the KN value again. An object that a stopped create left behind is checked in the
same way on resume. The estimate counts one more request for each planned update. InvenTree has no
conditional write, so an edit between the check and the write that follows it is still replaced.

**References and metadata.** A plan shows a reference, such as the manufacturer of a part, as the KN
ID of the bound object, or as `{"key", "resource"}` when no KN object is bound to it. A changed
reference to an object that is neither bound nor in the plan is blocked with
`missing object of part.manufacturer`, and the other fields are updated. A field that KN keeps in
the metadata of an object, such as `part.description_long`, is read with one request for each bound
object, and only when KN's value is not the last one that it wrote. The same holds for the details
of a parameter. A write sends only the key of KN, so what the owner or a plugin keeps beside it
stays.

An equal-rank disagreement becomes a `fact_conflict` review item. Both are listed by `kn review
list` when the evidence database is open, and an operator [decides them](#conflict-decisions) there.

An object that the plan found by its natural key, without a binding, is bound and updated; apply
never creates a second one. A company create states every role flag that KN owns, because InvenTree
makes a company without roles a supplier. The field `classification.core.organization_roles.scheme`,
here the role field, writes and reads the flag of its [concept](object-identity.md#classifications):
`manufacturer` is `is_manufacturer`, `distributor` is `is_supplier`. A company with both flags holds
either value, so it is no conflict.

**Role flags for parts.** InvenTree refuses a part whose company does not have the flag of its role.
A part that a plan creates, or gives another company, therefore sets the flag, whatever
the role field says (`roles.py`):

| Flag that the part needs | Plan |
| --- | --- |
| The company has it | Nothing to do |
| InvenTree is not known to have had it | The company gets it before its part. The plan lists it as the role field |
| The owner removed it: KN wrote it, an import once read it, or a part in InvenTree still names the company | A conflict. The part is blocked with `the company has no role flag for part.manufacturer` or `offer.supplier`. A rejected edit sets the flag, an accepted one keeps the part blocked |
| The instance profile gives the role field to the counterpart | The part is blocked |

Each flag is decided on its own. A blocked part asks for no flag, and an update of a part that
exists needs none. The role field does not change in KN: one write names every flag that KN has
set, as a list when there are several, so the next import reads each of them as an echo. An existing
company that is found by its name is bound only when the plan changes it. Otherwise its parts wait
for the import.

An owner can remove a flag between the plan and its apply. Apply reads the flags of each existing
company once before it writes the first part of it. It leaves such a part out, with what belongs to
it, and continues. The command prints
`not created, its company lost a role since the plan: <resource> <KN ID>`, and the JSON output lists
the objects under `left`. The next plan lists the conflict.

**Pace and failures.** Plan and apply send at most `access.rate_limit` and, in all,
`access.request_budget.max_requests` requests. HTTP 429 waits for `Retry-After` and is sent again,
also a create, because the server did not do the work; a pause of more than two minutes ends the run
with `rate_limited`. A read or a field update is sent again after a transient failure. A create is
not: it may have landed. An object that InvenTree [refuses](#refused-objects) is left out. Any other
failure stops apply with its code (the [table](#api-schema-registry)). Nothing that apply already
did is lost.

**Resume.** Run `kn inventree apply --plan <plan-id>` again. A field write whose intent is in the
journal is read back, not sent again, unless InvenTree refused it. A create is recorded in
`$DATA_DIR/exchange/<instance-id>/creates-v1.jsonl` before it is sent. When that object has no
binding yet, apply looks it up with the declared list filters of the create body, such as the
company name or the supplier and SKU, skips objects bound in the ledger or naming another KN ID in
their metadata, and binds the one it finds. It creates the object only when none is found, and
stops with `integrity_lost` when several are. The same file closes the record of a create that
InvenTree refused, because it made no object, and names each refused field write by its ledger operation.

The binding stored on the object is `{"kn": {"kn_id", "binding_version"}}` in its metadata. A price
break has no metadata, so its binding is only in the ledger. A parameter keeps its observation
series when present. Otherwise it uses the field ID, native name or `parameter.raw_value`. The
template has no KN ID and binds by the field ID, falling back to the native name or series. A name
outside the ledger's dotted field syntax uses `parameter.` followed by the digest of the parameter
condition for its binding. A series that is already a digest takes the same prefix for the template
only. The original name travels to InvenTree. A price break's series is the digest of its
conditions.

`src/kn/interchange/inventree/export/` holds the planner, the plan store and the apply path:
`grouping.py` (the values of one object), `apply.py` (writes and read-back), `stale.py` (the check
before an update), `place.py` (bind or create each object), `creates.py` (the create log),
`pacing.py` (rate limit and budget), and `http.py` (the calls), `compare.py` (one field against
InvenTree), `unique.py` (the one place of a name and of a parameter), `left_out.py` (the values
without a place), `roles.py` (the flags that parts need), `unflagged.py` (parts that apply leaves
out), `gone.py` (what the owner deleted) and `refused.py` (what InvenTree refuses).
`test_gone_observations.py` covers the deleted observations, and `test_refused_objects.py` each refusal,
its repeat and the answers that still end an apply. `test_company_roles.py` covers each role case, and
`tests/integration/test_inventree_company_roles.py` what imports say about a flag.
`tests/interchange/inventree/test_write_export.py` covers a deterministic plan, a no-op second
apply, a value set back after a change, scale read-back, an owner edit, an unapproved or drifted
instance, a blocked manufacturer part, and the shared book-rights fixture. `test_price_breaks.py`
covers complete and incomplete price breaks. `test_parameter_details.py` covers the details of a
parameter, `tests/integration/test_inventree_parameter_details.py` their echoes and the edits of an
owner, and `tests/integration/test_inventree_edited_limits.py` each part of a limit that an owner can
edit and set back, also between two turns. `tests/integration/test_inventree_partial_edits.py` does the
same for a price break.
`tests/integration/test_inventree_moved_observations.py` covers moved prices and parameters, merges
before and after a move, and changed templates under an update cursor. `test_moved_observations.py`
covers what a plan and an apply do with a moved one.
`test_stale_edits.py` covers edits after the plan, a stopped write of each kind of value, a
concurrent apply and the estimate. `test_plan_reads.py` covers references, metadata and the two
commands. `test_plan_objects.py` checks the owner keys, template links, read-back and second apply,
blocked creates and continued reviews. See
[record 0164](../records/0164-inventree-exchange-unappliable-plan-objects.md) for the live parameter
checks. `test_conflict_items.py` and `test_conflict_decisions.py` cover the review items and what
the next plan does with each decision, and `tests/integration/test_exchange_decisions.py` covers the
queue, the command and two rebuilds. `test_write_failures.py` and `test_write_pacing.py` apply over
the real HTTP writer against a scripted instance (`write_site.py`): a revoked token, a lost create
reply and a create that never arrived, each resumed without a second object; 409; role flags; a trimmed
name; a natural-key match; a drifted plan; 429 with `Retry-After`; and the budget.
`test_write_export_live.py` creates companies on the test stack with the seed token, checks the
read-back, the second apply, a stopped apply that resumes with one object, an edit after the plan,
the refused view-only token, a parameter and a template in place of keys that InvenTree does not
have, a name of the owner and a second reading of one parameter, and a refused unit, name and value and
a locked part. It runs with
`make test-inventree`.

The owner's `vl-itree` accepted the first write of
[record 0118](../records/0118-inventree-exchange-vl-itree-write-acceptance.md). KN held 0 objects
and the instance held 0 catalogue records, so the re-plan equalled the approved plan
`c726b913de7189e94f84b437e150c08342f87be28cfe27ce3e5b94d35b8eab6a`: 0 objects, 0 conflicts, 37
losses, estimate 2. Apply wrote 0 receipts. A second apply was a no-op and left the ledger
unchanged. The re-import `e15c36a6-54fd-4677-81b9-4acef901f6c9` listed every allowlisted resource
as empty, used 12 of 500 requests, kept 0 KN IDs and 0 bindings, and listed 50 unmapped native
fields with reasons. Later exchanges use the same `plan` and `apply` commands.

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/interchange/inventree/test_write_export.py
make test-inventree
```

### Refused objects

A plan cannot know every rule of an instance. Its owner can extend the unit
registry, give a template of KN choices or the setting `unique`, install a validation plugin, or enter
a template or a parameter after the plan was made. InvenTree answers HTTP 400 to such a create or update
of one object. Apply leaves that object out, sends no other value, and continues with the other objects
(`refused.py`):

| Refused | Left out with it |
| --- | --- |
| A create | Every object that names it, and what names those: the parts, offers and prices of a company, or the parameters of a template |
| The update of a template, such as its unit | Each new parameter of it, because the template says what its value means |
| The update of another object | Nothing. The object is still there, but the rest of its planned fields is not sent |

The role flags of a company are sent first, because its parts need them, and the metadata of an object
last. So the new details of a parameter never stand beside an old value whose change was refused.

The command prints `refused by InvenTree: <resource> <KN ID> <series>; fields: <fields>` and
`not written, it refers to an object that InvenTree refused: <resource> <KN ID> <series>`. The JSON
output lists them under `refused` and `waiting`. `fields` holds the native fields that InvenTree names,
without what it says about them, because its text can repeat a value. It is empty when InvenTree names
none, for example for a parameter of a locked part or for a second object in one place.

A repeated apply sends nothing again that InvenTree accepted. It tries each refused object once
more, so it writes the object after the owner has removed the reason, and names it again otherwise.
A new plan does the same, or blocks the reading when a template or a parameter of the owner has its
place. An edit that the owner makes after a refused update stays. HTTP 400 without a JSON answer,
such as the page of a proxy, says nothing about one object and ends the apply, like each answer
about the access, the budget or the network.

### Identity changes

A reviewed merge or split moves the bindings of the object, and a reclassification closes those of an
ended class, in the same transaction
(`src/kn/interchange/inventree/moves.py`). A retirement or restoration keeps them.

| Case | Ledger | Until it is resolved |
| --- | --- | --- |
| The survivor of a merge has no binding of that resource | The binding ends as `redirected`, and the survivor gets the next version of it | Nothing waits |
| Both merged objects are bound | The binding of the merged object ends as `redirected`, with one `duplicate_binding` conflict that names both counterpart objects. Its price breaks and parameters end with it. Two attachments of one document are normal and give no conflict | A plan blocks the survivor and every new reference to it |
| A successor of a split holds the imported record | The successor gets the next version of the binding | Nothing waits |
| No successor holds the record, or the successor does not have the class | The binding closes, with one `review` conflict | A plan blocks every successor |
| A class of the object ended | Only the bindings of the resources of that class close, with one `review` conflict each | A plan blocks the object |
| A class was added | The bindings stay | Nothing waits |

Parameters and prices that KN wrote go with the binding of the object that they belong to, and one
conflict stands for them all. They open again with it.

The next import resolves the conflict. Delete one of two merged objects in InvenTree: the import then
keeps the other one, and gives the survivor its binding when the deleted object had it. An object of
a split is bound again when its record is linked, by a match or by a
[review decision](evidence-model.md#operator-review-queue). An import with such an object runs also
when nothing in InvenTree changed.

A plan records the classes of the objects that it names, because they select the resources. Apply
refuses it when one of them has changed. A plan reads only active objects, and reads a value that
names a merged object as its survivor. It lists an object that waits under `blocked`, with the
reason that an identity change waits for the owner or the next import. Apply first checks that the
plan names only active objects without an open conflict, and checks again before each object when
the identity journal has grown. It stops with the error `reference` and a request for a new plan;
what it already wrote has its receipts and bindings.

A plan holds each value in its interchange form, so a stored number is exact text or an integer. It
also names the claims behind the values and the identity attributes of its objects. Apply refuses it
in the same way, before the first request and before each object, when one of them was withdrawn by
a [retention sweep](ingestion-engine.md#capture-retention)
(`tests/integration/test_stored_plan.py`).

`test_binding_moves.py` covers the moves and
the refusals, and `tests/integration/test_identity_bindings.py` compares each case with a rebuild
and with the next import.

### Conflict decisions

The listed item has an `exchange` entry with the instance, the object, `kn_value`,
`counterpart_value` and, under `selects`, which of the two each outcome keeps:

| Outcome | Keeps | Next plan, while both values are unchanged |
| --- | --- | --- |
| `accept` | The InvenTree value | Lists neither a change nor a conflict |
| `reject` | The KN value | Lists an update to the KN value, with the decision ID in `decision` |

```bash
kn review decide --domain microelectronics --item ITEM_ID --select XCANDIDATE_KEY \
  --outcome reject --request-id exchange-42 --performed-at 2026-12-27T12:00:00Z \
  --reason "Typing error in InvenTree" --evidence review:42
```

A decision writes nothing to InvenTree. A rejected edit is replaced only when the next plan is
applied. `kn inventree plan` reads the decisions that the database has applied. A revoked decision,
or two decisions that compete, leave the conflict open. When an acceptance and a rejection were
recorded at the same time, the value of KN stays, whatever their keys are. An accepted item does not
change the KN value. An import still reads the InvenTree value as an owner claim, and that claim has
its own review.

A decision is about two values since the last KN write of the field. The candidate key covers both
values and the receipt of that write. A write whose read-back was still the old value is not
counted, so its rejection stays in force. A changed value opens a new item, and so does the same
edit made again after KN restored its value. A write names the same receipt, so an equal change
planned later is sent and is not taken for the earlier one.

Apply stores each item as an `opened` line of the exchange journal before the database. A rebuild opens
the same items again from there, with their first opening time, and then restores the decisions. A
decision on an item that no journal holds is refused.

## Upgrade check

`kn inventree upgrade-check --release <tag>` starts the candidate stack beside the test stack,
seeds it, captures and diffs its schema against the reviewed target, reports a token-format
change, runs the import and export suite, and writes a compatibility report. It never changes a
live instance or a tracked snapshot. The
[upgrade guide](../../guide/inventree-upgrade.md) has the promotion procedure.

```bash
source scripts/shared/common.sh && kn_load_env
uv run kn inventree upgrade-check --release v2.1.0
uv run pytest tests/interchange/inventree/test_upgrade_check.py
```

The report is `$DATA_DIR/exchange/upgrade-check/<run-id>/report.json`. The candidate snapshot
sits beside it. `status` is `compatible` only when the mapped schema is `matched` or
`compatible`, the token format matches the target, and the suite passed. Otherwise `status` is
`schema_drift`, `token_changed`, or `suite_failed`, `promotion` is `blocked`, and the command
exits with 1. Each mapped change names its class and the affected profile fields.

The suite verifies the seed catalogue with the view-only token, lists every mapped resource,
refuses a view-only write, and writes one company with the seed token and reads it back. A
rerun leaves that extra company, because the suite does not delete.

The target `v2.1.0` checked against itself reports `compatible`, digest
`ca276b5dae77e2db4438d448430aa5389532a61122c8a01da13dc8f9122c082d`, token `v2`, and a passing
suite. InvenTree 1.7.7, from a local vl-itree checkout that pins it, reports the same digest and API
version, token `v2`, a passing suite, and promotion `allowed`.
`tests/interchange/inventree/test_upgrade_check.py` plants the schema-change fixtures on
the target snapshot and checks that a failing suite blocks promotion.

The code is `src/kn/interchange/inventree/upgrade.py`, `upgrade_report.py`, `upgrade_stack.py`,
and `upgrade_suite.py`. The candidate instance profile is
`interchange/inventree/instances/kn-inventree-candidate.yaml`.

## Instance access

| Target | Effect |
| --- | --- |
| `make inventree-check` | `GET /api/` and `GET /api/user/me/roles/` over verified TLS with the token of the `KN_INVENTREE_*` variables, by default the owner's instance; prints versions, warns when they differ from the pinned target. When the URL matches one instance profile, the check uses that profile. A write-approved profile needs the write roles of its export profile. Any other URL fails unless access is view on exactly the three roles |
| `make inventree-check INSTANCE=<id>` | First checks `interchange/inventree/instances/<id>.yaml` against the URL and the CA fingerprint, and sends no token when they differ. The profile's resources then decide whether the stock roles are required or refused. A write-approved profile also requires add and change on `part` and `purchase_order`, staff, and no delete or superuser; `part_category` stays view-only while category creation is off. `kn-inventree-dev`, `-test` and `-candidate` are checked with that stack's own URL, CA and token |
| `make inventree-write-access INSTANCE=<id>` | On a local write-approved instance, grants view on the profile roles, add and change on the export-profile write roles, staff when the profile allows parameter templates, never superuser, no delete. Stores a new `kn-exchange` token and runs the check. KN stacks stay view-only |

Every `make inventree-*` target prints a notice while `.env` still sets the retired
`KN_VL_ITREE_DIR`. No target checks out, starts or stops a vl-itree checkout or the owner's
instance; `tests/scripts/test_inventree_make_targets.py` runs every target with that variable
naming a fake checkout and compares its files and git state.
`make inventree-write-access` grants the approved roles in the running local server.

## KN stacks

| Target | Effect |
| --- | --- |
| `make inventree-dev-prepare` | Takes the pinned tag from KN's bare clone `$DATA_DIR/inventree-release/vl-itree.git`, fetching every branch and tag with force only when the clone lacks the tag or holds it at another commit, and refuses a tag at another commit than the pin. Extracts the deployable files with `git archive` into `$DATA_DIR/inventree-dev/vl-itree/` after checking the release's image pins; writes `.kn-release` and `.env` (mode 600): a random database password, bind `127.0.0.1`, instance `kn-inventree-dev`, site URL `https://inventree-dev.localhost:48443`, ports 48443, 48080 and database 45433. Adds missing lines to an existing file and refuses a different value. Runs vl-itree's `check` |
| `make inventree-dev-up`, `make inventree-dev-down` | vl-itree's `up` and `down`: project, network and containers `kn-inventree-dev*`; down keeps the data |
| `make inventree-dev-access`, `make inventree-dev-check` | Exports the CA root to `$DATA_DIR/inventree-dev/secrets/`, runs vl-itree's `verify`, creates the `kn-read` group with view-only `part_category`, `part`, and `purchase_order`, and the passwordless `kn-exchange` user in that group, issues a token when the token file is missing or refused, then checks the stack against `interchange/inventree/instances/kn-inventree-dev.yaml` |
| `make inventree-dev-seed` | The seed of the test stack, in the development stack |
| `make inventree-dev-reset` | Stops the stack and deletes its `.data/` and `secrets/`; files of another owner, left by vl-itree 2.0.0, are deleted in a container of the release's pinned PostgreSQL image with no network. Keeps the release files and `.env` |
| `make inventree-test-*` | The same for instance `kn-inventree-test` at `https://inventree-test.localhost:28443`, on ports 28443, 28080 and 25433, under `$DATA_DIR/inventree-test/`. Prepare changes the `https://localhost:28443` site URL of a stack prepared before |
| `make inventree-test-seed` | Creates the test-only writer `kn-seed` and loads `tests/fixtures/inventree/seed/catalogue.json` through the API, then checks that each entry matches exactly one object |
| `make inventree-candidate-*` | The same for `RELEASE`, a tag, branch or commit fetched into the clone, or read from the local checkout `VL_ITREE_SOURCE=/abs/path` without any change there, as instance `kn-inventree-candidate` at `https://inventree-candidate.localhost:38443`, on ports 38443, 38080 and 35433, under `$DATA_DIR/inventree-candidate/` |
| `make test-inventree` | Runs the `inventree` tests on the seeded test stack; starts and stops a stopped stack, also on failure or interrupt, and leaves a running one up |

The [instance profile template](../../guide/templates/inventree-instance.yaml) is a valid
`adapter_api` candidate for `kn source validate`: site URL, CA fingerprint, request budget,
read-only direction, and the resource allowlist, which includes `supplier_price_break`.
`interchange/inventree/instances/vl-itree.yaml` is the profile of the owner's instance: ten
resources, no stock, bidirectional exchange, export profile `vl-itree`, and write approval
`approve-inventree-write-exchange-0115`
([record 0115](../records/0115-inventree-exchange-approve-inventree-write-exchange.md)).
It names the import's parser and the reviewed schema digest, and is
`enabled` under the catalogue decision and `owner_entered` rank of
[record 0114](../records/0114-inventree-exchange-vl-itree-read-acceptance.md).
It is the same on every host and holds no path or CA fingerprint. The first import of that
instance listed every allowlisted resource as empty, used 12 of 500 requests, and wrote 81 field
owners to the exchange ledger. The approved first write applied the empty plan and left that
ledger unchanged. A later listing reads whatever records the owner has entered.
`interchange/inventree/instances/kn-inventree-dev.yaml` is the development stack's profile: the
same resources, parser and schema digest, endpoint `https://inventree-dev.localhost:48443/api/`.
`interchange/inventree/instances/kn-inventree-candidate.yaml` is the candidate stack's profile,
endpoint `https://inventree-candidate.localhost:38443/api/`.
`kn.interchange.inventree.instance` reaches KN's own stacks at the profile's endpoint with the
stack's CA and token under `$DATA_DIR/inventree-<stack>/secrets/` and reads none of the
`KN_INVENTREE_*` variables for them, so `kn inventree probe --instance kn-inventree-dev` and
`make inventree-check INSTANCE=vl-itree` pass in one shell.

KN's stacks run the pinned release `v2.1.0`. From that release, `up`
collects the web UI's static files and every container runs as the user who runs `make`; a stack
volume written by `v2.0.0` is deleted by the stack's reset
([From vl-itree 2.0.0](../../guide/inventree-instance.md#from-vl-itree-200)).

Variables: `KN_INVENTREE_URL`, `KN_INVENTREE_CA_FILE`, `KN_INVENTREE_CA_SHA256`,
`KN_INVENTREE_TOKEN_FILE` for an instance that KN does not run, and the port variables `KN_INVENTREE_<DEV|TEST|CANDIDATE>_<HTTPS|HTTP|DB>_PORT`
(`.env.example`). Secrets live under `$DATA_DIR/secrets/inventree/` and each named stack's
`secrets/` (directory mode 700, token mode 600). Tokens reach `curl` through a private temporary
file and the seed through its token file, never a command line.

The shell code is `scripts/shared/inventree.sh` (any node and the manifest readers),
`inventree-local.sh` (preparing a stack on this host and its accounts), `inventree-release.sh`
(KN's release clone, a candidate's local checkout, and the extraction), `inventree-stacks.sh` (the
development, test and candidate profiles, the ports, reset and the checks), and
`inventree-testing.sh` (the seed and the lifecycle of a test run). The Python code is `src/kn/interchange/inventree/`:
`release.py`, `access.py` and `access_roles.py` (the role and profile rules; they send no
request), `client.py` (loopback
HTTPS only, verified with the stack's CA), `seed.py`, and `seed_command.py`. The server container
name follows vl-itree's naming: `<instance>-server`.

Guards: every command on a named stack refuses a `.env` that does not name its instance or that
moves its data out of the stack directory, before any Docker call. The seed also refuses a server
container from another Compose project, and the client refuses a non-loopback URL. A candidate's
`VL_ITREE_SOURCE` must be the top level of a git checkout, outside `DATA_DIR` and not holding it,
and a `RELEASE` that starts with `-` is refused.

Access exports the CA, then runs vl-itree's `verify` with it when the release has
`scripts/lib/verify.sh` (`v2.1.0` and later): the API at the pinned version and the web UI bundle
must answer over that CA, or access stops before the account step. The account step runs as the
stack's data owner (`docker exec --user`), `ITREE_UID:ITREE_GID` of the stack's `.env` or else the
user who runs `make`, when the release's defaults know `ITREE_UID`; an earlier release runs it as
root, as its containers do.

The account step runs Django code in the server container through `manage.py shell`. InvenTree
treats that command as read-only and skips its user-profile and group-permission signals, so the
code clears those two command flags for the session. Saving the group then runs
`update_group_roles`, which grants the Django permissions. In 1.7.6 only staff may create
parameter templates, so the test-only writer is staff, never superuser; `kn-exchange` is neither.

```bash
source scripts/shared/common.sh && kn_load_env
uv run pytest tests/scripts/test_inventree_shell.py tests/scripts/test_inventree_stacks_shell.py \
  tests/scripts/test_inventree_dev_shell.py tests/scripts/test_inventree_owner_shell.py \
  tests/scripts/test_inventree_make_targets.py tests/interchange/inventree tests/sources
make test-inventree
```

## Known limits

Each entry names the open task that owns it.

- An object whose match was rejected stays out of every import, with what belongs to it. The planned
  task `inventree-rejected-matches` owns this.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- An owner's edit in the metadata of a bound object is imported within the number of runs that
  `metadata_reads.runs` states, not at once. One request for each object would exceed the budget. The
  same number of runs holds for the details of a parameter: beside a changed value, KN has the new value
  without them until their turn, and a reading whose value is set back ends in their turn.
- A value that KN wrote and no longer has stays in InvenTree, because KN deletes nothing there. Each
  plan [names it](#write-export) until the owner clears or deletes it. A new reading of the same
  parameter, for example with other conditions, is blocked until then.
- KN does not read `fields` in the metadata of a parameter for which it wrote no detail. That key is
  KN's own, and reading each parameter would delay the edits of the others.
- Each detail of a parameter is a write of its own and adds three requests to the estimate of a
  plan. A limit with four details takes 12 of the 500 requests. Apply refuses a plan above the
  budget.
- A time in the hour that a clock change repeats is reported as `time_unclear` and not stored, unless
  the answer came before the second hour. InvenTree states no offset, so nothing tells the two apart.
- An object waits for review after a change of a discriminating attribute (MPN, SKU, domain) and
  after a scored name match, because the match profiles are uncalibrated. Until then each run is
  `partial` and names the reason. A run without a change adds nothing.
- A schema diff sees only what the OpenAPI schema declares. On 1.7.6 a supplier part list also
  returns `available`, `availability_updated`, and `on_order`, which the schema declares only for an
  update. `make test-inventree` checks that this list has not changed. On a schema that is only
  `compatible`, a reader must treat a missing undeclared field as not stated.
- KN's own instance profiles stay import-only. Apply refuses them until the profile has
  `exchange.write_approval_reference`. The owner's `vl-itree` profile is write-approved.
  `make inventree-write-access INSTANCE=vl-itree` grants the approved roles on the local
  instance and stores a new token.
- The import binds objects only. Price breaks, parameters and templates stay records whose
  claims age when they disappear, and no `counterpart_missing` marks them. The
  [exchange ledger](data-interchange.md#exchange-ledger) can bind each of them. The
  [write export](#write-export) writes those bindings for the objects in an approved plan.
- The import writes claims, not rows of `supply.*`. Package export reads price, stock, lead
  time, parameters and substitutes from those claims.
- List answers embed the user name of whoever uploaded an attachment or changed a parameter, and
  a company's phone, e-mail and contact. They stay in the raw archive, which is private to the
  owner, and are never mapped, reported or exported. InvenTree 1.7.6 declares no list option that
  leaves them out. A parameter list drops the user detail with `updated_by_detail=false`, but the
  schema does not declare that option, so a schema comparison could not see it change. Reopen when
  a release declares one.
- An object that is created while its list is read can be missing from that run. It is new, so the
  next run reads it. Reopen when a list offers a stable snapshot or a change feed.
- The live write tests leave companies named `KN export <hex>` in the test stack, because KN never
  deletes. Each live run first takes the role from those of earlier runs
  (`tests/interchange/inventree/conftest.py`), so the import treats them as customers and reads no
  metadata of them.
  `make inventree-test-reset` removes them.
- InvenTree 1.7.7 is stable and passed the upgrade check, while the joint target stays 1.7.6 until
  the owner tags a vl-itree release that pins it; `approve-release` runs the check on the newest
  stable release.
- Templates are matched to dictionary and interchange fields by their exact name. Whatever KN
  creates in InvenTree must use those names.
- Categories and tags are imported as native concepts and entity tags. A KN classification
  appears only after a reviewed row in `interchange/inventree/crosswalks.yaml`. The file has no
  row until a person reviews one. SKOS export still reads reviewed seeds, so a native instance
  scheme is not exported by `kn vocabulary export`. Reopen SKOS export when a consumer needs
  those schemes.
- InvenTree 1.7.6 omits `tags` on part and supplier-part lists and retrieves unless `tags=true`.
  The schema declares that parameter for parts, and not for supplier parts. The import sends it
  anyway, because the live API returns the names.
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
- The InvenTree PostgreSQL is published on loopback (15433 development, 25433 test, 35433
  candidate) for people with a database client. KN code uses only the REST API.
- The three `kn-exchange` roles also let the token read contacts, addresses, users, purchase
  orders, and the audit log. InvenTree 1.7.6 has no narrower role; the resource allowlist is what
  keeps KN from requesting them.
- `make ci-local` does not start InvenTree; the `inventree` tests skip there and run through
  `make test-inventree`.
- A new volume has a new internal CA and server secret. Access and seed replace a stored token
  that the instance refuses.
- The upgrade check leaves the candidate stack running and does not delete the company that its
  suite writes. Stop the stack with `make inventree-candidate-down`. The suite is the seed
  catalogue, the mapped lists, a refused view-only write, and one seed write with read-back; the
  full import of an enabled source stays on the test stack.
- The owner's `vl-itree` held no catalogue records on 2026-12-19. The accepted read import
  archived empty listings. The approved first write applied that empty plan
  ([record 0118](../records/0118-inventree-exchange-vl-itree-write-acceptance.md)), so no receipt,
  read-back, binding or identity match exists from the owner's instance yet. Those paths run on
  the test stack, on the same release with the same code, in `make test-inventree`. The
  [audit](../records/0120-inventree-exchange-counterpart-acceptance-implementation-audit.md)
  accepted the capability on that evidence. The first plan with objects for `vl-itree` is its
  first real write, and apply verifies every read-back itself. The
  [identity calibration run](object-identity.md#match-calibration) of
  [record 0117](../records/0117-object-identity-identity-match-calibration.md) found 0
  identifier-bearing records, so every match profile stayed review-only. `LOGIN_ENFORCE_MFA`
  was `false` on that instance.
