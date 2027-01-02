# Source Management

A [development rebuild or upgrade](data-contracts/rebuild.md) loads the reviewed source catalogue
into `system.source_catalogue`. The proposal snapshots contribute 37 space, 65 microelectronics, and
17 GDELT candidates with unverified access notes. The domain lifecycle files register additional
sources and apply reviewed state changes. They also hold 43 space candidates for
[engineering references](../../design/domains/space-engineering.md#sources) and
[current technology](../../design/domains/space-technology.md#sources-of-current-facts). An agent
registered them with the check result of each page and without any approval. Their `knowledge_role`
says what each may be used for. The microelectronics registry adds seven such candidates: one
manufacturer and six official policy publications. An agent can only open an investigation, as it
did for the 24 sources of the [open source review](microelectronics-domain.md#source-dossiers). The
space registry includes the
[owner-approved SATCOM package](data-contracts.md#source-preservation-and-import) as an enabled,
operator-initiated source. The microelectronics registry includes the owner's
`microelectronics:vl-itree` InvenTree instance as an enabled, operator-initiated source
([record 0114](../records/0114-inventree-exchange-vl-itree-read-acceptance.md)). Running a source
requires a separately validated crawler profile and a matching deployed decision for enablement or
bounded sampling.

## List sources

Run `source scripts/shared/common.sh && kn_load_env` for the [reader login](runtime-platform.md#schemas-and-roles).

```bash
kn source list
kn --json source list
```

The command can connect as a login with the `kn_system_reader` role. It lists sources by domain,
then by original worksheet row, then by qualified ID for registrations without a worksheet
row. The headings, lifecycle labels, and access status use English. Names and cadence retain
the source text. The text listing includes the latest decision and any rejection reason, plus
the registration review for a non-proposal source.

Each JSON entry includes the catalogue ID, domain, nullable original ID, label, priority,
cadence, structured access notes, access verification status, and lifecycle state.
`lifecycle_decision` holds the latest decision's state, approver, reference, and date, with
`reason` and `profile` when supplied. It is `null` for a candidate without decisions.
`registration` holds the approver, reference, and date of a non-proposal registration and is
`null` for a proposal row.

## Source health and freshness

Use the deployed database and the crawler profile for the source you want to inspect. These
examples read the candidate referenced by the HTTP fixture. The `kn_system_reader` role can run
these commands.

```bash
kn source status tests/sources/fixtures/config/http.yaml
kn --json source status tests/sources/fixtures/config/http.yaml
```

Status reads one stream. It defaults to scope `default` and namespace `live`. Use
`--scope SCOPE` for another scope and `--backfill` for the profile's backfill namespace.
The command reads the deployed catalogue and the
[registered history and checkpoint tables](ingestion-engine.md#run-history-and-health) in one
query. It works for paused and other catalogue states. It validates the profile and uses its
monitoring settings without opening the archive, invoking adapters, or reading enablement
evidence files. An invalid profile or an ID absent from the deployed catalogue returns
`E_SOURCE_CONFIG`. A successful report exits zero for any health state.

| Field or group | Meaning |
| --- | --- |
| `lifecycle_state`, `state` | Current catalogue state and latest run attempt outcome. `never_run` means no attempt exists and `unfinished` means the latest attempt has no terminal outcome. Within a logical run, the highest attempt number wins. Across runs, start time and then run ID determine order. |
| `last_attempt_at`, `last_success_at` | Latest attempt's start and most recent `success` finish time, including replay. JSON also gives the latest attempt's run ID, number, mode and finish time. All times use UTC. |
| `last_confirmed_at`, `stale` | A fetch ending in `success` or `not_modified` confirms freshness at its finish time. A stream is stale before its first confirmation or when the confirmation age exceeds `schedule.freshness_seconds`. Without that value, the threshold is twice the longest gap between consecutive scheduled runs, so `0 */2 * * *` gives 14,400 seconds and `0 6 * * 1-5` gives six days. `freshness_threshold_seconds` reports the value used. A future confirmation has zero age until the clock catches up. |
| `consecutive_failures`, `failing` | The streak counts `partial`, `blocked` and `failed` fetch outcomes since the latest confirmed fetch. The failing flag turns on at the configured `monitoring.alert_thresholds.consecutive_failures`. |
| Counts, bytes, and requests | Record, claim, reject and quarantine counts, bytes received, and requests used and budget come from the latest attempt. JSON uses `null` for unmeasured figures and keeps a measured zero. English text displays missing values as `unknown`. |
| `checkpoint_revision`, `cursor_lag_seconds` | The greatest committed checkpoint revision, or zero before the first. For a time watermark, lag is elapsed whole seconds, clamped to zero for a future watermark. Otherwise status uses the latest attempt's stored lag when present. |
| `last_error_code` | Latest recorded error observation for the stream, even after a later error-free run. Observation time orders errors; run ID, attempt and occurrence number break ties. |

An operator-initiated profile sets `schedule.manual: true` and an explicit positive
`schedule.freshness_seconds`. Cron and manual schedules are mutually exclusive. UTC applies to
both.

The stable JSON result is under `source_status`. The operations mart can consume that row or use
`kn.sources.status.read_source_status(connection, stream, policy)` with
`kn.sources.status.monitoring_policy(config)` for the same crawler thresholds.
The planned [analytics project](../plan.md#analytics-project) owns materialization. Status evaluates
only the stale and consecutive-failure thresholds. `monitoring.freshness_sla_seconds` and the
reject, quarantine and cursor-lag alert thresholds are declarations for that mart.

## Reviewed inputs and identifiers

The [ODCS contract](../../../contracts/core/system/source-catalogue.odcs.json) deploys beside
system governance. Its eight lifecycle values are `candidate`, `investigating`,
`sampling_authorized`, `approved`, `enabled`, `paused`, `retired`, and `rejected`.

Each `domains/<domain>/seeds/sources.json` points to the packaged reviewed snapshot.
Microelectronics uses exact native IDs such as `microelectronics:D01`. Space and GDELT
use the original worksheet row number as a fixed local ID, such as `space:row-4` or
`gdelt:row-5`, with a null `original_id`. These keys stay fixed when listing or ordering
changes. Preserve each assigned key when adding a later proposal version. Every row retains
its workbook name, SHA-256, sheet name, row number, and every original cell. Coverage,
watchlist, and ingestion-order guidance sheets stay with their original proposals.

Proposal access statements, including source-provided review labels, remain unverified metadata.
A [human verification decision](evidence-model.md) requires an authorized actor and an exact
target and version. Proposal priority `P0`, `P1`, or `P2` is an investigation priority.

The reviewed [source rank policy](../../../contracts/core/policies/source-ranks.yaml) holds
the `owner_entered` override for `microelectronics:vl-itree`. Each override has an exact
qualified `source_id`, a [rank class](../../design/spec.md#update-policy) in `rank`, and an
optional `field_group`.
Deployment refuses unknown IDs, invalid classes, and duplicate scopes against the full catalogue.
[Canonical selection](evidence-model.md#canonical-selection) resolves a `field_group` as a stable
field ID prefix at a dot boundary; the longest matching group wins over a source-wide override.

## Reviewed lifecycle registry

Edit `domains/<domain>/seeds/source-lifecycle.yaml` through Git review. Each domain path links
to its packaged manifest in `src/kn/sources/resources/`. The format is
`kn.source-catalogue.lifecycle.v1` with top-level `registrations` and `decisions` lists.

- To register a source outside the proposals, add a unique `source_id` qualified by the
  manifest's domain, plus `label`, investigation `priority` (`P0`, `P1`, or `P2`), and
  `cadence`. Optional `access_notes` is a mapping of provisional text notes. Proposal
  provenance is null for these rows. Preserve proposal identifiers and their cells.
- Each registration or decision records `approver`, `reference`, and `date` in
  `YYYY-MM-DD` format. Each decision names the exact `source_id` and destination `state`.
  Append decisions for a source in date order. File order breaks same-day ties, and a
  registered source's first decision can be on or after its registration date.
- A rejection requires a nonempty single-line `reason`. An enablement decision requires
  `profile`, a checkout-relative YAML or JSON document. Deploy from the checkout when a
  source is enabled. The current enabled decision's profile must have the same source ID,
  approver and reference, declare `approval.state: enabled`, and pass crawler and evidence
  validation. Earlier enablement decisions retain their original profile paths in history.

Every source enters as a candidate. These transitions cover investigation, authorization,
approval, suspension, and closure.

| From | Allowed next state |
| --- | --- |
| `candidate` | `investigating`, `rejected`, `retired` |
| `investigating` | `sampling_authorized`, `approved`, `rejected`, `retired` |
| `sampling_authorized` | `investigating`, `approved`, `rejected`, `retired` |
| `approved` | `enabled`, `paused`, `rejected`, `retired` |
| `enabled` | `paused`, `retired` |
| `paused` | `investigating`, `approved`, `enabled`, `rejected`, `retired` |
| `retired`, `rejected` | Terminal |

Run `kn db upgrade` to apply new decisions in place. Repeating the upgrade with the same
reviewed inputs preserves the rows. Upgrade refuses deleted catalogue IDs, rewrites of
deployed decision history, and conflicting seed metadata. An explicit development rebuild
projects the complete history from the reviewed inputs. Either operation rolls back on a
validation failure. The catalogue stores the full ordered decision history alongside the
current state.

Registry refusals use `E_CONTRACT` with a location and a stable rule. Unknown or wrong-domain
IDs use `sourceId`, disallowed transitions use `lifecycleTransition`, missing rejection
reasons use `rejectionReason`, and a disabled crawler profile for the current enabled
decision uses `enabledState`. Invalid profile paths and mismatched approvals use
`lifecycleProfile` and `lifecycleApproval`. A stale or rewritten deployment history uses
`lifecycleHistory`.

## Validate crawler configurations

```bash
kn source validate tests/sources/fixtures/config/http.yaml
kn source validate tests/sources/fixtures/config/curated.yaml
kn --json source validate tests/sources/fixtures/config/adapter.yaml
```

The command reads one YAML or JSON configuration and returns `source_id`, `state`, and
`status: valid`.
An invalid configuration exits with status 1. JSON errors contain `E_SOURCE_CONFIG`, a
JSON Pointer prefixed by `$`, a rule, and a hint. Diagnostics omit input values. Start from the
[crawler configuration template](../../guide/templates/source-crawler-config.yaml), which
validates as a candidate HTTP JSON profile and names every property the
[version 1 JSON Schema](../../../src/kn/sources/config/crawler.schema.json) can require outside
counterpart instance profiles. A lightweight test keeps the template valid and complete.
Keep each domain's reviewed configuration under `domains/<domain>/sources/<source-id>.yaml`.
The validator works offline using the packaged schema and reviewed catalogue.

| Block | Version 1 declaration |
| --- | --- |
| `identity` | Exact qualified `source_id`, bilingual labels and owner. Drafts can use a proposed qualified ID. Enablement requires an ID in the reviewed catalogue. |
| `access` | Method, endpoints and controls, plus the matching file, watch, or adapter profile where applicable. |
| `schedule` | Five-field numeric cron in UTC, or [operator-initiated runs](#source-health-and-freshness) with `manual: true` and explicit freshness. Cron supports ranges, lists and steps on wildcards or ranges. Restrict either the day of month or the day of week (`cronDays`). The expression must match at least one calendar date (`cronNeverRuns`). Set `freshness_seconds` to override the cron default of twice the longest gap between runs. |
| `cursor` | `snapshot_hash`, `updated_since`, `id_range`, or `window`, with the fields and overlap required by the strategy, and a backfill namespace distinct from `live`. |
| `raw` | `warc` or `blob`, retention in days (at most 36,525, like the reviewed rights retention) and redistribution policy. |
| `parse` | `kn.domains.<domain>.<module>:<function>`, native schema or codebook edition, and a SHA-256 schema fingerprint. Validation checks the names against the profile and its owning domain. |
| `mapping` | Ordered native `record_key` fields and optional `version_field`. Field mappings name contract field IDs, an optional `type`, `unit`, `cardinality` and `revision_kind`. Optional mappings cover native codes, classes, relations, identifiers, identity attributes and time semantics. Keep native codes such as `"001"` quoted. The engine applies them as described in [mapping rules](ingestion-engine.md#mapping-rules). |
| `quality` | Required native fields, numeric ranges, expected volume, quarantine limit and batch-stop conditions, applied as described in [quality rules](ingestion-engine.md#quality-rules). |
| `errors` | Distinct HTTP status or parser signal conditions, each with a standard error code and its assigned retry class. |
| `monitoring` | Freshness SLA, alert thresholds and expected record counts. |
| `rights`, `approval`, `verification` | Permission and review, lifecycle and approval reference, and evidence paths for enablement. |
| `exchange` | Counterpart direction, field ownership as `{resource, field_id, owner}` with owner `kn` or `counterpart`, and export profile and write approval when the direction includes export. |

HTTP JSON, CSV, XML, feed, permitted HTML and remote bulk profiles declare HTTPS endpoints,
exact DNS hosts, redirect policy, request and byte limits, a timeout of at most 3,600 seconds,
rate limits, content types and conditional requests. Use `auth_env` for the credential alias and
`secret_query_parameters` to declare names for redaction. Endpoints containing a declared
secret parameter or a recognized credential field such as `api_key` fail validation.

- `curated_file` declares the directory under the domain's `curation` tree and which fields
  contain the cited URI, capture time and curator.
- `bulk_file` with `access.package` declares a location variable, a default path under
  `DATA_DIR`, a versioned dataset contract, expected files and CSV headers and dialect, and
  unpacking limits. The location variable selects a local directory or ZIP. A package
  can require a verified stage with `input: staged`. Entries can declare optional files
  with `required: false`. [Local package execution](ingestion-engine.md#local-prefetched-packages)
  describes the validation and archive rules.
- `http_json` with `access.watches` declares bilingual query aliases, owner, purpose, lookback,
  split floor and result cap. These profiles require a window cursor.
- `adapter_api` declares the reviewed `inventree` adapter, the time zone of its server, resource
  allowlist, `limit` pagination
  and, for a private CA, its SHA-256 fingerprint `ca_sha256`. The [instance profile
  template](../../guide/templates/inventree-instance.yaml) shows the blocks. InvenTree raw data is
  private by default. An export policy that permits sharing requires an owner export approval
  reference. An enabled instance profile runs through `kn source run`; the
  [read import](inventree-exchange.md#read-import) lists what it also requires.

### Sampling authorization

Set `approval.state: sampling_authorized` and record the owner's `approver` and `reference`.
The deployed catalogue must carry the matching current decision. Add `approval.sampling`
with `endpoints` (exact approved HTTPS URLs), `max_requests`, `max_bytes` and `expires_at`
(a timestamp with a UTC offset). Record granted permission and set raw redistribution to
`forbidden`. Apply the reviewed lifecycle decision with `kn db upgrade`.

Run `kn --json source run <profile>` manually. Sampling supports a single `http_json` endpoint
with a `snapshot_hash` cursor and WARC storage. The fetch uses the profile's HTTP controls
and includes the endpoint origin's `/robots.txt` check. Redirects and conditional requests
are disabled for sampling. The request allowance includes robots checks and retries. The
byte allowance counts accepted encoded response-body bytes, including robots, across all
runs under the decision. Per-response encoded and decoded size limits still apply. The
engine checks expiry at admission and before each request. Expiry also bounds the fetch timeout.

Budget state lives in `$KN_RAW_ARCHIVE_DIR/sampling-budget.sqlite3`. Keep that file with the
archive when backing up or moving storage. The budget survives a database rebuild. Each
request is charged before the exchange and reserves its available body allowance. The
engine releases unused bytes when the exchange closes. A process interruption can leave
that reservation charged. Changing the authorization, access, raw or rights controls after
the first reservation requires a new reviewed reference.

The JSON result reports `archive_run_id`, `archive_batch_id`, `archive_record_id`,
`requests_used` and `bytes_received` for the investigation report. Sampling stores
attempts in a separate cursor namespace and archives the response without invoking the
parser, loading records or updating the live checkpoint. Engine replay is for enabled
snapshots. Scheduling requires enablement. A spent allowance produces `budget_exhausted`.
Missing fields produce `E_SOURCE_CONFIG` with rule `required`. Expiry and changes to an
existing decision use `samplingExpired` and `samplingDecisionChanged`.

### Enablement evidence

Use `approval.state: enabled` with an approver and an approval reference. The corresponding
rights review must record granted permission, reviewer, review timestamp with offset, licence,
export policy, retention, and a terms reference. Use an HTTPS `rights.terms_uri`, or use
`rights.terms_file` for a local prefetched package with a checked-in dossier. The dossier must
be a nonempty file inside the checkout. For a standalone profile, resolve the path from its
containing directory. Raw retention must fit within the review.
Raw redistribution must also fit the export policy. Both `owner_private` and `forbidden`
require `raw.redistribution: forbidden`. A restricted export policy permits forbidden or
restricted raw redistribution.

List nonempty fixture files in `verification.fixtures` and put a pytest JUnit XML report path
in `verification.test_report`. Use paths relative to the repository root or, for a standalone
configuration, its containing directory. The UTF-8 report must fit within 8 MiB and contain at
least one named test case and zero failures, errors or skips. Use a single `testsuite` or
a `testsuites` root with direct suite children. Each case belongs directly to its suite.
Review establishes which source and revision the report covers.

A successful draft validation reports its declared state, including `candidate`.
[Enabled runs and replay](ingestion-engine.md#run-and-replay-a-snapshot) require
both `approval.state: enabled` with passing evidence and an enabled decision in the deployed
catalogue with the same approver and reference. A paused source returns `E_SOURCE_CONFIG`
with the `catalogueState` rule before making any request.

### Error codes and pagination

| Code | Retry class | Meaning |
| --- | --- | --- |
| `transient_network` | `transient` | Temporary transport failure. |
| `rate_limited` | `rate_limit` | Throttled request (HTTP 429). Honor Retry-After within the run budget. |
| `auth_failed` | `permanent` | Credentials failed (HTTP 401). |
| `permission_denied` | `permanent` | Source refused access (HTTP 403). |
| `not_modified` | `none` | The conditional response reports unchanged content (HTTP 304). |
| `payload_invalid` | `permanent` | The response cannot be parsed as the expected format. |
| `schema_drift` | `permanent` | The native schema changed. |
| `integrity_lost` | `permanent` | Key, time or payload integrity failed. |
| `budget_exhausted` | `permanent` | This run has used up its approved budget. |

The schema owns the error vocabulary. Ingestion consumers can look up a retry class through
`kn.sources.config.schema.retry_class_for`. Only the transient and rate-limit classes are
retryable.

HTTP [pagination](ingestion-engine.md#pagination) runs through KN's archive-first fetch path. That
path captures every response, including malformed bodies, transient responses and partial pages,
before parsing or advancing pagination. dlt exposes response hooks and returns decoded pages with
response context. Using its REST client would require adapting that control flow to KN's archive
and request-budget ordering, so version 1 adds neither the dlt REST client nor its paginators.
Revisit standalone paginator reuse if the fetch implementation can exercise it against
archived-response fixtures while preserving that ordering. See the [dlt REST client API](https://dlthub.com/docs/api_reference/dlt/sources/helpers/rest_client/client).

The [raw archive design review](../records/0054-adhoc-raw-archive-storage-design.md) records how the
planned fetch path uses the existing `warc` and `blob` profile values and which measurements would
justify changing the fetch index backend.

## Onboard a source

The [onboarding guide](../../guide/source-onboarding.md) covers documentation review, bounded
sampling, investigation, fixtures, review, enablement approval, and scheduling. It provides
templates for the terms dossier, crawler configuration, investigation report, fixture
sanitization worksheet, and review checklist. Sampling and enablement each require a recorded
owner decision.

`make fixture-check` runs in `make ci` and scans regular UTF-8 files under directories named
`fixtures` anywhere in `tests/`. It refuses recognizable credentials, personal data patterns,
and files it cannot inspect. Diagnostics report locations and rule categories. The
[fixture procedure](../../guide/source-onboarding.md#4-build-and-sanitize-fixtures) lists the
formats and explains the manual review for rights and sensitive data.

## Verification

- `make ci` reconciles every seed against its original proposal row, validates malformed
  inputs and rank references, checks English and JSON CLI output, and detects generated-contract drift.
- `make ci` also runs the crawler fixtures, checks the declared retry class for every code, and
  exercises CLI diagnostics and enabled configurations with missing or failing evidence.
- The fixture check has regression cases for planted credentials and personal data, encodings,
  approved placeholders, and unscannable files.
- `make ci` measures the longest gap between scheduled runs, including weekday, month-end and
  leap-day schedules, refuses schedules that never run or restrict both day fields, and derives
  the default stale threshold without a database.
- `make test-integration` checks repeated PostgreSQL rebuilds, the reader role, and rollback
  on seed conflicts or unknown override IDs. The lifecycle tests compare all columns and listed
  states across two rebuilds, run the registered fixture, and check that applying a pause through
  upgrade prevents further requests. The [combined baseline](data-contracts/model-baseline.md)
  also compares all stored catalogue fields across two rebuilds.
- `tests/sources/test_status_policy.py` covers the freshness boundary. `tests/sources/test_cli.py`
  checks the operator commands and structured errors.
- `tests/engine/test_sampling.py` uses loopback requests to check expiry, scope, cumulative budgets
  and recovery of a committed capture after interruption.

The snapshot runner enforces the reviewed HTTP rate limit and robots rules. Source status
includes requests and measured response bytes across the latest logical run's attempts, including
interrupted attempts. See [HTTP acquisition and run accounting](ingestion-engine.md#http-acquisition).

[Development rebuild](ingestion-engine.md#rebuild-from-raw) restores committed batches after a
source is paused or retired. Its catalogue state still controls new source operations.

## Known limitations

Each entry names the open task that owns it.

- Status flags failures only when `monitoring.alert_thresholds.consecutive_failures` is set, and an
  unfinished attempt is not a failure. Such a stream turns stale after its threshold. The other
  declared thresholds have no effect yet. The planned task `space-analytics-marts` owns this.
- Version 1 has no request body or OAuth token exchange. A GraphQL source such as
  `microelectronics:C03` needs `keyed-request-templates`, and an OAuth source needs
  `source-auth-profiles`. Both add optional blocks, so existing profiles stay valid.

## Boundaries

KN intends these. It refuses or reports the case, or the entry states a cost or a fact of the
environment.

- A profile outside the enabled and sampling-authorized states validates with its schedule
  and reports its state.
  `kn source run` and `kn source replay` refuse it with `enabledState` before any request.
  [Flow generation](../plan.md#kestra-flow-generation) requires an enabled source with a cron
  schedule.
