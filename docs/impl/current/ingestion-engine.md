# Ingestion Engine

## Run and replay a snapshot

```bash
kn --json source run PROFILE.yaml
kn --json source replay PROFILE.yaml --archive-run-id FETCH_RUN_ID
```

Use the [loader login](runtime-platform.md#schemas-and-roles) for source runs and replay.
Configure the [raw archive root](raw-archive.md#configure-and-verify) separately. Load the
checkout's `.env` with `source scripts/shared/common.sh && kn_load_env` when using its local
settings. Both commands accept `--data-dir` and use the identity journal under `DATA_DIR` by
default. Keep that journal with the archive to reproduce the same KN IDs on replay.

Enabled runs and replay require passing [crawler enablement
evidence](source-management.md#enablement-evidence) and a deployed [enabled
decision](source-management.md#reviewed-lifecycle-registry) with the same approver and reference. An
`adapter_api` profile goes to the [InvenTree read import](inventree-exchange.md#read-import). The
HTTP runner supports one reviewed `http_json` endpoint, optionally [paginated](#pagination), one
`snapshot_hash` checkpoint stream (`default`, `live`), and WARC captures. Use the [crawler profile
template](../../guide/templates/source-crawler-config.yaml) and the [HTTP controls
below](#http-acquisition) to review an endpoint before enabling it.

The installed parser returns native records: JSON values by native field name, a JSON Pointer,
an optional source language and an optional native class. The crawler configuration then
[maps every record](#mapping-rules) to typed claims, identity inputs and relations, and the
[quality rules](#quality-rules) quarantine records or stop the batch. The loader resolves each
record through the identity registry, tracks its field-level changes, and projects the canonical
facts that the load touched. A text claim keeps the exact original, source language, and a JSON
Pointer into its WARC response. Use the [shared text selector](localization.md#source-data-and-translations)
to display an original when the requested language and English are unavailable. Missing language
is `und`. Claim and evidence recording times derive from the archived observation time for
deterministic replay. Live attempts and batches keep the actual load times.

The command writes an attempt and reports its run ID, attempt number, status, record, claim and
quarantine counts, request use, received bytes, committed checkpoint revision and, once the batch
was mapped, a `quality` summary in JSON. `success` marks an applied snapshot with every record
loaded. `partial` marks an applied snapshot with quarantined records, an unresolved relation or
a non-stopping condition, or a listing that stopped before its last page. `not_modified` marks a
conditional confirmation or identical bytes under the same configuration and code. `skipped`
marks an already applied or superseded archive batch or a replayed 304. `failed` and `blocked`
exit with status 1 and report a stable error code. Admission errors use `E_SOURCE_CONFIG` before
acquisition. The engine maps and checks the entire batch before loading. A malformed first page,
schema drift, lost key integrity or a listed batch-stop condition leaves the previous checkpoint
and claims in place.

## Rebuild from raw

`KN_ENVIRONMENT=development make db-rebuild` recreates PostgreSQL and replays committed HTTP
responses, curated WARC observations, prefetched package blobs and InvenTree imports. Back up the
raw archive and the identity, claim-withdrawal and human decision journals under `DATA_DIR`. Rebuild
reads the archive without a fetch ledger and never opens a source connection. The [development
rebuild](data-contracts/rebuild.md) describes its transaction and deployment guard.

After replaying identity history, loading reviewed seeds and restoring withdrawal receipts, the
engine replays retained batches in the order in which they were loaded (`kn.engine.replay_order`).
That is the first position at which a record version or a repeated sighting in the identity journal
cites a capture of the batch. An HTTP or curated batch without one has the position of its first
match, when all its records were left out, or the one beside its name, when it has
[no valid record](#pages-without-a-valid-record). Capture times do
not give that order, because a curated page copy carries the time of the copy, and an archived batch
can be loaded late. The journal order decides which version is current and which review items were
opened. This also holds inside one source when the clock was set back between two runs: a rebuild loads
a batch that is older than the checkpoint, and only a replay that an operator starts skips it. A batch
that nothing gives a place, such as an unchanged page, follows the loaded batch with the same
content, or otherwise the batch captured before it from the same source. A batch that the journal cites
is loaded again even when its payload equals that of the checkpoint.

An HTTP, curated or InvenTree batch that was archived, but whose load failed or stopped before the
journal, is also unnamed. A rebuild leaves it out, because the database never held it. Run the
source again after a stopped load to complete it before a rebuild. Where the journal says too
little, two files tell a rebuild [which batches were loaded](#batches-that-a-rebuild-loads). A
rebuild applies each HTTP snapshot once, each curated batch at its recipe capture, and each package
at its blob capture. Installed adapters parse those inputs against the retained configuration and
capture metadata. Rebuilt attempts spend zero HTTP requests, and their times and reconstructed
checkpoints derive from the captures. A conditional 304 is skipped. A retained prefix or subset of a
paginated response with missing pages can load as partial without advancing the checkpoint.
Withdrawn captures stay suppressed, and capture-only sampling runs produce no claims. Existing
identity links and relation targets resolve at the original journal position for repeated
deliveries. So do the targets of a record version that the source states again in a later page,
because one version has one content (`tests/engine/test_relation_targets.py`).

KN does not import interchange packages. If the archive holds one from an earlier development version,
rebuild stops before it replays any batch and leaves the database as it was. The error
`E_RAW_ARCHIVE` has the reason `interchange_package` and names the capture
(`tests/engine/test_archived_package.py`). Point `KN_RAW_ARCHIVE_DIR` to an archive without that
capture.

Rebuild applies the installed integrity checks to historical inputs. If an older run advanced
past a malformed cursor container, the rebuilt run keeps the preceding checkpoint. If an older
batch loaded a row whose key also appeared on a quarantined row, rebuild refuses that batch
with `integrity_lost`. Its capture remains available to inspect.

The current lifecycle still governs explicit `kn source run` and `kn source replay`. Rebuild
also restores committed batches from paused and retired sources using the profile that originally
admitted them. Source operations share the deployment lock across registration, capture and load,
so a rebuild waits for an active source operation to finish.

HTTP source operations retain the validated profile in
`$KN_RAW_ARCHIVE_DIR/http-profiles/<config_sha256>.json`. It contains the reviewed settings and
environment variable names for authentication. Store this directory alongside the captures.
For older HTTP batches without the retained profile, recover the exact original YAML or JSON.
An admitted `kn source replay` with that profile retains it. For an inactive profile, load the
checkout environment and retain the original file with this command.

```bash
.venv/bin/python - PROFILE.yaml <<'PY'
import sys
from pathlib import Path

from kn.archive import Archive
from kn.engine.http.profiles import retain_profile
from kn.sources.config import load_status_config

profile = load_status_config(Path(sys.argv[1]))
retain_profile(Archive.configured(use_index=False).root, profile)
PY
```

A missing or changed profile reports `http_replay_profile_missing` or `http_replay_profile_digest`
and rolls back the database rebuild. Journaled source versions remain immutable. A parser change
that produces different content under an existing source version also refuses rebuild.
`tests/engine/test_rebuild_raw.py` checks row hashes, withdrawals, lifecycle state and exact
decision reattachment. `make ci-local` runs the source fixture suites and the combined archive
rebuild.

### Batches that a rebuild loads

A batch is archived before its load, so the archive also keeps those that the database never held. A
rebuild gives the state of the live database for each of them:

| State of the archived batch | HTTP or curated page with a valid record | HTTP or curated page without one | InvenTree import | Package |
| --- | --- | --- | --- | --- |
| Loaded, also by a later replay | Loaded, the journal cites it | Loaded, [the file of its source](#pages-without-a-valid-record) names it | Loaded, the journal cites it or its import report exists | Loaded, [the file in the archive root](#packages-that-were-loaded) names it |
| Unchanged, so the run loaded nothing | Not loaded again | Not loaded again | Not loaded again | Not archived |
| Failed after an earlier load | Left out | Left out | Left out | Left out |
| Failed before the first load of the source | Left out, [the first runs](#runs-before-the-first-load) name it | Left out, in the same way | Left out, in the same way | Left out |
| Stopped before the load recorded anything | Left out until the next run completes it | The same | The same | The same |
| Stopped between that record and the commit | Loaded, and the next run completes it | The same | The same | The same |
| In an archive without a history of the source | Loaded, also when its load failed elsewhere | The same | The same | Loaded, unless the database refuses it |
| In such an archive, after [a rebuild of it stopped](#rebuilds-of-a-whole-archive-that-stopped) | Loaded in the order of the first rebuild | The same | The same | Loaded, unless the database refuses it |

A page without a valid record is an empty listing, or one whose records are all quarantined. A page
whose records all wait for the restoration of their objects has valid records, and the journal cites
it.

### Runs before the first load

An archive that came without its identity journal is loaded as a whole. The journal knows a source only
after a load that stated a record, so until then it cannot tell such an archive from a batch whose load
failed here. `$DATA_DIR/identity/first-runs/<source-id>.json` tells them apart
(`kn.engine.first_runs`):

- An HTTP, curated or InvenTree run of a source without such a load is named there before it archives
  anything. A rebuild leaves out what a named run archived, unless the journal cites it.
  `kn source replay` can still load it.
- Every other batch of the source came with the archive, so a rebuild loads it.
- After the first load that stated a record, no further run is named there for this reason.
- The file is kept with the journal and not in the archive. A copy of the archive alone has no history,
  and all of it is loaded.
- An unreadable file stops a run, a replay and a rebuild with `E_RAW_ARCHIVE` and the reason
  `first_runs`. Restore it from the backup. Delete it only when the last rebuild ended, because after
  one that stopped it is the only record of the pages that are still to be loaded. Then run the
  source before a rebuild.

`tests/engine/test_failed_first_load.py` and `tests/integration/test_inventree_replay.py` check two
rebuilds on each path.

### Rebuilds of a whole archive that stopped

The load of its first page gives a source a history. When a rebuild of an archive without one stops,
its other pages would then look like failed loads. So a rebuild names all of them before it loads
the first one, in the list `rebuilding` of the same file, and removes the names after the last one
(`kn.engine.whole_archive`). Every source without a history is named before any of them is loaded.

- Repeat a rebuild that stopped. The repeat loads the whole archive in the same order, and gives the
  claims and checkpoints of a rebuild that did not stop. It can stop and be repeated again.
- Until then `kn source run` and `kn source replay` refuse the source with `E_SOURCE_CONFIG` and the
  rule `stoppedRebuild`, before they fetch or register anything. The journal would put the new page
  before the older ones that are still to come. Other sources are not affected.
- When one page stops every rebuild, correct what its error names. The source waits until then.
- A batch that the stopped rebuild passed and that stated nothing, such as an unchanged import,
  stays out of the repeat.
- A package has [its own history](#packages-that-were-loaded) and is not named.

`tests/engine/test_stopped_rebuild.py` and `tests/integration/test_inventree_replay.py` stop a rebuild
before each page and inside a load, and compare two repeats with a rebuild that did not stop.

### Pages without a valid record

Such a page states nothing in the identity journal, but its load moves the checkpoint. The list `silent`
in the same `first-runs/<source-id>.json` names each run that loaded one, before and after the first
load of the source. Each name has the last journal position before the load (`after`), and the list is
in the order of the loads. So a rebuild loads the page at its place, also when the clock was set back
or no journal event came between two such pages:

- A run writes the name as the last step before the commit. When the process stops in between, the next
  run completes the load. A load that cannot write the name ends `failed` with `integrity_lost` and
  leaves the checkpoint.
- A rebuild leaves out such a page when the file does not name it, so the next unchanged run is
  `not_modified` as before. `kn source replay` can still load it.
- The first rebuild of an archive without a history loads such a page and names it, because the source
  has a history after that.
- A rebuild reads the file of each source that has a batch which the journal does not cite. When the
  file is lost, a source with a history loses the checkpoints of these pages in the next rebuild and
  no claim. The next run then loads the page again.

`tests/engine/test_silent_pages.py` compares two rebuilds with the live database on both paths, and
`tests/engine/test_retired_records.py` does so for pages whose records are all left out.

## Curated observations

Use an enabled `curated_file` profile with `snapshot_hash` and `raw.format: warc`. Set
`access.curated.directory` to a directory under `domains/<domain>/curation/` in the checkout.
Run from the checkout with the same `kn source run` and `kn source replay` commands above.
The installed domain parser reads each top-level `.json` file in filename order and returns
native records, including the configured citation fields and their original JSON Pointers.
Filenames use ASCII letters, digits, dots, underscores and hyphens. The input is limited to 64
files and 16 MiB of observation and page bytes per snapshot.

```yaml
access:
  method: curated_file
  curated:
    directory: domains/space/curation/observations
    uri_field: cited_uri
    capture_time_field: captured_at
    curator_field: curator
    cited_sources:
      operator-a.example: space:row-4
    capture_hosts: [operator-a.example]
```

Each row provides an HTTP(S) citation URI, an ISO 8601 capture time with an explicit offset from
1970-01-01, at or before ingestion, and a curator handle. Missing or invalid citation fields
quarantine that row as `citation_missing` or `citation_invalid`. A citation with user information or
a secret parameter in its query or fragment fails as `payload_invalid` before archiving. The record
key identifies one statement across snapshots. Give independent statements distinct keys and use the
domain's identity mapping to link them to the same object. They go through the usual mapping and
quality rules. Where a field has an update policy, equal-rank conflicting values reach
`kn review list` through canonical selection.

`cited_sources` optionally maps exact HTTPS hosts on the standard port to reviewed catalogue
IDs. The cited ID determines [canonical rank](evidence-model.md#canonical-selection). Other
citations are unranked. The claim keeps its ingestion source and a JSON Pointer into the
original WARC observation file. The cited URI, capture time, curator and resolved catalogue ID
are stored on the evidence. A correction to the URI or cited catalogue ID supersedes the
affected statements even when their values agree. Existing development databases need the
[development rebuild](data-contracts/rebuild.md) to install the nullable `cited_source_id`.

Use `capture_hosts` to record the exact HTTPS hosts whose HTML may be retained under the
profile's reviewed rights. To attach a copy, set the row's `capture_file` to the basename of
an existing `.html` file in the directory's `pages/` subdirectory. The runner archives the
supplied bytes, cited URI (without a fragment), and capture time as a WARC resource. A copy
from an unapproved host blocks the run with `permission_denied`. A missing, empty, or
invalid attachment fails it with `payload_invalid`. A link by itself is sufficient when
retention is unavailable. The runner makes zero HTTP requests.

The archive batch is named `curated`. It holds the reviewed profile, exact observation files,
and permitted page copies. Resolve a claim's `archive_record_id` to its observation file.
Find a page copy in the same manifest by its cited URI and capture time. Explicit replay
uses the reviewed profile and parser version that produced the batch. Development
`kn db rebuild` restores committed curated batches with their retained profiles and installed
parsers before replaying review decisions. Keep the identity journal with the archive.
The curated rebuild reads the committed manifests with or without the fetch ledger.

The [curation fixtures](../../../domains/fixture/curation/observations.json) and
[CLI acceptance suite](../../../tests/engine/test_curated_run.py) exercise the local method,
including page-copy permission, citation quarantine, canonical conflicts, interruption,
and two archive-only rebuilds.

## Mapping rules

`kn.engine.mapping` compiles the reviewed `mapping` block at admission and applies it to every
record. The core has no source-specific branches.

| Mapping | Effect |
| --- | --- |
| `record_key`, `version_field` | The [tracker's mapping helpers](object-identity.md#partial-update-tracking) build the source record key and version. |
| `fields` | `type` is `text` (default), `number` (default with a `unit`), `boolean`, `date` (`YYYY`, `YYYY-MM` or `YYYY-MM-DD`), `timestamp` (RFC 3339 with an offset, stored as its UTC text with language `zxx`) or `concept` (default for a coded field). `cardinality: many` maps a JSON list to an item set; repeated items count once. Optional `revision_kind` is `correction` or `scheduled` and is copied onto a successor claim. A curated or native row may state `revision_kind` for every mapped field; that row value overrides the field rule. Dates alone never decide the kind. |
| `fields[].unit` | Converts exactly to the quantity's normalized unit and records `original_unit`, `normalized_unit` and the conversion rule, such as `g-to-kg`, or `identity`. |
| `codes` | Maps a native code of a concept field to a concept ID. A code without a mapping stays the exact source string with language `zxx`. Each batch counts the mapping types it used. |
| `classes` | Maps the record's native class to an entity class, which selects the parser's identity profile for that class. |
| `relations` | The native field holds one or more record keys of the same source. After identity resolution each becomes an object value with the times and the revision kind of its record. A registered field holds one target unless its update policy is `accumulate`; more than one quarantines the record as `value_invalid`. An unregistered field holds a set. No mapping states the object of its own row. |
| `identifiers` | Authoritative identifiers with their issuing authority become authoritative match keys. |
| `identity_attributes` | Become match attributes; each must equal an attribute of the identity profile. `fields` or `relations` must map its field too, because an [export](data-interchange.md#evidence-of-names) needs a claim behind it. |
| `time_fields` | `published_at` fills published time, `valid_from` and `effective_at` fill valid-from, `valid_to` fills valid-to, and `observed_at` and `source_timestamp` fill event time, each with its stated precision. `updated_at` orders record versions. A value without an offset needs the field's `timezone`. |

A field omitted by the record is not stated. A null, blank or empty value is stated empty, and an
empty list states an empty set. A value the declared type cannot read exactly, such as `unknown`,
`NaN`, a boolean in a number field or a list in a scalar field, quarantines the record as
`value_invalid`. Nothing becomes zero or a default. Numbers keep their exact decimal, and a
conversion that would need rounding is refused.

The units table in `kn.engine.mapping.units` covers mass, length, time, frequency, power, energy,
voltage, current, pressure, data size, data rate, angle and temperature. Admission refuses an
unknown unit symbol, a unit on a non-number field, a code mapping without a concept field, an
identity attribute without a mapped field, two time fields for one claim time, an unknown time zone,
an identifier below `authoritative` or without its issuing authority, and a duplicate contract field
ID. When a registered contract declares the field, its logical type must accept the mapped type, and
a declared `kn.units` quantity type and normalized unit must match the mapped unit. A relation needs
a registered field that holds a KN ID, and no mapping can state a KN ID or a key that KN derives as
a plain value. None can state the recorded or observed time, the assertion type, the source or the
evidence of a row, which KN fills from the claim. A test keeps the units table covering every
quantity type that registered contracts declare.

## Quality rules

`kn.engine.quality` applies the `quality` block to every parsed record before loading.

- A required native field that is missing or empty is `required_missing`. A number outside its
  declared range is `out_of_range`. Ranges apply to mapped number fields in their native unit.
- A record with any finding is quarantined and not loaded. Other records still load.
- `schema_drift` and `integrity_lost` concern the whole batch, so a runnable profile must list
  them in `batch_stop`. A duplicate record key, an unreadable record locator or an identity profile
  that changes between pages loses integrity. The duplicate check includes quarantined rows with
  a readable key.
- `record_key_missing` and `time_invalid` stop the batch when listed and otherwise quarantine the
  record.
- `quarantine_limit` applies when more records are quarantined than the limit. Together with
  `volume_out_of_range`, it stops the batch when listed and otherwise makes the run `partial`
  with the condition recorded. A listing that ended early is not checked against the expected
  volume.

- `classification_unknown` makes the run `partial` after loading: a claim names no concept of the
  [scheme of its field](object-identity.md#classifications), so the object gets no tag.
- `row_incomplete` makes the run `partial` after loading: a claim is stored, but a typed
  [space table](space-domain.md#writer) has no place for it. The log names the table, the source
  record or object, and the fields.

A stopped batch ends `failed` with `integrity_lost`, or `schema_drift`, and loads nothing. A
quarantine-only run advances the checkpoint, because every record of the snapshot was processed.
The attempt stores `quarantine_count`; `reject_count` stays 0 because the engine quarantines
instead of rejecting. The full report is written to
`$DATA_DIR/ingestion/<run-id>/quality-<attempt>.json`. It lists each quarantined record's JSON
Pointer, archive record ID and findings by rule and native field. It contains no native values,
so a reviewer opens the evidence in the raw archive. The summary also counts unit conversions
and concept mapping types, and the engine logs them.

A record can also stay out because of an identity change of its object. The other records load, the
run is `partial`, and the report lists the record like a quarantined one. It does not count for
`quarantine_limit`, which is checked before the load.

| Rule | The record | It loads again when |
| --- | --- | --- |
| `object_retired` | belongs to a retired object | the object is restored |

The identity journal records each left-out observation as a match with the decision `left_out`, so a
rebuild leaves out the same records at the same place. When the object takes the record again, the
next fetch loads it although the page did not change, and sends no conditional headers. A replay of
the last loaded batch loads it too, and a replay of an earlier batch stays `skipped`. The code is
`kn.engine.decisions`, `kn.identity.matching.former` and `_completes` in `kn.engine.snapshot`. The
checks are `tests/engine/test_retired_records.py` and `tests/identity/test_former_objects.py`.

After a load, the engine refreshes the canonical fact history of each touched subject whose field
declares a `kn.updatePolicy` in the registered contracts, using the
[fact projection](evidence-model.md#fact-projection) and applied review decisions.

## Pagination

`access.pagination` declares how the endpoint pages. `next_link` and `cursor` read the dotted
`response_field` of each JSON page. `cursor` sends its value as `parameter`. `page` and `offset`
send `parameter`, with `page_size_parameter` and `page_size` when declared, and stop at an empty
page or a page shorter than `page_size`. A next link resolves against the current page and must
keep the endpoint's origin, so credentials and robots checks never move to another host. Paged
profiles cannot use conditional requests.

An absent continuation field, null, or an empty string ends a listing. If a dotted field crosses
a non-null scalar or array, the cursor is unreadable. The run loads the readable records as
`partial` with `payload_invalid` and keeps the checkpoint. Replay applies the same check.
If a later response declares a compression format its bytes cannot decode, the archive retains
the earlier pages. The live run records the decoding error. Offline replay sees the retained
prefix ending with a continuation and reports `integrity_lost`.

All pages of a run share one fetcher, its robots rules, request budget and deadline. Each page is
archived as `page-0001`, `page-0002` and so on in the run's one `snapshot` batch, at most 256
pages. If a later page fails, its fetch is refused, its body cannot be read, its next link
leaves the origin or repeats, or the budget or page limit ends the listing, then the batch keeps
the pages before it. Those pages load and the run ends `partial` with that error code. The
checkpoint stays where it was. The checkpoint token of a paged snapshot is a digest of its ordered
page digests. Replay derives completeness from the retained pages alone: a last page that still
names a next page reports `integrity_lost` for a listing whose transport failure left no capture.

Manual [authorized samples](source-management.md#sampling-authorization) use the same HTTP
acquisition and archive path with a separate decision budget and attempt namespace.

## Local prefetched packages

An enabled `bulk_file` source runs with `kn source run <profile>`. Set the profile's
`location_env` variable to a local directory or ZIP. Unset, the runner uses
`$DATA_DIR/<default_directory>`. Set `access.package.input` to `staged` to read the verified
stage for that location and source. The default, `direct`, reads the supplied package.
The [SATCOM Make targets](data-contracts.md#satcom-package-locations-and-staging) can prepare
a stage.

A CSV profile pins the registered dataset contract ID, version and digest, lists each member
and its ordered headers, and declares the delimiter, quote character and UTF-8 encoding.
Files are required unless an entry sets `required: false`. CSV profiles refuse unlisted
members by default. Manifest-driven adapters such as [books](book-sources.md) validate their
dynamic members through the adapter.

The runner archives one ZIP blob with the exact member bytes and replay options under
`$KN_RAW_ARCHIVE_DIR/captures/<domain>/<source-id>/<run-id>/snapshot/`. Its snapshot hash
covers all member paths and bytes. ZIP repacking preserves the hash. Repeated CSV snapshots
under the same profile and code return `not_modified` after verifying the retained blob.
The relational loader writes the typed projection plus `system.dataset_imports`,
`system.dataset_files` and `system.dataset_rows` in one transaction. All three shared
tables use `source_id` and `import_id`. Raw rows store the original cell strings as JSON.
Source formulas and supplied scripts are inert data.

An adapter writes database rows only. It returns a report to the engine, which stores it under
`$DATA_DIR/package-reports/<domain>/<source-slug>/<archive-run-id>/`. A review item that a load opens
names its capture. The sweep can then remove both when only a tombstone is left.

To add a CSV dataset, register an ODCS contract and provide an installed adapter in its
domain. The shared `csv_adapter` maps `<table>.csv` to the table marked `kn.csv` and
supplies `dataset_source_id` and `import_id` as typed key fields. Its contract declares
a versioned source profile such as `gauges-csv/1`. Existing SATCOM keys are preserved
by its domain adapter.

`kn source replay <profile> --archive-run-id <run-id>` verifies and opens the retained
package. Development rebuild restores committed package projections and checkpoints before
applying verification decisions, without the original location or stage. Packages with missing
or unlisted files, wrong ordered headers, invalid rows, or damaged blobs fail before projection.
The [acceptance record](../records/0071-ingestion-engine-prefetched-dataset-method.md)
covers SATCOM, a synthetic CSV dataset, and the existing book fixture.

### Packages that were loaded

A package is archived before its load, so the archive also keeps one whose load failed.
`loaded-packages/<domain>/<source-id>.json` in the archive root names the archive runs whose package
was loaded (`kn.engine.packages.loaded`). A rebuild follows it for CSV and book packages:

- A package that the file does not name is left out, also when it was the first one of its source. It
  is not read, so one that ends with `schema_drift` stops no rebuild. `kn source replay` can still load
  it, and the replay is still `skipped` when the source showed another package later.
- A run writes the name before the load commits, and takes it back when the database refuses the
  commit. When the process stops in between, the next run completes the package.
- Without the file, a rebuild loads every kept package of the source. One that the database refuses is
  left out with a warning, and its attempt ends `failed`.
- Each load adds every package that the database holds, so the next load after such a rebuild, or
  after the file was lost, writes the file again.
- An unreadable file stops a load with `integrity_lost` and a rebuild with the reason `loaded_packages`.
  Restore it from the backup. If there is none, delete it while the database is intact and load the
  next package before a rebuild.

`tests/engine/test_failed_package.py` and `tests/books/test_failed_book.py` compare two rebuilds with
the live database.

## HTTP acquisition

HTTPX issues GETs over verified TLS. Each target must use HTTPS and match an exact hostname
in `access.allowed_hosts`. The engine resolves the name, rejects nonpublic or mixed public
and nonpublic DNS answers, and connects to a vetted numeric address with the original
authority and TLS hostname. The transport disables proxies and cookies. Only
`redirect_policy: allowlisted` permits redirects. Each hop repeats the URL and address checks,
and the engine follows at most five redirects per chain.

The crawler identifies itself as `KNEventHorizon` and evaluates `robots.txt` before requesting
data from each origin. An origin is the scheme, hostname, and port. A 404 or 410 means no
robots rules. A refusal, invalid response, or unreachable robots file prevents data requests
to that origin. The engine checks rules against the request path and query, uses the longest
matching rule, and allows on ties. Robots rules are reused within the acquisition only.
[RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html)

- `request_budget.max_requests` counts every outgoing reservation in a logical run, including
  robots, redirects, and retries. A two-request budget covers robots and one successful GET
  on a single origin. `timeout_seconds` bounds the acquisition's time for requests and waits. A page
  that was read before the time ended is kept, also when the time ends while its bytes are counted or
  the connection closes. No request follows it.
- A body is complete when its declared length was read. What happens to the connection afterwards, such
  as a reset, does not matter. A connection that ends inside the body, or that ends a body without
  a declared length by a reset, fails the fetch. When a response is chunked, only its chunks count.
- Each network error is logged with the class of the error and of its cause, for example
  `ReadError, caused by ConnectionResetError`, and `TimeoutError` when the time ended. The line
  holds no address, host or header. Set `LOG_LEVEL=WARNING` to see it. `transient_network` without
  such a line comes from a retryable HTTP status. `tests/engine/test_http_interruptions.py` checks
  these rules.
- `rate_limit` is a source-wide sliding window in PostgreSQL, shared by consecutive runs.
  A new attempt refuses a request if the window is still full. Once an attempt has issued a
  request, it can wait for the window within its timeout. The engine retries transient failures
  and 429 responses with bounded exponential jitter while time and request budget remain.
  It observes `Retry-After` on 429, 503 and redirects and records the cooldown before continuing.
- `max_response_bytes` limits each response body the engine reads. `max_decoded_bytes` limits
  the expanded payload. Snapshot limits are also capped at 16 MiB each. The engine accepts
  identity, gzip and zlib-wrapped deflate. It retains the wire bytes in WARC and decodes them
  within the same limit for live parsing and replay. A 200 data response must match an
  approved `content_types` entry. Transport-only responses, including 304, carry no retained
  body. Intermediate robots, redirect, and retry responses contribute usage without a WARC.
- `conditional_requests.etag` and `last_modified` use the applied checkpoint's retained
  validators for the same request URI, profile and code. A solicited 304 confirms freshness
  without advancing the checkpoint or creating claims. An unsolicited 304 is invalid.
  Replay skips a retained 304 because it carries no snapshot to load.
- `auth_env` names the variable holding a Bearer token. It is sent only to the initial data
  origin, including approved redirects within that origin. Robots and other origins receive
  no token. Archive redaction strips credential headers and secret query parameters, and a
  payload that echoes a known credential is refused. HTTP transport traces are suppressed
  during the exchange.

| Condition | Error code |
| --- | --- |
| URL or address denied, TLS refusal, robots disallow, or HTTP 403 | `permission_denied` |
| Rate window, active cooldown, or terminal HTTP 429 | `rate_limited` |
| Missing or invalid token, or HTTP 401 | `auth_failed` |
| Request budget or wire/decoded body limit exhausted | `budget_exhausted` |
| Content type or encoding refused, non-JSON response, or unsolicited 304 | `payload_invalid` |
| Connection or timeout failure, or retryable HTTP error after retries | `transient_network` |

## Retry and replay

The session lock covers registration, acquisition, and the load commit for one source and scope. An
HTTP run keeps one batch named `snapshot` under
`$KN_RAW_ARCHIVE_DIR/captures/<domain>/<source-id>/<run-id>/`. A fresh run retains a new response
even when its bytes match the checkpoint. Unchanged bytes under the same profile and code produce no
new identity events, claims, or revision, unless the page has a record that the last load left out
and that can load now.

After interruption, rerun the same command with the same profile and adapter version. The next
attempt resumes the logical run from the committed checkpoint. A finalized WARC batch supplies
the original capture and the resumed attempt makes zero requests. Identity recovery completes a
pending match before applying the remaining records. Claims, loaded batch, checkpoint and
successful outcome commit together. Each outgoing request is reserved in a separate
transaction before dispatch. An interruption between reservation and dispatch consumes the
reservation. Measured wire body bytes are written as chunks are read. The CLI and
`kn source status` report cumulative requests and measured bytes across the current
logical run's attempts. Attempt rows retain their individual counters.

Replay selects the original fetch run by ID and opens its committed manifest. It runs without
source transport and checks the profile digest and the digest of the engine and parser code.
Apply available batches
in capture order when restoring a new stream. An older capture cannot move a live checkpoint
backward.

A replay ends `skipped`, adds no claim and leaves the checkpoint when its batch is older than what the
source showed last. That is the last loaded batch, or a later fetch that found nothing new. Such a
fetch loads nothing, so its time is kept in `unchanged/<domain>/<source-id>.json` in the archive root
(`kn.engine.last_unchanged`):

- The file names the batch that was loaded last at that time. It counts until another batch is loaded.
- It outlives the capture of the unchanged page and a rebuild. A package run archives nothing when it
  finds nothing new, so no capture has that time.
- A replayed page that says nothing new counts as shown at its capture time. A later page whose load
  failed counts only once it is replayed, so replay failed pages in the order of their captures.
- Without the file, only the last loaded batch counts. An unreadable file stops a replay with
  `integrity_lost`, and the next unchanged fetch writes it again.

`tests/engine/test_unchanged_replay.py` and `tests/integration/test_inventree_replay.py` check this on
the HTTP, curated, package and InvenTree paths, also after a rebuild.

The fixture harness rebuilds the database with the same identity journal and compares
every restored claim and evidence field with the original load.

## Capture retention

Run `kn raw enforce-retention` with the configured archive and PostgreSQL database. The sweep
uses the current UTC time by default. `--at` accepts an ISO 8601 timestamp with a UTC offset
and refuses any other value with `withdrawal_input` before it reads the database.
A recorded `expires_at` at or before that cutoff causes a withdrawal with reason
`retention_expired`. A later reviewed rule can shorten the maximum age or end retention for a
source. The command processes captures fetched at or before the cutoff and records withdrawals
at the time of the sweep.

Pass a reviewed JSON policy with `--policy PATH` when applying source rules or physical deletion.
For example, this policy reduces retention for `space:example` to seven days and purges withdrawn
captures whose stored deletion scope is `space.example`.

```json
{
  "sources": {"space:example": {"retention_days": 7}},
  "purge_scopes": ["space.example"],
  "readmit": {"space.other": "2027-03-01T00:00:00Z"}
}
```

A source rule accepts `retention_days` from 0 to 36525, `withdraw: true` to end retention for the
source, and an optional reason code that defaults to `source_retention_ended`. Expiry from the
original capture remains binding. Scope names match exactly, and the same scope applies to a capture
and its revisits. The default policy withdraws expired captures logically. `readmit` names the
deletion scopes whose purged content can come back, each with the time from which a new capture
counts. A time without a UTC offset is refused with `retention_policy`.

A policy file also binds the runs after the sweep. The sweep writes the ended sources and the readmitted
scopes to `retention-rules.json` in the archive root. They stay in force until a sweep gets another
file. A sweep without `--policy` changes no rule, and a file without a rule ends it.

The command consumes reviewed decisions supplied by source management. Operators or their
orchestrator determine when to run it.

The command connects as the database administrator, because the loader cannot delete claims. It
reports new capture withdrawals and the number of newly marked claims. It matches claims by the
archive record ID of their evidence. It writes version 1 receipts to `claim-withdrawals/` before
publishing tombstones. A receipt holds the identity and the
[place](evidence-model.md#withdrawn-claims) of a claim and none of its content, and binds to the
archive record ID. A tombstone activates its receipts. The SQL projection records
`evidence_tombstoned` in `evidence.claim_evidence_status`, stores the places, deletes the claims,
confirmations and evidence of the capture, and selects the affected canonical facts again.
The sweep also completes an earlier one that stopped after its tombstones. It deletes the typed
rows, cells and file list of a withdrawn package, or lets them cite a kept capture that loaded the same
package. A kept capture whose load failed does not count, because a rebuild leaves it out.
It also deletes the review items that the load of a package opened (`review_items_deleted`) and its
[report](book-sources.md#withdraw-a-book).

A decision about a deleted claim, evidence record, package row or review item leaves the database with
it, as in a rebuild, and stays in its journal (`kn.review.deleted_rows`). When a new capture brings a
package row back under the same key, the load applies the decision again. An answered item about a fact
[keeps its decision](evidence-model.md#withdrawn-claims).

A sweep copies the receipts from the database, so the database has to know the claims that it takes
(`kn.engine.unknown_claims`). A command that would lose their places is refused with
`E_RAW_ARCHIVE`. The error names the capture, and the archive, the retention rules, the journal and
the database stay as they were (`tests/engine/test_unknown_claims.py`):

| Reason | Refused | What to do |
| --- | --- | --- |
| `claims_not_loaded` | A sweep that withdraws a capture whose claims the database does not know, or that finds one withdrawn. The database is empty or older than the identity journal, a load stopped, or the journal was lost and the database still holds its claims | Run the source again to complete a load that stopped. Otherwise rebuild the database |
| `claim_withdrawal_missing` | A rebuild with a tombstone whose claims have no receipt, as after an incomplete restore | Restore `claim-withdrawals/` from the backup |

A source run or a replay on such a database ends with the reason `earlier_claims_missing` when a record
needs its earlier claims. It stores no claim. Matches that it journaled before stay valid, and a rebuild
and the next run complete the load.

A load can make a claim that cites an earlier page of its record, when a late value arrives before
an empty statement. When that page is already withdrawn, the load writes the receipt and the place
and not the claim (`kn.engine.claim_withdrawals.leave_out`). It deletes nothing.

A run that waits for a sweep checks its captures again before it loads them. When one was withdrawn
after the run read it, the run ends `failed` with `integrity_lost` and stores nothing
(`tests/engine/test_concurrent_withdrawal.py`). The next run fetches the source again.

### The same content again

A value stays while one permitted capture of it is kept. The content of a withdrawn capture is not
known any more, so the next capture of it counts as new.

| Case | Result on the HTTP, curated and InvenTree paths |
| --- | --- |
| The only capture expired, and a run finds the same content | The run loads it. New claims cite the new capture and have their own keys |
| The capture of a value expired, and a later one repeated it | The first kept repeat [takes the place](evidence-model.md#withdrawn-claims) of the claim, during the sweep |
| The page did not change, so the later capture was archived and not loaded | The sweep loads the newest kept copy and reports it in `copies_loaded` |
| The same, and the redaction now refuses a kept capture of the source | The sweep loads no kept copy of this source and lists it in `sources_unread`. An older copy could bring back what the refused capture ended. [Withdraw it](raw-archive.md#boundaries) and fetch again |
| `withdraw: true` or `retention_days: 0` is in force for the source | A run is refused with `retentionEnded` before its first request. A load that the rule overtook ends `blocked` with `permission_denied` |
| The rule ended | The next run loads the content |
| The content was purged | It stays out. Each run ends `partial` with the condition `content_purged`, also when the page did not change. Other values of the page load |
| A rule readmits the scope | A capture from the stated time on brings the content back |

- A package has no claims, so the whole package is one content. The key of its capture names the
  snapshot, which the archive still knows after a purge. A purged package is not archived again.
- An InvenTree import that said nothing new is archived and not loaded. The sweep uses the newest
  kept one that states what a withdrawn import stated, also when the object was deleted or changed
  since. An import that is newer than every loaded one is loaded. An older one cannot follow them in
  the exchange ledger, so only its observations join the identity journal, with the actor
  `engine:retention-repeats`, and the values stand with its evidence
  (`kn.interchange.inventree.imports.repeated`). It changes no identity, binding or checkpoint.
- A record whose object a person retired stays out, as in every load.
- An InvenTree import with an update cursor lists a resource in full when one of its objects has no
  kept capture. An object that this complete listing lacks is gone, and the next run uses the cursor
  again ([reading](inventree-exchange.md#read-import)).
- The sweep skips the kept copies of a source while a run of it is open. The next sweep loads them.
- A load that withholds a claim writes its receipt with `withheld_at`. A rebuild follows the receipts
  and never decides again, so a rule that changed later does not change history.
- A rebuild leaves out a kept batch that no run loaded, because the identity journal does not name
  it. An archive without any history of the source is loaded as a whole.

`tests/engine/test_recapture.py`, `tests/engine/test_package_recapture.py`,
`tests/integration/test_inventree_recapture.py` and `tests/integration/test_inventree_unloaded.py`
check the cases against two rebuilds.

### Recovery

Development rebuild reapplies the receipts before replaying retained inputs. A retained
successor or confirmation can still reference a withdrawn claim key. In curated rebuild, batches
with a retained recipe replay their remaining observation files, and batches without a retained
recipe or observations are skipped. Retained captures still replay by ID through the archive.

Rerun the command at the same cutoff to repair interrupted SQL projection. The evidence that still
cites a withdrawn capture tells what is left to delete. It adds no durable
records when all work is complete. [Archive backup and restore](raw-archive.md#back-up-and-restore)
covers reapplying purges to restored bytes. `tests/engine/test_retention.py` checks a retained
successor and recovery after an interrupted database projection.

## Registered storage

The registered `kn.system.ingestion_state` version `1.0.0`
[ODCS contract](../../../contracts/core/system/ingestion-state.odcs.json) defines five tables in
the `system` schema. The development Alembic baseline installs them through the existing
registry. [Generated contract artifacts](../../../generated/contracts/kn.system.ingestion_state/docs/contract.md)
include PostgreSQL DDL and stable field IDs. All five tables use the shared external
[record and field verification projection](evidence-model.md#current-verification-reads).

## Run history and health

Every row belongs to a stream keyed by `(source_id, scope, cursor_namespace)`. The source ID is
domain-qualified and shared with the catalogue and raw archive. Scope is a stable source-local
identifier for the input being synchronized. Ordinary ingestion uses `live`. Backfills use the
namespace declared by the crawler and keep independent checkpoints.

| Table | Key within the stream | Meaning |
| --- | --- | --- |
| `source_run_attempts` | `run_id, attempt` | A logical run can have multiple one-based attempts. Each attempt carries its mode (`fetch` or `replay`), configuration and code digests, times, outcome, and measured health data. |
| `source_run_errors` | `run_id, attempt, error_no` | Ordered observations with one-based occurrence numbers, observation times, and the [standard source codes](source-management.md#error-codes-and-pagination). Repeated codes can have distinct occurrences. |
| `source_http_requests` | `run_id, attempt, request_no` | Outgoing GET reservations and retry cooldowns. The database clock supplies the reservation time used for source-wide throttling. |
| `source_loaded_batches` | `run_id, batch_id` | One applied batch per logical run across retries. It links to the writing attempt and the raw archive manifest. |
| `source_checkpoints` | `revision` | Ordered checkpoint advances. Each revision references a loaded batch in the same stream. |

An attempt has a start instant. Its finish instant and terminal status are both present or both
null. Null records an unfinished attempt, including one left open by interruption. A retry adds
an attempt under the same logical run ID. Terminal statuses are `success`, `partial`,
`not_modified`, `blocked`, `failed`, and `skipped`. If reviewed policy accepts incomplete or
invalid data as success, the writer supplies `incomplete_reason` as a reviewed reason identifier.

Health inputs include record, claim, reject and quarantine counts, received bytes, requests used
and their budget, and cursor lag in whole seconds at completion. Null represents an unmeasured
or inapplicable value. Zero represents a measured zero. Event timestamps are PostgreSQL
`timestamptz` instants. Writers supply offset-aware times. Occurrence numbers and checkpoint
revisions give stable order even when clocks tie. Monitoring derives last attempt, last success,
last error, and staleness from the history and crawler thresholds.

The stored archive run and batch IDs join the source ID and its domain prefix to form an
[archive BatchKey](raw-archive.md#commit-and-replay). A stream can apply that archive batch once.
A replay attempt can reference the original archive run even when its logical run ID differs.
Evidence resolves individual captures by their stable record or fetch IDs.

## Checkpoint transaction

`kn.engine.checkpoints.latest_checkpoint(connection, stream)` reads the highest revision visible
to the transaction. Revision zero represents an empty stream. Pass the revision used to select
the input range as `expected_revision` to `advance_checkpoint`. A stale or competing writer gets
`CheckpointConflict` and must roll back its load and reread the stream before retrying. A revision
links to exactly one applied batch, and a batch can advance its stream once.

The loader applies the records and claims, registers the loaded batch, and appends any checkpoint
in one caller-owned PostgreSQL transaction. The deferred batch and attempt references must resolve
at commit. A rollback leaves the previous checkpoint visible and the committed archive available
to reuse. Partial work can be applied without a checkpoint. The caller determines whether the
batch completes a contiguous prefix and verifies the archive reference through the archive API.

`snapshot_hash` uses a lowercase SHA-256 digest. `id_range` uses an opaque source position
represented as nonempty text. Keep source keys and cursor positions free of credentials.
`updated_since` and `window` use offset-aware watermarks normalized to UTC. A window watermark is
the exclusive end of the processed interval before applying the configured overlap for the next
read. The writer rejects backward time watermarks and strategy changes within a stream. Source
ordering for opaque positions follows the crawler's cursor strategy.

## Verification

`make ci` checks vocabulary parity with the crawler schema and compares the compiled artifacts
byte for byte. `make test-integration` exercises duplicate keys, invalid outcomes, foreign keys,
backfill isolation, stale writers, actual concurrent advances, and rollback of claims, batch and
checkpoint together. The rollback fixture then reuses the retained archive on retry.

`make model-baseline` replays interrupted and retried fixture attempts, their errors, the linked
archive batch and checkpoint through two development rebuilds. It compares every field in the
registered subset.

The [engine fixture suite](../../../tests/engine/test_snapshot.py) exercises the operator commands
over loopback HTTPS and a disposable PostgreSQL database. It uses OpenSSL 3 to create an
ephemeral test certificate. The synthetic
[profile](../../../domains/fixture/snapshot.yaml) and
[payload](../../../tests/fixtures/fixture/snapshot.json) run only in that harness.
The fixture injects a loopback address at the resolver boundary and verifies its own TLS
certificate against the configured hostname. With the local database running, use
`make ci-local` or run the engine suite directly after loading the test environment.

```bash
source scripts/shared/common.sh && kn_load_env && kn_db_test_env
.venv/bin/python -m pytest tests/engine tests/integration/test_ingestion_state.py
```

The [mapping fixture suite](../../../tests/engine/test_mapped_run.py) and the
[paged fixture suite](../../../tests/engine/test_paged_run.py) run the
[mapped parser](../../../domains/fixture/mapped_fixture.py) through the same harness. They cover
quarantine, each batch-stop condition, unmapped codes, unit conversion, relations, fact
projection, complete and partial pagination, and replay after a rebuild. Network-free unit tests
in `tests/engine/test_mapping.py`, `test_mapping_admission.py`, `test_quality.py` and
`test_pagination.py` cover every mapping type, admission refusal, quality condition and paging
strategy.

`tests/engine/test_http_fetch.py` checks hostile responses, redirects, conditional requests and
credential redaction. `tests/engine/test_http_usage.py` checks request accounting.
[Source status](source-management.md#source-health-and-freshness) derives operator health from these
tables, including committed checkpoint lag and the last fetch confirmation.

## Acquisition design

KN handles DNS checks, address pinning, redirects, robots rules, request budgets, retries, archive
capture and checkpoint commits on one HTTP path. A second scheduler such as Scrapy or Crawlee would
duplicate those controls and need its own integration for replay and failure reporting.

The [planned acquisition work](../plan.md#source-auth-profiles) keeps login and token requests on
that transport and uses standalone `parsel` selectors on archived HTML. Reconsider a crawler
framework only if a reviewed source needs broader discovery than KN can handle within its budget.

## Known limitations

Each entry names the open task that owns it.

- The HTTP runner sends one reviewed `GET` endpoint with an optional Bearer token, and it disables
  cookies. API keys and OAuth 2.0 client credentials (`source-auth-profiles`), login with the
  owner's account (`source-login-profiles`), requests per key (`keyed-request-templates`) and
  permitted HTML pages (`html-page-acquisition`) are planned.
- A changed mapping or parser does not reach archived captures. `kn source replay` under another
  configuration or code digest ends `failed` with `integrity_lost`, and a rebuild keeps the mapping
  of the capture without a report. Only a new fetch loads the change. With `version_field` a new
  fetch of the same record version also fails, with `E_INPUT` and no reason, and so does a rebuild
  whose parser reads another value. The planned task `archive-reinterpretation` owns this.
- No path downloads a document or a bulk dataset into the archive. The planned task
  `permitted-file-capture` owns this.
- A record that the matcher sends to identity review blocks the whole batch, and the run offers no
  review item. The planned task `engine-identity-decisions` owns this.
- A relation whose target has no single current object is left unstated, and each run that reads it
  ends `partial` with `relation_unresolved`. In an observation it is stated as `cannot_verify` with
  the key that the source gave, so new values never join the object of an earlier version. An object
  that a person retired is still named. After the
  target arrives, the relation loads only with a new version of its record, or with the next changed
  page of a source without `version_field`. The planned task `late-relation-targets` owns this.
- Mapped codes produce concept-valued claims, and the engine trusts the concept ID in the reviewed
  mapping. A source that needs reviewable entity tags has to resolve the target vocabulary and keep
  the source locator. The planned task `microelectronics-source-cordis` carries that fixture and its
  rebuild gate.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- The HTTP entry point loads one snapshot, paged or not. The source tasks that need `updated_since`,
  `id_range` or `window` cursors or query watches add them.
- A claim does not store the SKOS mapping type of the code that produced its concept. The
  reviewed configuration binds it through the capture's configuration digest, and each run
  counts the types it used. Reopen when a consumer needs the type per claim.
- Relations load as object values on the relation field. The engine does not open
  `relation_assertions` rows. Reopen when a consumer reads relation assertions.
- Identifiers below `authoritative` are refused, because the identity registry matches only
  authoritative keys. Map them as `identity_attributes`.
- A duplicate record key across pages stops the batch, even when offset pagination shifted under
  concurrent source changes.
