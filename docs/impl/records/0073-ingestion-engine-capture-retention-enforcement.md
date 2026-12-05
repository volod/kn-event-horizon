# Capture retention enforcement

## Work contract

```markdown
#### capture-retention-enforcement

Captures record an expiry and a deletion scope, but nothing withdraws a capture whose retention
ended, claims that cite a withdrawn capture never become `evidence_tombstoned`, and a purge leaves
no record beyond its tombstone. Restoring a backup taken before a purge therefore brings the
removed bytes back while `kn raw verify` still reports success.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: Findings RAA-07 and RAA-08 of the [raw archive
  audit](records/0057-raw-archive-raw-archive-implementation-audit.md#findings), the retention rules
  of the [fetch ledger specification](../design/spec.md#capture-schema-and-fetch-ledger), and the
  current [withdrawal interface](current/raw-archive.md#layout-and-withdrawal).
- User-visible outcome: The engine withdraws each capture whose source policy or expiry ends its
  retention, with a reason code, and purges it where its deletion scope requires. Claims that cite
  it become `evidence_tombstoned` and stay so after a rebuild. A purge leaves a durable record, so
  verification of a restored archive names every purged capture whose bytes came back until the
  purge is applied again.
- Scope boundary: Expiry and policy selection, the purge record as a new versioned archive file
  that leaves version 1 tombstones readable, claim status changes and their replay, and the restore
  report. Rights decisions stay with source management and schedules with orchestration.
- Data and artifact paths: `src/kn/archive/`, `src/kn/engine/`, `tests/archive/`, `tests/engine/`.
- Execution path: Fixture-first. Expire one of two captures and withdraw a revisit target with a
  purge. Restore a backup taken before the purge with the current tombstones, verify, and purge
  again.
- Acceptance gates: An expired capture is withdrawn once, and a rerun writes nothing new. Its
  claims are `evidence_tombstoned` before and after a rebuild. Verification of the restored backup
  names each purged capture until the purge is applied again. Afterwards its bytes are gone and
  every retained capture replays. The `committed-v1` archive fixture still reads. `make ci` passes.
- Documentation target: `current/raw-archive.md` and `current/ingestion-engine.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

- `kn raw enforce-retention` applies recorded expiry and optional reviewed source rules. The
  policy names deletion scopes that require physical removal. Logical withdrawals and purges
  cover revisits of a withdrawn response, and preserve the first tombstone on retry.
- Purges write version 1 receipts in `purges/` after publishing tombstones and before removing
  objects. `kn raw verify` enumerates the capture IDs with surviving objects, and
  `kn raw reapply-purges` recovers them offline. Version 1 tombstones remain unchanged.
- The sweep records affected claim identities in `claim-withdrawals/` before withdrawal.
  PostgreSQL projects the status in `evidence.claim_evidence_status`. Rebuild replays those
  identities ahead of retained inputs, so a successor or confirmation can refer to its
  predecessor even when that claim's value is gone. Canonical fact history excludes affected
  claims from the withdrawal time onward. Claim keys and existing evidence write counts
  retain their meaning.
- The source runner refuses to load captured bytes withdrawn during acquisition. HTTP
  validators and prefetched-package checks fall back when the prior capture was withdrawn.
  Curated rebuild can skip withdrawn observations and attachments when its recipe survives.

### Findings

- RAA-07 is resolved for purges recorded by the new code. Pre-existing tombstones alone
  cannot identify a historical purge, so the archive guide records the recovery procedure.
- RAA-08 is resolved. The fixture retains a newer curated batch and verifies both the original
  predecessor link and restored withdrawal statuses after a database rebuild.

## Acceptance evidence

Accepted.

- `make ci` passed 1,693 tests. Formatting, lint, typing, complexity, shell checks, the
  generated contract check, documentation links and plan integrity passed.
- `.venv/bin/python -m pytest tests/archive tests/evidence` passed 223 tests, including the
  unchanged `committed-v1` fixture, retention and reapply idempotence, a pre-purge WARC restore
  with a revisit, a partial blob restore and a purge interrupted after receipt publication.
- The isolated PostgreSQL run passed 24 tests. It verified expiry through the operator
  command, a no-op rerun, retained claim lineage and canonical selection after rebuild,
  recovery after an interrupted database projection, and the combined model baseline.

  ```bash
  source scripts/shared/common.sh && kn_load_env && kn_db_test_env
  KN_RAW_ARCHIVE_DIR= KN_RAW_INDEX_DIR= .venv/bin/python -m pytest \
    tests/engine/test_retention.py tests/engine/test_curated_run.py \
    tests/integration/test_evidence.py tests/integration/test_identity_tracking.py \
    tests/integration/test_tracked_claim_projection.py \
    tests/integration/test_model_baseline.py tests/integration/test_rebuild_cli.py
  ```

- The regression fixtures failed before implementation. Earlier verification also exposed
  stale CLI contract-digest goldens and a changed tracking write count; both were corrected.
  A parallel fixture run hit concurrent PostgreSQL role updates. Rebuild fixtures inherited
  the checkout's SATCOM archive on the first run, so the final PostgreSQL run was serialized
  with blank archive and index variables before the fixtures set their own.
- Evidence is stored under `$DATA_DIR/capture-retention-enforcement/`.

## Handoff

The forward plan moves from 108 to 107 tasks, with agent tasks from 96 to 95 and 12 human
tasks. `rebuild-from-raw` drops its completed prerequisite and links the available retention
behavior. `backup-restore-drill` now includes restoring current withdrawal and purge records.
The ingestion engine gains the retention command and rebuild status hook. The raw archive and
evidence model gain the durable records and status projection. The ingestion-engine capability
remains planned while its wider replay task and audit are open.
