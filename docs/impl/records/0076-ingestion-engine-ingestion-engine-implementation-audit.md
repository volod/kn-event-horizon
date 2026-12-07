# Ingestion engine implementation audit

## Work contract

```text
#### ingestion-engine-implementation-audit

Every source runs through the engine, so a defect in fetch safety, mapping, or replay would recur in
every source suite and every rebuild.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: [Rebuild from raw](current/ingestion-engine.md#rebuild-from-raw),
  [fragment claim split placement][fragment-placement-record], the group's accepted task records,
  and the [implementation audit](../guide/planning-workflow.md#implementation-audits) checks, including
  [authorized sampling](current/source-management.md#sampling-authorization).
- User-visible outcome: Every source runs on a verified, source-neutral engine. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: the TDD growth rule, with no source-specific branches in general engine
  code; allowlist, redirect, TLS, size, timeout, and rate-limit enforcement; retry and backoff with
  `Retry-After`; pagination end and a lost cursor; encoding and content-type detection; partial
  records and change sets; quality rule severities; citation checks on curated rows; replay and
  rebuild with identical claims; interruption and resume; throughput at the declared volume. Fixes
  only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/engine/`, `src/kn/db/`, `domains/fixture/`, `tests/engine/`,
  `tests/integration/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Run
  every source suite and a rebuild from the fixture archive. Plant a redirect to a host outside the
  allowlist, an oversized body, a mislabeled encoding, a lost cursor, and a run stopped midway.
- Acceptance gates: Each planted fetch hazard is refused or recovered as the specification states. A
  rebuild reproduces every claim. No engine module branches on a source ID. Every finding has a
  severity, evidence, and a disposition, no `blocker` is accepted, and every fix starts from a
  failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/ingestion-engine.md` listed in the [areas index](current.md#areas).
```

## Findings

| ID | Severity | Evidence and affected consumer | Owner and disposition |
| --- | --- | --- | --- |
| IEA-01 | major | In the paged CLI fixture, the declared path `paging.cursor` crossed a string. The live run returned `success` for two records. A consumer following the checkpoint could miss the rest of the listing. | Ingestion engine. Fixed path traversal in the shared pagination reader. Readable rows load as partial and replay retains the checkpoint. |
| IEA-02 | major | The mapped CLI fixture supplied the same key twice with an unreadable mass on the second row. The command exited 0. Quarantining a row removed its key from the batch integrity check. | Ingestion engine. Fixed by carrying readable keys through mapping failures and checking them across the entire batch before loading. |
| IEA-03 | major | With a valid first page and a second page mislabeled as gzip, `kn source run` exited 1. Archive validation discarded the first page with the invalid response. | Ingestion engine. Fixed by decoding each paged response within the acquisition failure handler before yielding its wire bytes to the atomic archive writer. A decoder refusal preserves the valid prefix. |
| IEA-04 | minor | `mapping.values.typed_value` emits a concept-valued claim for a mapped code. The mapping carries a reviewed ID but has no entity-tag proposal or vocabulary lookup. CORDIS needs reviewable tag candidates. | Microelectronics ELT. Scheduled feature in [microelectronics-source-cordis](../plan.md#microelectronics-source-cordis). The task gates its first source on a known and an unknown concept, evidence and offline rebuild. |
| IEA-05 | minor | Under a checkout-local pytest base directory, the catalogue rebuild failed with `evidenceFile`. Three profile and lifecycle unit tests reproduced the same path dependency. | Test infrastructure. Fixed the shared synthetic profile setup to create the project root markers alongside its evidence. All 19 targeted unit cases then passed with the same directory layout. |

## Audit checks

1. **Implementation validation.** `kn source run` handles authorized samples and enabled
   profiles. The other commands are `kn source replay`, `kn source status` and `kn db rebuild`.
   Tests use the approved local package and synthetic HTTP and curated inputs.
2. **Specification conformance.** Admission checks profile evidence and catalogue state before
   capture. The source lock, registered attempt, archive publication, parser fingerprint and
   mapping lead to one load transaction with the checkpoint. The snapshot, sampling, mapped,
   curated and prefetched suites exercise these boundaries through the CLI. A quarantined row
   can coexist with loaded claims. A lost key or changed schema prevents the load. Source status
   measures staleness from confirmation time while earlier claims remain readable. IEA-04 covers
   the outstanding tag consumer. Parser selection and acquisition permissions belong to onboarding.
3. **Design scope.** Source, scope and cursor namespace identify a stream. Archive batch and
   record IDs link claims to specific bytes and locators. Configuration and code digests distinguish
   revisions. Replay uses the retained profile, installed parser, identity journal and capture
   times. HTTP parsers return native records. Local packages use a registered adapter and the
   loader's transaction. The gauges and SATCOM fixtures exercise two datasets through the
   same package interface. The book fixture uses the same package and replay entry points.
4. **Corner cases.** HTTP fixtures cover disallowed redirects, certificate mismatch, robots,
   encoded and expanded limits, content type, encoding, deadlines, retry budgets and durable
   cooldown. Pagination covers end markers, repeated targets, expired cursors, malformed later
   pages and replay of a prefix. Mapping and tracker suites cover missing, empty, repeated and
   out-of-order inputs, units, time zones, field-level changes and Unicode originals. Curated
   fixtures check missing citations and attachment rights. Snapshot and state suites cover
   concurrent loads, interrupted fetches and rollback with a committed capture. Package fixtures
   enforce member paths, counts, bytes, headers and duplicate detection.
5. **Best practices.** The implementation uses existing error codes and record-level quality
   reporting. Logs and archive redaction have fixture checks. The three fixes share the same
   logic between source configurations. No new dependency or storage contract is required.
6. **Debt.** Searched `src/kn/engine` and `tests/engine` for source-name branches, TODOs, FIXMEs
   and skipped fixtures. Source comparisons bind stream identity, retained profile scope and
   adapter configuration. No literal source ID selects behavior in engine code. The new tests
   assert CLI outcomes, archive contents, persisted claims and checkpoint state. Existing
   [mapping limits](../current/ingestion-engine.md#known-limitations) and the identity submit
   benchmark [ISC-04](0058-ingestion-engine-ingestion-state-contracts.md#findings) retain their
   owners.

## Acceptance evidence

Accepted on 2026-12-06. All acceptance gates passed. No blocker remains.

Evidence is under `$DATA_DIR/ingestion/audit-0076-JUPaNIze/`. The two cases in `red.xml`
and the case in `encoding-red.xml` failed through the source CLI before the corresponding fixes.

### Member gates

| Accepted work | Current verification |
| --- | --- |
| [0058 state contracts](0058-ingestion-engine-ingestion-state-contracts.md) and [0059 skeleton](0059-ingestion-engine-engine-skeleton.md) | Ingestion state and snapshot suites, including concurrent advances, run registration, replay, rollback and the combined model baseline. |
| [0063 HTTP safety](0063-ingestion-engine-http-fetch-safety.md) and [0065 sampling](0065-source-management-source-sampling-admission.md) | HTTP fetch, policy, usage and authorized sample suites. Synthetic loopback HTTPS supplies the network responses. |
| [0068 mapping](0068-ingestion-engine-mapping-and-quality-rules.md) and [0069 curation](0069-ingestion-engine-curated-source-method.md) | Mapping, admission, quality, paged CLI, curated CLI, tracked projection and review refresh suites. |
| [0070 package locations](0070-ingestion-engine-dataset-package-locations.md) and [0071 prefetched datasets](0071-ingestion-engine-prefetched-dataset-method.md) | Directory, ZIP, staging, prefetched CLI, book and SATCOM suites, plus the supplied local packages. Google Drive was removed from the specification in revision `36c1cb6`. |
| [0073 retention](0073-ingestion-engine-capture-retention-enforcement.md) and [0074 rebuild](0074-ingestion-engine-rebuild-from-raw.md) | Archive, evidence, retention and combined raw rebuild fixtures, including missing input, tombstones, withdrawals, review reattachment and loss of the ledger. |
| [0075 fragment placement](0075-object-identity-fragment-claims-follow-splits.md) | Lineage and tracked projection fixtures exercise the identity split prerequisite. |

`make contract-compile seed-check skos-reference-check` compiled the current contracts,
reconciled 1,173 proposal rows and validated every SKOS export with Jena.
The ASTRA ZIP staged with the original snapshot `85755cbd...c4e53`. Validation returned
`E_INPUT` for its previously recorded directory layout. The approved enriched ZIP is the
source for the import and throughput check. Both ZIP checksums are in `package-sha256.txt`.

The combined `kn db rebuild` fixture restored 3,258 rows in 82 registered tables, including
5 claim rows. With the ledger present and after its removal, the ordered row-hash files were
byte-identical (SHA-256 `22c070f84469e1402d39671bd01dccdb62b7d5d9a36a88a4fbc0c78fcf28f338`).
The fixture forbids socket connections during both rebuilds and checks the next fetch.

### Throughput and package recovery

The mapped HTTP fixture loaded its configured upper bound of 50 records and wrote 50 claims in
4.75 seconds (10.5 records/s). The two HTTPS requests included the robots check. The approved
enriched SATCOM ZIP loaded 12,755 rows in 4.53 seconds (2,819 rows/s) through `kn source run`.
Both timings include the normal CLI operation on the development host. The SATCOM profile's
one-million-row quality ceiling and the target-host [performance gate](../plan.md#performance-gate)
are outside those measurements.

The SATCOM retry returned `not_modified`. All 34 archived members matched the supplied files
byte for byte. Two offline rebuilds matched the live projection hashes across 34 tables.
Explicit replay returned `skipped`, and the staged import returned `already_imported`.
The receipts, elapsed time and projection hashes are in `owner/`.

### Verification commands

From the checkout, load `scripts/shared/common.sh`, run `kn_load_env` and then
`kn_db_test_env` for the PostgreSQL checks. The audit used an isolated development database
and archive, with the local suites serialized to avoid competing role updates.

- `make ci` runs the lightweight tests and all required static checks. The database and heavy
  tests are the local phase of `make ci-local`. The audit ran the two phases with separate
  database environments. The local launcher and JUnit reports are in the evidence directory.
- `pytest tests/sources/test_lifecycle.py tests/engine/test_run_cli.py` with a base directory
  under the checkout reproduced the fixture path failure in `profile-red.xml`. The same
  selection passed all 19 cases in `profile-green.xml`.
- `pytest tests/engine/test_http_usage.py tests/engine/test_paged_run.py -k
  'resolution_timeout or lost_or_repeated_cursor'` passed three additional cases
  (`extra.xml`). The resolution deadline spent zero requests, and expired or repeated cursors
  loaded only the prefix without advancing the checkpoint.

The final `make ci` passed all checks and 1,699 lightweight tests. Its standard selection
deselected 233 local-only cases. The first local run passed 229 of 230 cases, including the
identity timing benchmark. It exposed IEA-05 in the catalogue rebuild. Three additional
deadline and cursor cases were collected for the final local run.

The final local phase passed all 233 cases, with zero skips, failures or errors
(`final/local.xml`). This includes the corrected catalogue rebuild and the identity scale
benchmark. The subsequent SKOS check passed every export. The final Markdown, link, plan
integrity and diff checks passed.

## Handoff

The plan moved from 105 to 104 tasks, with 92 agent tasks (previously 93), 12 human tasks
and 55 agent tasks with human prerequisites. The ingestion engine is marked shipped.
The book package, interchange, InvenTree, space, GDELT, microelectronics and operations
tasks no longer require the completed audit. The next agent task is
[book-package-archive-load](0067-book-sources-book-package-archive-load.md). IEA-04 adds a concrete
acceptance check to the existing CORDIS task. Target-host scale remains with operations.
