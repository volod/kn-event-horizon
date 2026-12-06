# Approve SATCOM source

## Work contract

```markdown
#### approve-satcom-source

The SATCOM source runner has a candidate profile. The source owner must review the
local package configuration and handling conditions before enabling it.

- Serves: `source-management` -- [Source management](../design/spec.md#source-management)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Dependencies: The [candidate profile](../../domains/space/sources/satcom.yaml), the
  [terms dossier](../../domains/space/sources/dossiers/satcom.md), and the
  [prefetched dataset acceptance](records/0071-ingestion-engine-prefetched-dataset-method.md).
- User-visible outcome: The owner can run the approved enriched SATCOM package through
  `kn source run` using the reviewed registry and retain its capture for rebuild.
- Scope boundary: Review the local package, its retention, private handling and enablement.
  Remote collection and distribution require their own decisions.
- Data and artifact paths: `domains/space/sources/`, the space lifecycle registry, and
  `$KN_RAW_ARCHIVE_DIR/captures/space/space:satcom/`.
- Execution path: Record the owner decision, review the profile and passing fixture evidence,
  enable it in the registry, and run the approved local package.
- Human step: Approve the local handling terms and the reviewed profile.
- Acceptance gates: The enabled registry decision names the reviewed profile and approver.
  The first approved run has a verified snapshot and the recorded handling terms.
- Documentation target: [Data contracts](current/data-contracts.md#source-preservation-and-import).
```

## Implementation and decisions

The source owner approved the plan task on 2026-12-05. The registry uses the role
`source-owner` as approver and `approve-satcom-source-0072` as the decision reference.
It registers `space:satcom` outside the proposal catalogue and records the investigating,
approved and enabled transitions. The enabled decision names the
[reviewed profile](../../../domains/space/sources/satcom.yaml).

The [terms dossier](../../../domains/space/sources/dossiers/satcom.md) records permission for
operator-initiated private local import and replay of the supplied enriched package, 3,650 days
of raw retention, owner-private export, and forbidden redistribution. The approval is for local
use and the configured import limits. Remote collection, scheduling and distribution require
their own decisions.

## Findings

| ID | Severity | Evidence and disposition |
| --- | --- | --- |
| AS-01 | major | Crawler validation required HTTPS terms even for local packages governed by a checkout dossier. Added `rights.terms_file` for local package profiles, with a nonempty contained-file check. Remote profiles retain the HTTPS rule. Regressions check missing, empty, escaping and conflicting references. |
| AS-02 | major | The candidate contained a cron expression although the dossier scoped it to manual runs. Added `schedule.manual: true` with explicit freshness and a schema check that disallows cron in that mode. The SATCOM threshold is 14 days, matching the previous weekly cron's default health window. The future flow generation gate now checks manual profiles. |
| AS-03 | major | The pre-existing development database predates `kn.system.ingestion_state` and `kn.system.dataset_imports`. Both `make db-verify` and `make db-upgrade` fail against that baseline. Ran the rollout and both rebuilds on a disposable database using the reviewed checkout registry, and retained the capture in the configured raw archive. |

## Acceptance evidence

Status: accepted on 2026-12-05.

- `make satcom-validate` with `KN_SATCOM_SOURCE` set to the supplied ZIP validated all 28
  CSV tables and reproduced snapshot
  `7ec6001f0d41b91f287003ba00c893c08a96ba69ad0979d7fb1707ded6b0c7dd`.
- The [JUnit fixture report](../../../domains/space/sources/dossiers/satcom-fixtures.xml)
  contains 97 passing cases for enablement, schedules, the profile template, and the existing
  SATCOM parser and archive fixtures. The focused checkout profile test also verifies actual
  registry admission, rights, the contract and its 168-row fixture.
- `kn --json source validate domains/space/sources/satcom.yaml` returned `enabled`. Two
  `kn --json db upgrade` calls passed and `kn --json source list` read back the matching
  approval and profile path from PostgreSQL.
- The approved `kn --json source run domains/space/sources/satcom.yaml` loaded 12,755 rows
  with zero requests, rejects or quarantines. The archive capture is
  `urn:uuid:b8460af9-b95e-57e2-885a-4a55881c6ddf` under run
  `703eead6-1a86-4839-add8-d8851b94a83d` and batch `snapshot`. Its profile digest is
  `5241008d9ceebf88f9a073196e6272f5e24727f0e5d1e216c31cf54d979c56a0`.
- The archive batch directory has mode 0700. Its blob matched all 34 supplied members byte for
  byte, and the capture metadata recorded forbidden redistribution, deletion scope
  `space.satcom` and expiry `2036-12-02T14:14:08.121379Z`. `kn raw verify` reported one
  verified capture. The first status was fresh, and the identical retry returned `not_modified`.
- With the input path pointed at a missing file, two `kn db rebuild` runs reproduced the same
  row counts and hashes across 31 SATCOM and three shared bookkeeping tables. `kn db verify`
  passed and explicit replay recognized the applied capture. Receipts, the byte comparison
  script, capture metadata and projection hashes are in
  `$DATA_DIR/satcom-source/approval-0072-Ig07XEyE/`. The capture is retained under
  `$KN_RAW_ARCHIVE_DIR/captures/space/space:satcom/`.
- `make ci` passed with 1,687 unit tests and 220 local-only cases deselected. `make lint-md`
  passed, and `make seed-check` reconciled all 1,173 proposal rows. The existing database's
  baseline refusal is recorded in `existing-db-upgrade.log` beside the rollout evidence.
- The focused PostGIS regression passed all 17 tests for prefetched and curated sources, book
  archives, SATCOM, the source catalogue, and the combined model baseline. Its JUnit report is
  `focused-integration.xml` beside the rollout evidence.
- The local phase of `make ci-local` passed 219 of 220 cases. The existing
  `test_postgresql_submit_cost_stays_flat` benchmark measured 2.061 against a limit of 2.0.
  The prior [prefetched dataset record](0071-ingestion-engine-prefetched-dataset-method.md#acceptance-evidence)
  documents the same failure. The JUnit report is `ci-local.xml` beside the rollout evidence.
  The target stopped before its SKOS check. A separate `make skos-reference-check` passed all
  exports with Apache Jena RIOT.

## Handoff

The forward plan moved from 109 tasks to 108. The agent lane remains at 96 and the human
lane moved from 13 to 12. `HUMAN-GATED` moved from 11 to 10. Source management gains the
approved SATCOM source. Ingestion engine retains its pending implementation audit. Future
orchestration flow generation now requires a cron schedule on an enabled profile.
