# Source Lifecycle Registry

## Work contract

```markdown
#### source-lifecycle-registry

A reviewed lifecycle decision cannot reach the deployed catalogue. Rebuild loads every proposal row
as `candidate`, and no command or reviewed input records `investigating`, `sampling_authorized`,
`approved`, `enabled`, `paused`, `retired` or `rejected`. A source outside the proposal workbooks,
such as the SATCOM package, a curated input or a counterpart instance, has no catalogue row, and
enablement requires one. `kn source run` needs an `enabled` row, so no real source can run without
hand-written SQL that the next rebuild erases.

- Serves: `source-management` -- [Source management](../design/spec.md#source-management)
- Agent status: CLEAR
- Dependencies: Findings SMA-01 and SMA-02 of the [source management
  audit](records/0061-source-management-source-management-implementation-audit.md#findings),
  the reviewed [catalogue inputs](current/source-management.md#reviewed-inputs-and-identifiers)
  and the [enablement rules](current/source-management.md#enablement-evidence).
- User-visible outcome: A reviewed decision in Git sets a source's lifecycle state with its
  approver, reference and date, and a rejection keeps its reason. Rebuild and upgrade apply every
  decision, and `kn source list` shows it. A reviewed registration adds a qualified source ID that
  no proposal row holds, so the terms reviews, sampling authorizations and enablement approvals
  that name a catalogue state can record it.
- Scope boundary: The decision and registration format, its validation, the allowed transitions,
  and the catalogue load. Proposal rows keep their original cells and keys. Sampling admission
  belongs to `source-sampling-admission`. No UI and no remote approval.
- Data and artifact paths: `src/kn/sources/`, `domains/<domain>/seeds/`, `contracts/core/system/`,
  `tests/sources/`, `tests/engine/`, `tests/integration/`.
- Execution path: Fixture-first. Record each lifecycle state for fixture sources, register one
  source outside the proposals, and rebuild twice. Then run the engine fixture source from its
  reviewed decision instead of an inserted catalogue row.
- Acceptance gates: Two rebuilds list identical states. An unknown source ID, a transition the
  format does not allow, a rejection without its reason, and an `enabled` decision whose crawler
  profile is not enabled are refused with stable error codes. The engine fixture runs from its
  decision, and a `paused` decision leads to zero requests. `make ci` passes.
- Documentation target: `current/source-management.md` listed in the
  [areas index](current.md#areas).
```

## Implementation and decisions

Findings SMA-01 and SMA-02 are fixed. Each reviewed domain manifest registers sources and
records dated decisions. Proposal IDs and cells retain their original values. The registry
projects reviewed registration metadata and the full ordered decision history into the source
catalogue. It validates date and transition order, rejection reasons, and the profile and
evidence for the effective enabled decision. Historic decisions retain their original profile
references so a paused or retired source can be rebuilt after its old profile is removed.

The catalogue contract changes in the editable development baseline. A database installed with
the old digest needs an explicit development rebuild under the existing governance rules.
Once the new baseline is installed, `kn db upgrade` applies manifest changes in place. It
refuses a deployment that alters or removes applied history, and preserves ingestion data.
Both the rebuild and upgrade write through the system loader role. Snapshot admission requires
the deployed decision and the runtime profile to agree on the approver and reference.

The checked-in domain manifests contain no real source decisions. The acceptance fixture
registers and enables a synthetic snapshot, and uses local HTTPS and disposable PostgreSQL.

## Acceptance evidence

Accepted. The required gate and the lifecycle deployment and execution checks passed.

- `.venv/bin/python -m pytest tests/sources tests/engine/test_run_cli.py` passed 171 tests.
  Regressions cover `sourceId`, `lifecycleTransition`, `rejectionReason`, `enabledState`, date
  ordering, registration conflicts, invalid and escaping profile paths, approval mismatches,
  and both listing formats.
- `make contract-compile` refreshed the generated source catalogue artifacts. The source
  catalogue digest is `3f95478ced82bbd471a59b7451e1dbaabe21caf9a633809a402b2c84d75997af`.
- In a new database, `kn --json db upgrade`, `kn --json source list`, and
  `kn --json db rebuild` produced equal listings of the 119 proposal candidates. Output is
  under `$DATA_DIR/source-lifecycle-registry/run-Ak5YpeHR/`.
- The fixture checks compare all columns and all eight states across two rebuilds. The same
  registered snapshot makes one request and loads three claims while enabled. An upgrade to
  paused blocks the next run before it makes a request or registers a new attempt.
  Reapplying the pause preserves the listing. Applying an older manifest returns
  `E_CONTRACT` with `lifecycleHistory` and preserves the deployed pause.
- `pytest -m integration tests/sources tests/engine tests/integration/test_source_catalogue.py`
  passed all 20 targeted PostgreSQL tests. The report is
  `$DATA_DIR/source-lifecycle-registry/run-ws7a6rfe/integration.xml`.
- The wider `pytest -m integration` run passed 171 of 172 tests. The identity-write timing probe measured
  a 2.34x warm median ratio from 5,000 to 50,000 objects against its 2.0x limit.
  Its report is `$DATA_DIR/source-lifecycle-registry/run-Ak5YpeHR/integration.xml`.
  The same benchmark on original revision `95a9aa2` measured 2.28x in an isolated
  database. See `$DATA_DIR/source-lifecycle-registry/run-Ak5YpeHR/original-identity-scale.xml`.
- `make ci` passed 1,528 tests after the upgrade dispatch test was updated to cover the loader.
  `make lint-md` and `git diff --check` passed. Evidence remains under `DATA_DIR`.
  The disposable databases and temporary test service were cleaned up. The pre-existing local
  database retained its older contract baseline.

## Findings

The identity-write timing failure reproduces the existing major finding ISC-04. It affects
the full local gate. The [performance gate](../plan.md#performance-gate) owns target-host
profiling and retains the 2.0x acceptance threshold.

## Handoff

The plan moves from 108 to 107 tasks and from 96 to 95 agent tasks. The human lane remains at
12. Source management gains the lifecycle registry. The ingestion engine consumes the deployed
reviewed decision. The source management capability remains planned while
`source-sampling-admission` is open. Sampling admission and the prefetched dataset method link
to the registry documentation, and the ingestion engine audit retains its other prerequisites.
`http-fetch-safety` becomes the next ready agent task.
