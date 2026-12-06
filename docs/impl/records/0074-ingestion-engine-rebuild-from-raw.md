# Rebuild from raw

## Work contract

````markdown
#### rebuild-from-raw

Schema changes during development must cost a rebuild, never a re-fetch or a lost decision.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: [Capture retention and claim status replay](current/ingestion-engine.md#capture-retention).
  Findings SMA-10 and SMA-11 of the [source management
  audit](records/0061-source-management-source-management-implementation-audit.md#findings).
  [Curated observation rebuild](current/ingestion-engine.md#curated-observations) restores
  curated batches from committed WARC. [Prefetched dataset acceptance](records/0071-ingestion-engine-prefetched-dataset-method.md)
  covers package blob replay.
- User-visible outcome: `kn db rebuild` replays the committed archive, curated files, prefetched
  datasets, and decision logs through current code, and reports orphaned decisions. It can replay
  after the loss of the raw ledger.
- Scope boundary: Replay ordering, the replay of every source suite in `make ci-local`, and
  canonical row-hash comparison. No network access during rebuild.
- Data and artifact paths: `src/kn/db/`, `src/kn/engine/replay.py`, `tests/integration/`.
- Execution path: Rebuild the fixture archive twice and compare row hashes of all canonical tables.
  Extend the existing development rebuild hooks for local package blobs and curated WARC
  snapshots to the remaining acquisition methods.
- Acceptance gates: Two rebuilds are identical, including one with the ledger removed. A network
  call during rebuild fails the test.
  A tombstoned input stays suppressed after reindex and replay. Decisions re-attach or are reported.
  Human-verification times, reviewers and decision IDs survive replay exactly. A changed or missing
  target remains stale, pending or orphaned, and never receives a newly fabricated verification.
  A paused or retired source's committed batches replay while `kn source run` stays refused for
  it. After a rebuild, `kn source run` of a replayed source ends with a declared status, never
  `E_INPUT` with an unfinished attempt.
  `make ci-local` runs the rebuild on every change, and `make ci` stays green without a database.
- Documentation target: `current/ingestion-engine.md` listed in the
  [areas index](current.md#areas).
````

## Implementation and decisions

- Rebuild dispatches retained HTTP snapshots, curated WARC batches and prefetched package blobs
  in one capture-ordered pass with the fetch ledger disabled. HTTP profiles are retained by
  configuration digest before acquisition. Older captures can use their original profile after
  it is retained offline. A missing or mismatched profile rolls back the rebuild.
- Identity history, reviewed seeds and withdrawal receipts precede raw loading. Earlier committed
  batches can reconstruct their claims before a later interrupted match finishes. Repeated
  deliveries preserve the link owner and relation targets at their original journal position.
- Root and domain review journals restore exact decisions after their targets exist. Applied
  queue decisions also restore canonical fact selection. A missing evidence target is orphaned,
  a changed target stays stale, and a target from a separately imported dataset stays pending.
  The first domain journal creates its parent with private permissions under a group-writable
  umask, so subsequent operator decisions pass the existing ownership check.
- Source operations hold a shared deployment lock while running. Paused and retired sources
  still replay during rebuild without re-enabling acquisition. Rebuilt attempts use archive
  times, and the next enabled source run finishes with a declared status. These checks resolve
  source management findings SMA-10 and SMA-11.
- The combined fixture compares all 82 registered tables and preserves row-hash JSON for both
  runs. Integration tests use only archives explicitly configured by the fixture.

## Acceptance evidence

Accepted. The archive replay and database-free CI gates passed. The existing identity-write
benchmark remains open under the performance gate.

- The HTTP regression failed before implementation because rebuild left the claims table empty.
  The interrupted-match regression also failed before its fix, with a missing predecessor
  claim. The repaired case restores both batches and finishes both replay attempts.
- The combined fixture runs the normal `kn db rebuild` command with an indexed archive and after
  deleting the index. The retained SATCOM blob, curated WARC and HTTP captures rebuild to 3,258
  rows across 82 tables. The row hashes match. The fixture checks a suppressed tombstone, an
  applied domain approval and queue decision, stale and orphaned targets, and the next source run.
- A missing historical HTTP profile rolls back the operation and leaves existing claims intact.
  Explicit offline replay can retain the original profile, after which rebuild succeeds.
- The focused PostgreSQL acceptance run passed eight tests. It exercised both inactive lifecycle
  states, archive-only rebuild and profile recovery, mapped and paged results, and interruption
  recovery. Both row-hash files have SHA-256
  `9321184c76f7f369d2926e1ba704adf7a44fe653a597b964e0e05e5895178f67`.

  ```bash
  source scripts/shared/common.sh && kn_load_env && kn_db_test_env
  snapshot=tests/engine/test_snapshot.py
  .venv/bin/python -m pytest -q tests/engine/test_rebuild_raw.py tests/engine/test_paged_run.py \
    tests/engine/test_mapped_run.py::test_bad_rows_quarantine_and_mapped_claims_load \
    "$snapshot"::test_inactive_source_rebuild_restores_claims_and_blocks_acquisition \
    "$snapshot"::test_rebuild_replays_prior_claims_before_finishing_an_interrupted_match
  ```

- `make db-up` found the existing development database healthy and refused its upgrade due to
  contract digest drift. The fixture acceptance commands used disposable databases on that server.
- `env -u KN_TEST_DATABASE_URL -u KN_TEST_DATABASE_PASSWORD_FILE make ci` passed 1,694 tests
  after the domain journal fix.
  Contract and catalog checks, formatting, lint, typing, complexity, shell checks, fixture
  sanitization, documentation links and plan integrity all passed.
- `make ci-local` ran the archive rebuild and confirmed matching row hashes. The run finished with
  224 passes and two failures. The review CLI failure reproduced as a group-writable parent
  directory on the first domain decision, and its unit regression passed after the fix.
  The PostgreSQL rerun of `tests/integration/test_review_operator.py` and
  `tests/engine/test_rebuild_raw.py` passed all four tests.
  The identity-write benchmark measured 2.021 against its 2.0 limit. Isolated reruns measured
  2.128 on the updated tree and 2.365 on unchanged revision `3fd61d9d`. This is the previously
  recorded ISC-04 in the [ingestion-state record](0058-ingestion-engine-ingestion-state-contracts.md).
  The [performance gate](../plan.md#performance-gate) retains that work.
- The failed local pytest leg skipped the SKOS check in the Make recipe. A separate
  `make skos-reference-check` passed Apache Jena validation for every export.

JUnit results, both row-hash pairs and CI logs are under
`$DATA_DIR/rebuild-from-raw/check-3Mf16gje/`.

## Handoff

The plan moves from 107 to 106 tasks, with agent tasks from 95 to 94 and 12 human tasks.
The ingestion-engine audit links to the available rebuild and still requires
`fragment-claims-follow-splits`. The ingestion-engine capability remains planned pending its audit.
