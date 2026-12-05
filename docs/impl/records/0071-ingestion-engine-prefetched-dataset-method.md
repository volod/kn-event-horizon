# Prefetched dataset method

## Work contract

```markdown
#### prefetched-dataset-method

Owner-supplied datasets arrive as prefetched files. The SATCOM package is the first of several, but
its integration is dataset-specific code beside the engine.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: Finding DC-16 of the [data contracts audit](records/0017-data-contracts-data-contracts-implementation-audit.md#findings),
  the current [SATCOM import](current/data-contracts.md#source-preservation-and-import) as the first
  dataset, the [reviewed lifecycle registry](current/source-management.md#reviewed-lifecycle-registry),
  and the `bulk_file` access method of the
  [crawler configuration](../design/spec.md#source-management).
- User-visible outcome: A prefetched dataset is a source with a reviewed configuration. `kn source
  run` reads its supplied package directory, archives the package in the raw archive, and loads the
  typed projection and raw cells through the engine loader. SATCOM moves to this path with its data,
  tests, and evidence unchanged, and a further dataset needs only its contract, configuration, and
  parser.
- Scope boundary: A package profile in the source configuration (expected files and headers, CSV
  dialect, snapshot identity); reuse the
  [package location and staging module](current/ingestion-engine.md#local-prefetched-packages)
  with the location variable named in the configuration. Shared tables key import, file, and
  raw-cell bookkeeping by source ID. Support additional `kn.sourceProfile` values, commit blob
  batches under `$KN_RAW_ARCHIVE_DIR/captures/`, and replay from the archive. Preserve every SATCOM
  file byte for byte and keep every cell.
  Execute no formulas or SQL. Identical bytes are a no-op. No fetching from the network.
- Data and artifact paths: `src/kn/engine/`, `src/kn/domains/space/satcom/`,
  `domains/space/sources/`, `tests/engine/`, `tests/domains/space/satcom/`.
- Execution path: Add a second synthetic fixture dataset with failing tests first, then move the
  generic parts of the SATCOM adapter into the engine until both pass with the SATCOM suite
  unchanged. Reuse the existing
  [local package runner](current/ingestion-engine.md#local-prefetched-packages) and keep its
  book fixture green.
- Acceptance gates: Both datasets import, re-import as a no-op, and come back identically from the
  archive. No core module names a dataset. A tampered archive and a package with a missing or extra
  file are refused. `make ci` passes.
- Documentation target: `current/ingestion-engine.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- Reused the local package reader, staging resolver, package runner and archive recipe.
  The recipe carries the member layout and dialect for replay. Earlier recipes without a
  layout remain readable.
- Registered `kn.system.dataset_imports` with `dataset_imports`, `dataset_files` and
  `dataset_rows` in the development baseline. Each shared table is keyed by source and
  snapshot. The relational loader preserves original cells and writes their typed projections
  within the package load transaction.
- A registered CSV contract pins ordered headers and declares its adapter profile version.
  The contract loader and lint entry points take explicit paths. Existing SATCOM test
  assertions were retained and now select the SATCOM contract explicitly.
- The [SATCOM candidate](../../../domains/space/sources/satcom.yaml) uses the shared runner.
  The domain adapter retains the existing space tables, snapshot IDs and review addresses.
  Existing standalone imports and archives remain available. An enabled source run can bring
  a legacy snapshot into the raw archive using the preserved package directory.
- The synthetic gauges fixture supplies a separate contract and a semicolon CSV dialect.
  A dynamic book package still validates its list of members through its own manifest.

## Findings

| ID | Severity | Evidence and disposition |
| --- | --- | --- |
| PDM-01 | major | The old shared runner checked only for missing names and accepted unlisted CSV members. It now checks the reviewed layout and ordered headers on live input and archived replay. |
| PDM-02 | major | A snapshot seen before the latest checkpoint could create another blob with identical bytes. The shared CSV loader checks the earlier source-scoped import and verifies its retained capture before declaring `not_modified`. |
| PDM-03 | major | Finishing an attempt on an I/O error after commit broke the existing book retry test when the input disappeared. A post-commit report I/O error leaves the attempt resumable. The original test now passes. |
| PDM-04 | external | The owner's production enablement decision is pending. The tested registry was disposable. The reviewed rollout is tracked in `approve-satcom-source`. |
| PDM-05 | minor | The registry order test, CLI goldens and combined-model fixture still described eight contracts. They now cover the ninth contract and verify its shared SATCOM rows from a committed blob. |
| PDM-06 | minor | The crawler template check read the schema for a property named `required` as an array of required fields. The check now reads actual arrays. The template shows staged input and optional members. |

## Acceptance evidence

Status: accepted on 2026-12-05.

- `make ci` passed all required checks and 1,676 unit tests. It deselected 220
  integration and heavy tests. Log:
  `$DATA_DIR/ingestion/prefetched-ci-0071-riGCOmtP/ci-final.log`.
- The fixture-first test initially failed because the shared member and CSV parser did not exist.
  The PostGIS suite exercises the SATCOM and synthetic sources through `kn source run`,
  including same bytes under two source IDs, direct and staged input, a historical snapshot
  supplied as a ZIP, and two archive-only rebuilds. It verifies formula-shaped strings,
  lexical decimals, blank cells and zero. A missing or unlisted member commits no capture.
  A damaged blob is refused and a failed rebuild leaves the prior projection intact.
- A source-name search found neither SATCOM nor the synthetic gauges dataset in
  the engine, database or contract Python modules.
- The focused package, book, SATCOM and rebuild suite passed all eight cases. Report:
  `$DATA_DIR/ingestion/prefetched-datasets-0071-zTSbMMap/targeted.xml`.
- The owner-supplied enriched ZIP ran through the shared source CLI in disposable PostGIS
  with an isolated fixture lifecycle registry. It reproduced snapshot
  `7ec6001f0d41b91f287003ba00c893c08a96ba69ad0979d7fb1707ded6b0c7dd`, committed
  one blob with all 34 members byte for byte and loaded 12,755 rows across 28 tables.
  The next run returned `not_modified`. After the input was made unavailable, two rebuilds
  reproduced the same row hashes across all 31 SATCOM and three shared bookkeeping tables.
  Evidence: `$DATA_DIR/ingestion/prefetched-owner-package-0071-a3Qeqao7/`.
- `make model-baseline` passed. The combined fixture reads the SATCOM blob as the
  system loader, compares shared rows with the existing projection, and includes all
  81 registered tables in both rebuild snapshots. Report:
  `$DATA_DIR/model-baseline/check-RWeCEu9V/results.xml`.
- The local phase of `make ci-local` ran in a disposable PostGIS database while the
  separate `make ci` ran. Of 220 cases, 219 passed. The existing
  `test_postgresql_submit_cost_stays_flat` benchmark measured 2.252 against a limit
  of 2. The issue was previously reproduced on the unchanged tree in
  [record 0068](0068-ingestion-engine-mapping-and-quality-rules.md#acceptance-evidence).
  Report: `$DATA_DIR/ingestion/prefetched-ci-local-0071-wbKNs6c1/local.xml`.
- `make skos-reference-check` passed separately with Apache Jena RIOT. The local
  Make target stopped before that check because of the timing failure.

## Handoff

Plan count remains 109. Agent tasks moved from 97 to 96 and human tasks from 12 to 13.
`CLEAR` moved from 83 to 82 and `HUMAN-GATED` from 10 to 11. Ingestion engine remains
planned pending its audit. Source management tracks the owner decision in
`approve-satcom-source`. The next agent task is `capture-retention-enforcement`.
