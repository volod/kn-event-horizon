# InvenTree read import

## Work contract

```markdown
#### inventree-read-import

InvenTree data must enter KN as evidence matched to existing objects, and change them only through
the update policies.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: The pinned test service and the
  [adapter profile](current/inventree-exchange.md#adapter-profile), whose
  [drift policy](current/inventree-exchange.md#drift-policy) decides whether a run may read. An
  `updated` cursor does not show deleted objects, so `counterpart_missing` needs a full listing of
  the keys. The `exchange.field_ownership` block of the crawler schema names no counterpart resource
  and allows `shared`, which the ledger refuses; the instance profile schema replaces it. No owner
  instance is used here. Each session starts with
  `kn.interchange.inventree.capture`, which archives the API root and schema and compares the
  digest. An instance profile needs a host name with a dot, and the test stack is `localhost`, so a
  run through `kn source run` on it needs a site URL such as `inventree-test.localhost`.
- User-visible outcome: An InvenTree instance profile runs as an `adapter_api` source through
  `kn source run` and `kn source replay`. Allowlisted resources are archived, mapped through the
  profile, change-tracked per record, and resolved to KN IDs. Identity resolves by binding, then
  source-qualified ID, then MPN and manufacturer or supplier and SKU, then scored match.
  Owner-entered values carry the `owner_entered` rank, and values KN wrote come back as echoes.
- Scope boundary: The instance profile schema (crawler blocks plus `exchange`), `owner_private`
  rights, the resource allowlist, `limit` pagination, `updated` cursors where declared and
  otherwise full listings compared by record hash, metadata binding reads, the
  `counterpart_missing` binding state, HTTPS with certificate verification and an optional CA
  file for non-loopback instances, and the [instance
  template](../guide/templates/inventree-instance.yaml), whose parser, schema fingerprint and
  mapping are placeholders and whose `auth_env` names a token file. No writes.
- Data and artifact paths: `interchange/inventree/instances/`, `src/kn/interchange/inventree/`,
  `tests/interchange/inventree/`, `tests/fixtures/inventree/`.
- Execution path: Work fixture-first against recorded WARC from the target release, then run live
  against the test service.
- Acceptance gates: The synthetic catalogue yields the same KN objects, IDs, and claims on every
  run, and a second run is idempotent. A part deleted in InvenTree marks its binding
  `counterpart_missing` and deletes nothing in KN. An owner-entered InvenTree value wins over a
  manufacturer value and is flagged `owner_override`. A value KN wrote earlier creates no
  claim. A non-loopback connection over plain HTTP, or with a failing certificate, is refused.
  Contacts, users, orders, and notes are never requested.
  Replay without network reproduces the import, and a rebuild keeps every KN ID.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- **Entry point.** An enabled `adapter_api` instance profile runs through `kn source run` and
  `kn source replay`; `kn.engine.runner` hands it to `kn.interchange.inventree.imports`, and
  `kn.engine.replay` restores its `inventree-import` batches in a rebuild. The domain module
  `kn.domains.microelectronics.inventree` is the parser entry point the crawler schema requires.
- **Instance profile schema.** `exchange.field_ownership` entries name the counterpart resource and
  allow only `kn` and `counterpart`. The profile states no field mapping (`record_key: [pk]`,
  `fields: []`), and `parse.schema_fingerprint` names the reviewed adapter profile. The template and
  `vl-itree.yaml` hold the real parser and fingerprint. Admission also requires the deployed enabled
  decision and an `owner_entered` override in the rank table, so owner values cannot load at a lower
  rank by mistake.
- **Reading.** One budgeted session (`session.Connection`) serves the schema capture and the
  listings: request reservations and rate limits in `ingestion.source_http_requests`, retries for
  408, 429 and 5xx, and refusal of an answer that repeats the token. A full listing must have one
  count on every page and that many distinct objects, because most InvenTree lists have no stable
  order (price breaks sort by quantity, parts by name). It is read again up to three times.
  `updated_since` reads supplier parts and parameters newest first, from the last tracked `updated`
  less the overlap. Metadata is read only for unbound bindable objects. A bound object that a
  complete listing lacks is asked for by its key, and only a 404 marks it missing.
- **Archive.** Responses go to numbered part batches (the archive allows 256 captures a batch); a
  final manifest batch with the instance profile and adapter profile is the commit point. Loads read
  only the archive, through the new `Archive.read_batch`, which reads one batch without a catalogue.
- **Identity.** Binding, then source record, then natural key, then scored match, all through the
  identity resolver, so the journal records every decision. A natural key is registered as an
  authoritative identifier of the object that already has it in its current readings: manufacturer
  plus MPN, supplier plus SKU, part plus packaging, and a document's URI. The specification's
  identity order now names the URI too. InvenTree has no orderable variant, so a supplier part's
  variant is its manufacturer part in its packaging. An internal part stands for its one
  manufacturer part and states no identity attribute itself. A customer-only company is never
  imported. A match that needs review is recorded once and the object waits, with its dependents.
- **Claims.** Objects and their observations are tracked records; prices, availability and
  parameters are child records with conditions. Evidence is `primary` and `owner_private`. Echoes
  are found from ledger receipts recorded by the time of the import, unless the owner claimed the
  field after that write. An unreadable value is reported and only that field is left out.
- **Ledger.** One validated batch per import: owners, bindings, `counterpart_missing` with its
  conflict, closed bindings for copies and duplicates with `duplicate_binding` conflicts. A binding
  that comes back gets the next version and resolves its conflicts.
- **Replays.** The report under `$DATA_DIR/exchange/<instance>/<run-id>/` marks an import as ended.
  A replay of an ended import loads exactly the records it loaded, finds the recorded match
  requests, and appends nothing. A failure after the journal grew leaves the attempt open, so the
  next run completes the archived import.
- **Test stacks.** The test and candidate stacks use `inventree-test.localhost` and
  `inventree-candidate.localhost`, so an instance profile can name them. Preparing moves an existing
  stack's `.env` from the old `localhost` line, and the other commands refuse the old line with a
  hint. The test-stack client accepts names under `localhost`.
- **CA file.** Without `KN_INVENTREE_CA_FILE` and without the default file, the system trust store
  verifies the certificate, which supports a public CA. Verification is never off.
- **Engine.** `kn.identity.store` compiles its SQLAlchemy tables once. Before, every identity write
  rebuilt them, which was 39 % of an import's time.

### Findings

| ID | Severity | Evidence | Disposition |
| --- | --- | --- | --- |
| IRI-1 | minor | Attachment and parameter lists embed `user_detail`/`updated_by_detail`, and company lists `email`, `phone`, `contact` (recorded live on 1.7.6) | Accepted: the raw archive keeps the original bytes and is `owner_private`; the fields are never mapped, reported or exported. Listed in the current-state known limits; the group audit reviews it |
| IRI-2 | major | No loader writes `supply.*` rows; the import and package import write claims | Accepted for export: package export reads the claims and does not project `supply.*` rows ([record 0109](0109-data-interchange-interchange-observation-export.md)). Crawlers still need the rows |
| IRI-3 | major | A packaging edit sent the offer to identity review, because the derived variant was an identity attribute of the offer (`test_an_update_cursor_reads_only_what_changed`) | Fixed: the variant is only a claim; regression `test_a_changed_mpn_asks_once_and_other_edits_do_not` |
| IRI-4 | major | A withdrawn company page dropped every dependent claim on rebuild | Fixed: references resolve through recorded links; regression `test_a_withdrawn_page_takes_only_its_own_claims` |
| IRI-5 | major | Closing a failed load as `failed` after identity appends made the next run fail with "previous claim is missing" | Fixed: the attempt stays open and resumes; regression `test_a_refused_ledger_batch_leaves_the_attempt_for_the_next_run` |
| IRI-6 | minor | `metadata(contract())` was compiled for every identity write (profile of 245 records: 18.5 s of 47.8 s) | Fixed: cached tables |
| IRI-7 | minor | InvenTree states `updated` to the minute without an offset | Accepted: read as UTC, the InvenTree default; known limit with the overlap advice |
| IRI-8 | minor | Templates map to dictionary and interchange fields by exact name | Accepted: known limit; the write export must create templates under those names |

## Acceptance evidence

Status: accepted on 2026-12-18.

| Gate | Evidence |
| --- | --- |
| The synthetic catalogue yields the same KN objects, IDs and claims on every run; a second run is idempotent | `test_the_catalogue_becomes_objects_and_private_claims` (4 organizations, 4 parts, 5 variants, 6 offers, 3 documents, 130 claims), `test_a_second_run_claims_only_what_changed` (`not_modified`, then exactly 1 claim for 1 edit, same objects and 21 bindings) |
| A deleted part marks its binding `counterpart_missing` and deletes nothing | `test_a_deleted_part_marks_its_binding_and_deletes_nothing` (404 lookup, objects and claims unchanged, one conflict, resolved when the part returns), `test_a_listing_that_skips_a_bound_object_does_not_lose_it`; live: `test_the_live_instance_confirms_a_missing_object` |
| An owner-entered value wins over a manufacturer value and is flagged `owner_override` | `test_an_owner_value_wins_over_a_manufacturer_value_and_is_flagged` |
| A value KN wrote earlier creates no claim | `test_a_value_that_kn_wrote_is_no_claim_until_the_owner_changes_it` (4 echoes, whitespace normalization; owner edit and revert are claims) |
| Non-loopback plain HTTP or a failing certificate is refused | `test_a_profile_that_is_not_admitted_sends_no_request` (`http://` URL, no request), `test_a_failure_in_the_middle_loads_nothing[certificate]`; live: `test_another_ca_refuses_the_live_instance`; the schema refuses an `http://` endpoint |
| Contacts, users, orders and notes are never requested | `test_only_allowlisted_resources_are_requested` (only GET, no such path, a customer company is neither read for metadata nor imported) |
| Replay without network reproduces the import, and a rebuild keeps every KN ID | `test_a_replay_and_a_rebuild_reproduce_the_import_without_a_network` (two rebuilds equal, identity journal and ledger byte-identical, replay in a new installation gives 130 claims with 0 requests); live: `test_the_live_catalogue_imports_repeats_and_rebuilds` |
| Failure paths | `test_inventree_run.py`: drift stops before any list; 401, 403, 429, invalid shape and redirect load nothing; retries within the budget; a spent budget blocks; small pages; update cursor; changed owners refused; interrupted load resumes (`test_an_interrupted_load_resumes_from_the_archive`, `test_a_crash_before_the_ledger_append_loses_no_binding`) |

Commands, on 2026-12-18:

- `kn_db_test_env && uv run pytest tests/integration/test_inventree_import.py
  tests/integration/test_inventree_matching.py tests/integration/test_inventree_run.py -n 3`: 32
  passed. At `-n 6`, three tests once failed with PostgreSQL `out of shared memory` (lock slots of
  six parallel rebuilds); they pass at `-n 3` and alone.
- `make test-inventree` (test stack at `https://inventree-test.localhost:28443`): 21 passed, with
  the
  three live import tests (130 claims over 33 requests, then `not_modified` over 12).
- `uv run pytest tests/interchange/inventree tests/sources tests/archive tests/identity`: passed.
- Scale (scripted instance, removed after measuring): 850, 1570 and 3010 claims in 15 s, 30 s and
  77 s (the last profiled); linear, dominated by the engine's row-by-row evidence writes.
- `make ci`: see the handoff.

## Handoff

- Plan before: 139 tasks (117 agent, 22 human). After: 138 tasks (116 agent, 22 human). The task
  left the `Requires` of `inventree-write-export` and `inventree-exchange-implementation-audit`.
  `interchange-observation-export` names IRI-2; `vl-itree-read-acceptance` names the enablement
  steps and the request budget; the audit names IRI-1.
- The capability `inventree-exchange` stays `planned`.
- `vl-itree-read-acceptance` enables the owner's profile and runs the import there.
- The test stack was moved to its new host name and left running, with its data.
