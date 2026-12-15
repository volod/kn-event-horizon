# KN Event Horizon Implementation Plan

Forward-only: this file describes work that remains. Available behavior and durable results belong
in [current-state documentation](current.md). Product behavior and evaluation belong in the
[specification](../design/spec.md). Research questions that stopped, with what would reopen them,
belong in the [closed-research register](future-research.md).

Tasks share one dependency-ordered sequence. `Lane: HUMAN` identifies work that needs a
person's input or decision. Agent tasks list every open human task they depend on directly or
through another task under `Human prerequisites`. `Requires` defines scheduling gates.
Choose the first ready required task in each lane, checking its external dependencies.
Optional extensions follow required agent work.

Delivery groups describe outcomes a consumer can use. Each group's agent work ends with its
implementation audit. `Serves` identifies the specification owner. Human tasks appear where
their inputs and decisions fit in the sequence.

Follow the [contract and fixture checks](../guide/schema-first-development.md) for each group.
The integrated model and backfill audit gates release approval. A consumer can start as soon as
its own producers pass their audits. Run `make plan-status` for lane counts and next candidates.
Record findings during implementation and at each handoff under the
[planning workflow](../guide/planning-workflow.md#implementation-audits).

The project uses ODCS storage contract version `1.0.0` and a single editable Python
SQLAlchemy/Alembic baseline during development. Rebuild and backfill replace development revision
chains. First release freezes this baseline and enables subsequent versioned migration history.
The external interchange contract and counterpart adapters remain
independently versioned. Object identity, interchange, and InvenTree
compatibility are core work and come before the domain pipelines.
Source tasks follow the [onboarding workflow](../guide/source-onboarding.md) and the
[TDD growth rule](../design/spec.md#ingestion-engine). Each source adds failing fixtures first, then
general engine changes, and reruns every earlier source suite plus a rebuild from the fixture
archive.

## Implementation Tasks

### Versioned exchange and synchronization -- `data-interchange`

#### interchange-contract

Exchange with any counterpart needs one versioned, documented shape for KN objects.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The [supply contract and identity keys](current/part-supply-model.md#identity-keys).
- User-visible outcome: The versioned interchange record and package-manifest schemas at `0.1.0`
  compile to JSON Schema before a runtime exporter exists. Stable object, field and verification
  records give every adapter one early compatibility boundary.
- Scope boundary: Object, identifier, field, relation, missingness, provenance, human verification,
  lifecycle, full/delta manifest and loss-report definitions. Snapshot queries, ZIP writing and
  CLI behavior belong to `interchange-package-export`.
- Data and artifact paths: `contracts/interchange/`, `src/kn/interchange/`, `tests/interchange/`.
- Execution path: Compile the record and manifest definitions; validate synthetic examples for
  each supply class, composite key, lifecycle state, field change and optional verification scope.
- Acceptance gates: Valid fixtures round-trip exactly; invalid references, missing reasons,
  versions and verification metadata fail with diagnostics. Full/delta and rights/loss metadata
  have fixed schemas. No runtime tracker, human projection, raw replay or counterpart is needed.
  `make ci` passes.
- Documentation target: A new `current/data-interchange.md` page listed in the
  [areas index](current.md#areas).

#### interchange-schema-evolution

Both the interchange contract and counterpart schemas will change. Each change must be classified
before it can break an exchange.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `interchange-contract`
- Dependencies: none.
- User-visible outcome: `kn interchange diff` classifies contract changes as compatible, additive,
  or breaking, and CI fails on an undersized version bump. Upgrade steps chain older packages to
  the current version. The same classifier compares normalized external schema snapshots for
  adapter profiles.
- Scope boundary: A diff keyed by field ID; the version-bump gate; the upgrade-step format and
  runner; extension data for unknown newer-minor fields; refusal of newer majors; older-version
  export with a loss report; the external schema-fact model with its `compatible`,
  `compatible_with_review`, and `breaking` classes. A second contract version exists only as a test
  fixture.
- Data and artifact paths: `contracts/interchange/upgrades/`, `src/kn/interchange/evolution/`,
  `tests/interchange/`, `tests/fixtures/interchange/`.
- Execution path: Write diff fixtures for every row of the specification's change table and every
  external change type, then the classifier and the upgrade runner.
- Acceptance gates: Each fixture change gets its declared class. An undersized bump fails the check.
  A `0.1.0` fixture package read through the chain equals direct fixture serialization at that version.
  Unknown newer-minor fields round-trip byte-identically, and a newer major is refused. An
  older-version export with an unmappable field is refused with a loss report.
- Documentation target: `current/data-interchange.md` listed in the
  [areas index](current.md#areas).

#### exchange-ledger-contracts

Bindings, plans and receipts must have stable storage before synchronization algorithms or a live
counterpart begin creating durable references.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `interchange-contract`
- Dependencies: The ledger and synchronization states in the specification, using synthetic
  counterpart IDs and authored object/version fixtures rather than a live service.
- User-visible outcome: Registered contracts define counterpart bindings, field ownership,
  three-way versions/hashes, plans, approvals, receipts, conflicts and resumable operation keys.
- Scope boundary: Schema, deterministic keys, uniqueness and version constraints, provenance,
  rights and verification references, and model-only replay. Counterpart calls, sync decisions,
  crash recovery and merge handling remain in `exchange-binding-ledger`.
- Data and artifact paths: `contracts/core/interchange/`, `src/kn/contracts/resources/`,
  `src/kn/interchange/ledger/`, `tests/interchange/`, `tests/integration/`.
- Execution path: Compile and rebuild the ledger with synthetic rows covering every state and
  every later receipt field; plant duplicate bindings, mismatched versions and incomplete keys.
- Acceptance gates: The compiled model preserves all three comparison versions and idempotency
  keys, rejects duplicate active bindings, and round-trips approvals/receipts with provenance.
  Fixture replay is deterministic without lineage CLI, a sync engine or a counterpart endpoint.
  `make ci` and integration checks pass.
- Documentation target: A new `current/data-interchange.md` page listed in the
  [areas index](current.md#areas).

#### interchange-package-export

The early interchange schema needs a runtime exporter once canonical selection and change
tracking are available.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Requires: `interchange-contract`
- Dependencies: The accepted interchange schema and manifest definitions.
- User-visible outcome: `kn interchange export` writes an atomic, verified deterministic ZIP
  from one snapshot; `kn interchange validate` checks a package against its declared version.
- Scope boundary: Runtime snapshot queries, full/delta selection, rights filtering and excluded
  counts, packaging and validation. Consume the early contracts without redefining their fields.
- Data and artifact paths: `src/kn/interchange/`, `$DATA_DIR/interchange/<run-id>/`,
  `tests/interchange/`.
- Execution path: Export rebuilt fixture objects, including a merged/retired object, changed
  fields, human review metadata and restricted evidence; verify the manifest and every file.
- Acceptance gates: Two exports are byte-identical and every hash verifies. Restricted data is
  absent and counted. Lifecycle redirects and delta watermarks remain correct. Optional human
  metadata preserves nulls, purpose and target version; unsupported fields appear in the loss
  report. A partial package never becomes visible. The shared [book-rights
  fixture](current/book-sources.md#export-exclusion) passes `check_export` for the package.
  `make ci` passes.
- Documentation target: `current/data-interchange.md` listed in the [areas index](current.md#areas).

#### exchange-binding-ledger

Repeated exchanges need durable bindings and sync state, so nothing is resent blindly or
overwritten unseen.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Requires: `exchange-ledger-contracts`
- Dependencies: none.
- User-visible outcome: The append-only exchange ledger in `$DATA_DIR/exchange/<counterpart>/`
  records bindings, per-field sync state, plans, and receipts, and rebuild replays it into the
  `interchange` schema. `kn lineage` shows outbound receipts.
- Scope boundary: The ledger format and replay, field ownership, echo suppression of values KN
  wrote, the three-way comparison, redirect handling for bindings of merged objects,
  duplicate-binding detection, and crash recovery that reads counterpart state instead of resending.
  No counterpart adapter.
  Consume the early exchange-ledger contract for every binding, version, plan and receipt; this
  task owns synchronization behavior rather than a second schema definition.
- Data and artifact paths: `contracts/core/interchange/`, `src/kn/interchange/ledger/`,
  `$DATA_DIR/exchange/`, `tests/interchange/`.
- Execution path: Use fixture ledgers and a fake counterpart that records calls. Cover every sync
  state and a crash between a call and its receipt.
- Acceptance gates: Replay reproduces bindings and sync state. Each three-way fixture gives its
  declared action. A counterpart value equal to KN's last write creates no claim, and a different
  value becomes a counterpart claim. Two bound objects that merge produce one redirect and one
  duplicate-binding conflict, and no write. A simulated crash recovers without a duplicate call.
- Documentation target: `current/data-interchange.md` listed in the
  [areas index](current.md#areas).

#### interchange-package-import

A package must come back into KN as evidence, with its identity and provenance intact.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Requires: `interchange-schema-evolution`, `interchange-package-export`
- Dependencies: none.
- User-visible outcome: `kn interchange import <package>` commits the original ZIP as a blob
  capture and loads it through the engine. KN IDs resolve directly for the same producer, and
  identifiers and attributes resolve them for other producers. Each imported claim cites the
  package and the original provenance reference.
- Scope boundary: The package source method under the same update policies (a package never
  clears or deletes by omission), rights checks on import, and round-trip tests. Packages from
  other producers default to `owner_private` rights until reviewed.
- Data and artifact paths: `src/kn/interchange/importer.py`, `tests/interchange/`,
  `tests/integration/`.
- Execution path: Export a fixture domain, rebuild empty, import, and compare.
- Acceptance gates: The round trip into an empty rebuild reproduces objects, KN IDs, values, missing
  reasons, and provenance references, including every mapped field of one row of each supply
  table (`tests/supply/fixtures.py`). A second import is idempotent. A delta package changes only
  its fields. An older upgradable package imports through the chain. A package with a forbidden
  licence is refused.
- Documentation target: `current/data-interchange.md` listed in the
  [areas index](current.md#areas).

#### data-interchange-implementation-audit

The interchange contract is the versioned external boundary, so a design flaw found after
counterparts depend on it costs a major contract version.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Requires: `interchange-contract`, `interchange-schema-evolution`, `exchange-ledger-contracts`,
  `interchange-package-export`, `exchange-binding-ledger`, `interchange-package-import`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Counterpart adapters build on a verified, versioned boundary. The audit
  record gives every check a result and every finding a disposition. The current-state page lists
  known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: semver rules and the diff classifier; upgrade steps across every supported
  version; package integrity and partial packages; binding uniqueness and field ownership; echo
  suppression under rounding, unit, and whitespace normalization; three-way conflict states; lost or
  duplicated receipts; a package from a newer contract version; loss reports; a second counterpart
  type through adapter profiles without contract changes. Fixes only; new behavior becomes plan
  tasks.
- Data and artifact paths: `contracts/interchange/`, `contracts/core/interchange/`,
  `src/kn/interchange/`, `tests/interchange/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
  Classify planted compatible and breaking diffs, import a package twice and out of order, plant an
  echo that differs only by rounding, and import a package that declares a newer minor version.
- Acceptance gates: Every planted diff gets its expected class. Repeated and reordered imports are
  idempotent. An echo never becomes a new claim. A package from an unknown major version is refused
  with a report. The shared [book-rights fixture](current/book-sources.md#export-exclusion) passes
  again. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/data-interchange.md` listed in the [areas index](current.md#areas).

### InvenTree adapter and upgrade -- `inventree-exchange`

#### provide-inventree-instance-access

Reading the owner's InvenTree instance needs access the owner grants and data boundaries the owner
sets.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Dependencies: The owner provides the instance's HTTPS site URL and, when the proxy uses its
  internal CA, the exported root certificate and its SHA-256 fingerprint for the instance profile.
  The owner also provides a dedicated `kn-exchange` InvenTree user with view-only roles
  `part_category`, `part`, and `purchase_order`, its token in the local environment, and the list
  of allowed resources. An agent prepares the access checklist and the instance profile template
  from the [vl-itree deployment
  facts](../design/integrations/inventree.md#the-vl-itree-deployment) and the `vl-itree` API user
  guide.
- User-visible outcome: A non-secret instance profile draft and a recorded access decision.
- Scope boundary: Access and facts only. Credentials stay out of Git. Write access is a separate
  decision in `approve-inventree-write-exchange`.
- Data and artifact paths: `interchange/inventree/instances/vl-itree.yaml`, and the task record.
- Execution path: The owner supplies access. The agent records the non-secret profile and checks
  the token with a read-only `GET /api/`.
- Acceptance gates: The instance answers with its software and API versions using the provided
  token, and the profile records the allowed resources.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### inventree-test-service

Compatibility claims need the target InvenTree release to test against, isolated from the owner's
instance.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: Docker Engine with Compose v2. The joint target release is InvenTree `1.7.3` (API
  version 570), pinned by the `vl-itree` release `v0.1.0`. Its
  [target release](../design/integrations/inventree.md#target-release) table gives the InvenTree,
  PostgreSQL, Redis, and Caddy image tags and digests.
- User-visible outcome: `make inventree-up` and `make inventree-down` run the target release in
  the Compose `inventree` profile with its own database. `INVENTREE_RELEASE=<tag>` starts a
  candidate release beside it for the upgrade check. A seed command loads one synthetic catalogue:
  companies, manufacturer parts, supplier parts, price breaks, parameter templates, parameters,
  categories, parts, and attachment links.
- Scope boundary: Test-only services on an internal network with loopback access for tests, a
  TLS proxy with a generated test CA so that certificate verification is exercised, generated
  non-secret credentials, the seed script, and the four image tags and digests plus the
  `vl-itree` release tag in `deploy/versions.yaml`. No connection to an owner instance.
- Data and artifact paths: `deploy/compose.yaml`, `deploy/inventree/`, `deploy/versions.yaml`,
  `tests/fixtures/inventree/seed/`, `Makefile`.
- Execution path: Pin the four images by the tags and digests of `vl-itree` `v0.1.0`, start them
  from empty volumes, and seed the service through the API.
- Acceptance gates: The target release reaches healthy from empty volumes, and `GET /api/` reports
  version `1.7.3` and API version 570. The seed loads the
  catalogue, and the API reports the expected counts. No port is published beyond loopback.
  `make ci` stays green without Docker.
- Documentation target: A new `current/inventree-exchange.md` page listed in the
  [areas index](current.md#areas).

#### align-vl-itree-release

`vl-itree` must run exactly the target InvenTree release that KN is tested against, over TLS, and
with changed passwords, because it can run on another machine.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `inventree-test-service`
- Dependencies: The `vl-itree` release `v0.1.0` pins InvenTree `1.7.3` and meets the
  [vl-itree requirements](../design/integrations/inventree.md#vl-itree-requirements) in the
  repository. The owner deploys it on the instance through the release's one-time migration:
  offline backup, password rotation, TLS settings, and start. The owner then reports the HTTPS
  site URL, the certificate mode, and, in `internal` mode, the root certificate fingerprint. A
  later target passes `inventree-upgrade-check` and gets a new `vl-itree` release tag.
- User-visible outcome: `vl-itree` runs the target release from pinned images, serves HTTPS to
  other machines, and refuses to start with unchanged passwords. `deploy/versions.yaml` records
  InvenTree `1.7.3`, its image digest, and the `vl-itree` release tag `v0.1.0`.
- Scope boundary: The
  [vl-itree requirements](../design/integrations/inventree.md#vl-itree-requirements) and their
  deployment, in the `vl-itree` repository. KN never deploys `vl-itree`.
- Data and artifact paths: The `vl-itree` release tag `v0.1.0`, `deploy/versions.yaml`, and the
  task record.
- Execution path: The owner migrates and deploys the release. The agent records the versions that
  the instance reports over HTTPS.
- Acceptance gates: The instance reports version `1.7.3` and API version 570 over verified TLS
  from another machine. Its image reference matches `deploy/versions.yaml`. The launcher refuses
  a default password.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### inventree-schema-registry

The adapter must know which InvenTree API it is talking to, and must notice when an instance stops
matching the reviewed target.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `inventree-test-service`, `data-interchange-implementation-audit`
- Dependencies: The pinned test service.
- User-visible outcome: `kn inventree probe --instance <id>` reports the software version, API
  version, schema digest, and selected profile. `kn inventree schema capture` archives the API
  root and the OpenAPI schema to WARC and writes a normalized snapshot with its digest to
  `interchange/inventree/schemas/<api-version>/`. `kn inventree schema diff` reports the
  compatibility of two snapshots for the mapped subset.
- Scope boundary: The probe, capture, normalization into schema facts, and the reviewed snapshot
  of the target release. Classifier fixtures for the
  [documented change kinds](../design/integrations/inventree.md#diff-classifier-fixtures). The
  design page's verification items, checked on the target release. No snapshots of earlier
  releases.
- Data and artifact paths: `src/kn/interchange/inventree/`, `interchange/inventree/schemas/`,
  `tests/interchange/inventree/`, `tests/fixtures/inventree/`.
- Execution path: Capture the target release twice, compare the digests, and run the classifier
  over mutated copies of the snapshot.
- Acceptance gates: Two captures give identical normalized digests. Planted removals, renames,
  read-only changes, filter renames, and endpoint moves of mapped fields are `breaking`, and an
  added optional field is `compatible`. An unreachable or non-InvenTree host fails with a declared
  error code.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### inventree-adapter-profiles

The target release needs one reviewed mapping to the interchange contract, with a safe policy for
instances that drift from it.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `inventree-schema-registry`
- Dependencies: The [resource mapping](../design/integrations/inventree.md#resource-mapping).
- User-visible outcome: The target profile in `interchange/inventree/profiles/` maps each resource
  in the design page to interchange field IDs. It records endpoints, filters, cursors, the binding
  location, capability flags, default field owners, and a loss report. The probed schema digest
  selects the profile.
- Scope boundary: The target profile, the drift policy (reads only on a compatible diff, writes
  refused), and a validator that resolves every mapped field in the target snapshot.
- Data and artifact paths: `interchange/inventree/profiles/`,
  `src/kn/interchange/inventree/profiles.py`, `tests/interchange/inventree/`.
- Execution path: Validate the profile against the target snapshot, and generate the loss report
  from the supply model.
- Acceptance gates: Every mapped field resolves in the target snapshot. The loss report classifies
  every supply field as native, parameter, metadata, or not representable. A drifted schema is
  refused for writes, and allowed for reads only with a compatible diff.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### inventree-read-import

InvenTree data must enter KN as evidence matched to existing objects, and change them only through
the update policies.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `inventree-adapter-profiles`, `data-interchange-implementation-audit`
- Dependencies: The pinned test service. No owner instance is used here.
- User-visible outcome: An InvenTree instance profile runs as an `adapter_api` source through
  `kn source run` and `kn source replay`. Allowlisted resources are archived, mapped through the
  profile, change-tracked per record, and resolved to KN IDs. Identity resolves by binding, then
  source-qualified ID, then MPN and manufacturer or supplier and SKU, then scored match.
  Owner-entered values carry the `owner_entered` rank, and values KN wrote come back as echoes.
- Scope boundary: The instance profile schema (crawler blocks plus `exchange`), `owner_private`
  rights, the resource allowlist, `limit` pagination, `updated` cursors where declared and
  otherwise full listings compared by record hash, metadata binding reads, the
  `counterpart_missing` binding state, HTTPS with certificate verification and an optional CA
  file for non-loopback instances, and the instance template. No writes.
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

#### inventree-write-export

KN knowledge must reach InvenTree only through deterministic, approved, verifiable plans.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `inventree-read-import`
- Dependencies: none.
- User-visible outcome: `kn inventree plan` writes a dry-run plan with per-field changes, owners,
  conflicts, a loss report, and a request estimate. `kn inventree apply --plan <id>` applies an
  approved plan in dependency order, with idempotent writes, metadata bindings, read-back checks,
  and receipts. Exchange conflicts reach the review queue.
- Scope boundary: Writes for companies, parameter templates, manufacturer parts, supplier parts,
  price breaks, parameters, and attachment links. Part and category creation sits behind an
  export-profile flag. No deletion. Only licence-filtered values. Throttling and request budgets
  apply. Apply refuses an instance profile without a write approval reference, and an instance
  whose schema digest differs from the profile.
- Data and artifact paths: `src/kn/interchange/inventree/export/`, `$DATA_DIR/exchange/inventree/`,
  `tests/interchange/inventree/`.
- Execution path: Work fixture-first with recorded responses, then run live on the test service.
- Acceptance gates: A plan is deterministic. A second apply is a no-op. Every written value reads
  back equal. A manual InvenTree edit to a KN-owned field is imported as an owner claim and never
  overwritten. A no-redistribution value never appears in a plan. An unapproved or drifted instance
  refuses to apply. The shared [book-rights fixture](current/book-sources.md#export-exclusion)
  passes `check_export` for the plan.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### inventree-upgrade-check

InvenTree releases arrive on their own schedule. Each candidate must be checked before `vl-itree`
or the joint target moves to it.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `inventree-write-export`
- Dependencies: The candidate release image, pulled by tag and digest.
- User-visible outcome: `kn inventree upgrade-check --release <tag>` starts the candidate beside
  the target, seeds it, captures and diffs its schema, runs the import and export suite against
  it, and writes a compatibility report. The report lists the profile changes needed before
  `vl-itree` may move.
- Scope boundary: The command, the report, and the procedure for promoting a candidate to the joint
  target (new snapshot, new or extended profile, version manifest, and the matching `vl-itree`
  tag). No change to a live instance.
- Data and artifact paths: `src/kn/interchange/inventree/upgrade.py`,
  `$DATA_DIR/exchange/upgrade-check/<run-id>/`, `docs/guide/inventree-upgrade.md`,
  `tests/interchange/inventree/`.
- Execution path: Run the check with the target as its own candidate, then with a fixture
  candidate whose schema carries planted changes.
- Acceptance gates: The target checked against itself reports `compatible` and a passing suite.
  The fixture candidate reports each planted change with its class and the affected profile
  fields. A failing suite blocks promotion.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### inventree-exchange-implementation-audit

InvenTree is an uncontrolled third party, so drift, permission, and partial-failure handling must
hold before the owner's inventory depends on the adapter.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `inventree-test-service`, `inventree-schema-registry`, `inventree-adapter-profiles`,
  `inventree-read-import`, `inventree-write-export`, `inventree-upgrade-check`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. The checks run against the
  test service on the target release. `vl-itree-read-acceptance` and `vl-itree-write-acceptance`
  stay open and are reviewed for the readiness of their inputs.
- User-visible outcome: Owner instance runs start from a verified adapter. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: probe and drift handling, with reads only on a compatible diff and writes
  refused; token expiry and permission errors per role; throttling with `429` and `Retry-After`;
  `limit` pagination under concurrent edits; locked objects (`409`); partial failure during apply,
  with resume and read-back; duplicated InvenTree objects and metadata KN IDs without bindings; echo
  suppression for values InvenTree normalizes; refusal of non-loopback plain HTTP; the upgrade check
  against the next release. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/inventree/`, `src/kn/interchange/inventree/`,
  `interchange/inventree/`, `tests/interchange/inventree/`, `docs/impl/plan.md`, and the task
  record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Stop an
  apply midway and resume it. Plant a `409`, a `429`, a revoked token, and an edited schema
  snapshot, and duplicate a bound part in the test service.
- Acceptance gates: An interrupted apply resumes without duplicate writes. Each planted error maps
  to its error code and stops or retries as the specification states. A duplicated bound part is a
  conflict. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/inventree-exchange.md` listed in the [areas
  index](current.md#areas).

### Owner instance exchange and calibration -- `counterpart-acceptance`

#### vl-itree-read-acceptance

The owner's instance must import correctly on the target release before any write is proposed.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: RUN NEEDED
- Requires: `inventree-exchange-implementation-audit`, `provide-inventree-instance-access`,
  `align-vl-itree-release`
- Human prerequisites: `align-vl-itree-release`, `provide-inventree-instance-access`
- Dependencies: Read access to `vl-itree` on the target release over HTTPS, its CA certificate if
  it uses the proxy's internal CA, and network access to it from the run host.
- User-visible outcome: An archived schema capture and a read-only import of `vl-itree`, with the
  reviewed instance profile, and a report of losses, unmapped resources, identity matches, and
  update-policy outcomes.
- Scope boundary: Read-only capture and import within a request budget. No writes.
- Data and artifact paths: `interchange/inventree/instances/vl-itree.yaml`, `$KN_RAW_ARCHIVE_DIR`,
  `$DATA_DIR/exchange/vl-itree/<run-id>/`, and the task record.
- Execution path: Probe, confirm the target digest, capture, and import. Then replay the import
  without network.
- Acceptance gates: The probe matches the target snapshot digest over verified TLS. The replay gives
  identical KN objects. Every unmapped native field is listed with a reason. The request count stays
  within the budget.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### approve-inventree-write-exchange

Writing KN knowledge into the owner's inventory is the owner's authorization.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `inventree-write-export`, `vl-itree-read-acceptance`
- Dependencies: An agent prepares a dry-run plan against `vl-itree` with its loss report and
  conflicts, and proposes the export profile and field ownership.
- User-visible outcome: An approval reference in the instance profile, a write-capable token for
  `kn-exchange` with the fewest roles the export profile needs, and the approved first plan ID.
- Scope boundary: Write authorization, the export profile, field ownership, and whether part and
  category creation is enabled.
- Data and artifact paths: `interchange/inventree/instances/vl-itree.yaml`, and the task record.
- Execution path: The owner reviews the dry run, then approves, narrows, or rejects it.
- Acceptance gates: The decision is recorded, and `kn source validate` accepts the instance profile
  with its write approval.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### identity-match-calibration

Match probabilities mean something only after they are measured on real records.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: RUN NEEDED
- Research: yes
- Requires: `vl-itree-read-acceptance`
- Human prerequisites: `align-vl-itree-release`, `provide-inventree-instance-access`
- Dependencies: Archived authorized samples that carry authoritative identifiers, starting with the
  `vl-itree` read import and the first vendor sources. Owner-labeled pairs are optional. The
  [match resolution](current/object-identity.md#match-resolution) gates, including the veto by a
  disagreeing discriminating attribute, define which held-out pairs count as automatic links.
- User-visible outcome: A calibration report per class gives precision and recall at both
  thresholds and the calibration error per probability band. Profiles that meet the gate are marked
  `calibrated` and may auto-link.
- Scope boundary: Ground truth comes from pairs proven by authoritative identifiers, with those
  identifiers masked, plus reviewer decisions. Weights and thresholds change only through reviewed
  profile edits. No learned matcher.
- Data and artifact paths: `contracts/core/identity/match-profiles/`,
  `$DATA_DIR/identity-eval/<run-id>/`, `tests/identity/`, and the task record.
- Execution path: Replay the archived samples, build masked pair sets, and fit and evaluate weights
  on held-out folds.
- Acceptance gates: Each calibrated class reaches at least 0.99 precision at the link threshold on
  at least 200 held-out positive pairs. A class that misses the gate stays review-only. That is a
  valid negative result, recorded in the closed-research register.
- Documentation target: `current/object-identity.md` listed in the [areas index](current.md#areas).

#### vl-itree-write-acceptance

The first write into the owner's inventory must apply exactly as approved and verify itself.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: RUN NEEDED
- Requires: `approve-inventree-write-exchange`, `inventree-exchange-implementation-audit`
- Human prerequisites: `align-vl-itree-release`, `approve-inventree-write-exchange`,
  `provide-inventree-instance-access`
- Dependencies: The write approval, and a write-capable token for the `kn-exchange` user in the
  environment.
- User-visible outcome: The approved first plan is applied to `vl-itree` with receipts and
  read-back. A re-import shows the written values bound to unchanged KN IDs.
- Scope boundary: The approved plan only. Later exchanges use the same commands.
- Data and artifact paths: `$DATA_DIR/exchange/vl-itree/`, and the task record.
- Execution path: Re-plan, confirm the plan equals the approved one, apply, re-import, and compare.
- Acceptance gates: Every read-back is equal. A second apply is a no-op. KN IDs and bindings are
  unchanged after the re-import. Any read-only or lost field is in the report.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### counterpart-acceptance-implementation-audit

Verify the owner instance exchange and calibration handoff against its specification and the next consumer.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: RUN NEEDED
- Requires: `vl-itree-read-acceptance`, `identity-match-calibration`, `vl-itree-write-acceptance`
- Human prerequisites: `align-vl-itree-release`, `approve-inventree-write-exchange`,
  `provide-inventree-instance-access`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Reconcile the authorized read and write receipts against the owner-approved
  fields. Recompute held-out precision with authoritative identifiers masked and
  verify the calibration decision.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: [Current-state areas](current.md#areas).

### Space collection and replay -- `space-elt`

#### space-domain-contracts

Canonical space tables must represent the preserved source examples without conflating their meanings.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: [Space domain model](../design/domains/space.md#domain-model) and the initial
  [space example dataset](current/data-contracts.md#source-preservation-and-import).
- User-visible outcome: The `space` schema holds every pilot table, with claim links,
  coverage-kind and availability vocabularies, and space selection policies.
- Scope boundary: Contracts, domain policies, and fixtures. No source parsers.
  Adopt common identity, evidence and verification traits and declare extension points for source
  mappings. SQL/fixture rebuilds validate this task without a running ingestion pipeline.
  Resolve the physical/field-ID boundary between existing SATCOM snapshot projections and
  canonical space tables now. Never register two contracts over the same table or reinterpret
  imported rows as canonical facts. Any required internal rename has an explicit adapter/backfill
  mapping that preserves all source files, cells and snapshot identifiers.
- Data and artifact paths: `domains/space/contracts/`, `src/kn/domains/space/`,
  `tests/domains/space/`.
- Execution path: Write the contracts from the design page, add the missing ontology classes as
  reviewed seed rows as needed, compile, and rebuild. Resolve the two pending seed relations
  (regulatory Activity and EUSPA concept endpoints) without conflating classes and concepts.
- Acceptance gates: Every table compiles and rebuilds. Fixtures prove that planned and actual
  launches, cataloged and operational status, and recurring and one-time tariff amounts cannot be
  stored in the same field. Reuse the real SATCOM mixture to preserve model versus individual
  spacecraft identity, mass bases, claim qualifiers, financial bases and missing reasons.
- Documentation target: A new `current/space-domain.md` page listed in the
  [areas index](current.md#areas).

#### space-source-terms-review

Space sources need documented terms and limits before any sample is fetched.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Research: yes
- Dependencies: Public documentation for CelesTrak, Launch Library 2, Natural Earth, and the four
  candidate operators' terms of use.
- User-visible outcome: A terms dossier per pilot source (licence, rate limits, permitted access,
  redistribution, current API edition) and catalogue state `investigating`.
- Scope boundary: Documentation only; no data endpoints are called.
- Data and artifact paths: `domains/space/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template for each source and flag operator sites whose terms
  forbid automated access, so those go to the curated method.
- Acceptance gates: Every pilot source has a dossier or a recorded blocker. A source with
  prohibitive terms is valid as a negative result.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### authorize-space-source-sampling

Fetching any space data sample needs the owner's authorization.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-source-terms-review`
- Dependencies: The terms dossiers. An agent proposes a request budget per source.
- User-visible outcome: A recorded authorization per pilot source, with budget, scope, and
  conditions, and catalogue state `sampling_authorized`.
- Scope boundary: Bounded sampling only, not scheduled collection.
- Data and artifact paths: `domains/space/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows, or rejects it.
- Acceptance gates: Each pilot source has a decision and budget, or a rejection with its reason.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-celestrak-gp

Catalog identity and constellation snapshots start from CelesTrak GP data.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `authorize-space-source-sampling`, `space-domain-contracts`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization with a request budget. The CelesTrak usage policy.
- User-visible outcome: Selected constellation groups load as orbital element sets, spacecraft
  identities (NORAD and COSPAR as separate identifiers), and membership candidates with snapshot
  counts.
- Scope boundary: OMM JSON for the authorized groups only. No ephemeris, no coverage, and no
  operational status from orbit data. Engine improvements found here go into the core.
- Data and artifact paths: `domains/space/sources/celestrak_gp.yaml`,
  `src/kn/domains/space/celestrak.py`, `tests/fixtures/space/celestrak_gp/`,
  `$KN_RAW_ARCHIVE_DIR/captures/space/`.
- Execution path: Follow the onboarding workflow steps 3-4: bounded sample capture, investigation
  report, config, parser, sanitized fixtures, and failing tests first.
- Acceptance gates: Fixtures and the authorized sample load. A rerun creates no duplicates. A
  6-digit catalog number round-trips. The rebuild reproduces the result. All earlier suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-launch-library

Launch events, vehicles, providers, and pads come from Launch Library 2.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-celestrak-gp`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization covering Launch Library 2. Its current rate limits and API
  version.
- User-visible outcome: Agencies, launcher configurations, launch events (scheduled and actual
  separate), pads, and manifest associations load with qualified IDs.
- Scope boundary: Upcoming and historical launches within the budget. Manufacturer and provider
  stay separate relations. The pad geometry precision is recorded.
- Data and artifact paths: `domains/space/sources/launch_library.yaml`,
  `src/kn/domains/space/launch_library.py`, `tests/fixtures/space/launch_library/`.
- Execution path: Follow the onboarding steps 3-4, with pagination and incremental cursors through
  the general engine.
- Acceptance gates: Planned and actual launches stay distinct. Payload links never invent
  spacecraft. Identities reconcile with CelesTrak only through qualified IDs. All earlier suites
  pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-natural-earth

Maps need versioned, licence-reviewed reference boundaries.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-launch-library`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization and the Natural Earth terms. The neutral-boundary policy
  wording.
- User-visible outcome: Country polygons load with edition, validity, simplified BI copies, and
  the boundary-policy note.
- Scope boundary: A manual file source using the reviewed archive format for the release package.
  No disputed-border judgments.
- Data and artifact paths: `domains/space/sources/natural_earth.yaml`,
  `tests/fixtures/space/natural_earth/`.
- Execution path: Use a bulk-file method through the engine, PostGIS validity checks, and
  antimeridian fixtures.
- Acceptance gates: Every geometry is valid or repaired with an audit record. The originals are
  kept. All earlier suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-operator-disclosures

Service, tariff, and coverage facts need cited operator evidence.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-natural-earth`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Sampling authorization covering cited-page capture. A curator for at least two
  providers.
- User-visible outcome: Curated observations for at least two of the four candidate providers load
  as services, plans, tariff observations, metrics, and country-level coverage. Each carries a
  coverage kind, an availability status, and missing-price reasons.
- Scope boundary: Curated files and permitted page captures only. No address-based checks, no
  private endpoints, and no orbit-derived coverage.
- Data and artifact paths: `domains/space/curation/`, `domains/space/sources/operator_disclosures.yaml`,
  `tests/fixtures/space/operator_disclosures/`.
- Execution path: Write the curated-file schema for SATCOM observations from the design page, and
  fixture-first tests for comparability rules.
- Acceptance gates: Tariff fixtures keep recurring and one-time amounts, currency, tax, class, and
  date separate. A missing price records its reason. Coverage never comes from orbits. All earlier
  suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-elt-integration-gate

The space domain must prove its acceptance criteria on archived samples before dashboards.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-operator-disclosures`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Archived authorized samples from every pilot source.
- User-visible outcome: One command rebuilds the space domain from the archive and runs the
  identity, time, provenance, and conflation checks.
- Scope boundary: Verification and fixes in the existing parsers and engine. No new sources.
- Data and artifact paths: `tests/domains/space/`, `$DATA_DIR/runs/<run-id>/`.
- Execution path: Rebuild, query the acceptance assertions, and record source-specific limitations.
- Acceptance gates: Every [space ELT](../design/spec.md#space-elt) evaluation holds on archived
  samples. Provenance lookup works for a sampled fact from each source. The rebuild is identical
  twice.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-elt-implementation-audit

The space domain is the first real pilot, so the patterns its sources set are copied by every later
domain.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-domain-contracts`, `space-source-terms-review`, `space-source-celestrak-gp`,
  `space-source-launch-library`, `space-source-natural-earth`,
  `space-source-operator-disclosures`, `space-elt-integration-gate`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Later domains copy verified source patterns. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: source terms recorded and enforced per source; element set epochs, time
  scales, and stale element sets; NORAD ID reuse and catalog identity; scheduled and actual launch
  events and their revisions; boundary editions and disputed territories; operator claims with dates
  and conditions; source-specific code that belongs in configuration; the optional Space-Track and
  regulatory sources without contract changes. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/space/`, `src/kn/domains/space/`, `tests/domains/space/`,
  `tests/fixtures/space/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Replay
  a revised launch event, a stale element set, and a boundary edition change, and run each source
  suite alone and together.
- Acceptance gates: Revisions update events through the update policy without duplicates. Stale or
  superseded inputs are marked, not shown as current. Each source suite passes alone and together.
  Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### approve-space-source-enablement

Scheduled collection of space sources needs maintainer approval after review.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-elt-implementation-audit`
- Dependencies: The investigation reports, passing fixtures, and the crawler configurations. An
  agent prepares the approval checklist.
- User-visible outcome: Approval references recorded in each crawler configuration, and catalogue
  state `approved`.
- Scope boundary: Licence, rate, permission, and redistribution sign-off per source.
- Data and artifact paths: `domains/space/sources/`, and the task record.
- Execution path: The maintainer reviews each checklist. The agent records the approvals, and
  `kn source validate` confirms them.
- Acceptance gates: Every enabled source validates with an approval reference. A rejected source
  stays disabled.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

### Evidence vault export -- `obsidian-export`

#### obsidian-export-core

Users need a safe, read-only Obsidian subset of the knowledge base.

- Serves: `obsidian-export` -- [Obsidian export](../design/spec.md#obsidian-export)
- Agent status: CLEAR
- Dependencies: none.
- User-visible outcome: `kn export obsidian --profile <id>` writes a verified vault
  ZIP and manifest from one snapshot.
- Scope boundary: Profiles, the snapshot read, deterministic notes and links, rights filtering,
  limits, safe paths, the manifest, and the atomic ZIP. No scheduling and no writeback.
- Data and artifact paths: `src/kn/export/obsidian/`, `domains/fixture/exports/`,
  `$DATA_DIR/exports/`, `tests/export/`.
- Execution path: Fixture-domain tests for link closure, explicit references, escaping, traversal
  names, oversized selections, and restricted rights.
- Acceptance gates: Manifest hashes verify. Every internal link resolves or is an explicit
  reference. A repeated export is identical. Restricted content and secrets are absent. An oversized
  selection is refused. The shared [book-rights fixture](current/book-sources.md#export-exclusion)
  passes `check_export` for the vault.
- Documentation target: A new `current/obsidian-export.md` page listed in the
  [areas index](current.md#areas).

#### obsidian-space-profile

The SATCOM knowledge needs a reviewed export profile on real data.

- Serves: `obsidian-export` -- [Obsidian export](../design/spec.md#obsidian-export)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`, `obsidian-export-core`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Rights flags recorded by the space sources.
- User-visible outcome: A `satcom_public` profile exports constellations, services, launchers,
  organizations, concepts, sources, and evidence, with separate `en` and `uk` vaults.
- Scope boundary: Profile definition and verification on space data. No new export features.
- Data and artifact paths: `domains/space/exports/`, `tests/export/`.
- Execution path: Export from a rebuilt fixture archive and open the vault structure in tests.
- Acceptance gates: Both vaults verify. Excluded-rights counts match the source flags. The size
  stays within limits.
- Documentation target: `current/obsidian-export.md` listed in the
  [areas index](current.md#areas).

#### obsidian-export-implementation-audit

Exported vaults leave KN's control, so a rights, link, or determinism defect cannot be withdrawn
once a vault is shared.

- Serves: `obsidian-export` -- [Obsidian export](../design/spec.md#obsidian-export)
- Agent status: CLEAR
- Requires: `obsidian-export-core`, `obsidian-space-profile`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Shared vaults come from a verified, deterministic export. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: rights and licence filtering across notes, attachments, and front matter;
  deterministic names and content; stable links when objects merge, split, or retire; file-name
  safety across operating systems, including reserved names, length, case collisions, and Cyrillic;
  text language and fallback metadata; vault verification; export after the knowledge base
  changes; further domain profiles. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/export/obsidian/`, `domains/<domain>/exports/`, `tests/export/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Export
  twice and compare bytes, export after a merge and a retire, and plant a restricted value, names
  that differ only in case, and a reserved file name.
- Acceptance gates: Two exports give identical bytes. No restricted value appears in the vault,
  and the shared [book-rights fixture](current/book-sources.md#export-exclusion) passes again.
  Links to merged or retired objects resolve to successors. File names are valid on Linux, macOS,
  and Windows. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted,
  and every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in
  the plan.
- Documentation target: `current/obsidian-export.md` listed in the [areas index](current.md#areas).

### Scheduled space ingestion -- `orchestration`

#### kestra-service

Scheduled ingestion needs a pinned orchestrator without host-level privileges.

- Serves: `orchestration` -- [Orchestration](../design/spec.md#orchestration)
- Agent status: CLEAR
- Dependencies: A pinned Kestra OSS release whose Process task runner is confirmed.
- User-visible outcome: Kestra runs with its own `kestra` database. A dedicated non-root image
  holds the pinned `kn` package and runs `kn source run`.
- Scope boundary: The service, the runner image, and internal networking. The UI uses English.
  Proxy authentication comes in `reverse-proxy-auth`. No Docker socket.
- Data and artifact paths: `deploy/compose.yaml`, `deploy/kestra/`, `deploy/versions.yaml`.
- Execution path: Pin by digest, check that a smoke flow runs `kn info` through the Process runner,
  and record the confirmed release behavior.
- Acceptance gates: The smoke flow succeeds. No container mounts the Docker socket. Runner
  processes are non-root.
- Documentation target: A new `current/orchestration.md` page listed in the
  [areas index](current.md#areas).

#### kestra-flow-generation

Schedules must follow reviewed crawler configurations, not hand-edited flows.

- Serves: `orchestration` -- [Orchestration](../design/spec.md#orchestration)
- Agent status: CLEAR
- Requires: `kestra-service`
- Dependencies: Scoped Kestra API credentials in the environment.
- User-visible outcome: `kn flows generate` and `kn flows deploy` produce one flow per enabled
  source with a UTC cron schedule (namespace `kn.<domain>`, concurrency 1, transient-only
  retries) and detect drift.
- Scope boundary: Generation, deployment, the drift check, and debounced dbt refresh hooks for
  approved cron profiles.
- Data and artifact paths: `src/kn/orchestration/`, `generated/kestra/`, `tests/orchestration/`.
- Execution path: Golden-file tests for generated YAML, plus a deployment test against the local
  service.
- Acceptance gates: Generation is byte-identical twice. Disabled and operator-initiated sources
  yield no flows. Drift is reported.
- Documentation target: `current/orchestration.md` listed in the [areas index](current.md#areas).

#### scheduled-space-ingestion

Approved space sources must run unattended within their budgets.

- Serves: `orchestration` -- [Orchestration](../design/spec.md#orchestration)
- Agent status: RUN NEEDED
- Requires: `kestra-flow-generation`, `approve-space-source-enablement`,
  `space-elt-implementation-audit`
- Human prerequisites: `approve-space-source-enablement`, `authorize-space-source-sampling`
- Dependencies: Enablement approval and a declared run window (default 72 hours) on a host with
  network access.
- User-visible outcome: Approved space sources run on schedule with recorded statuses, budgets, and
  freshness.
- Scope boundary: The declared window only. Kill-and-retry and restart checks are included.
- Data and artifact paths: `$KN_RAW_ARCHIVE_DIR/captures/space/`, `$DATA_DIR/runs/`, and the
  task record.
- Execution path: Deploy the flows, run the window, kill one worker mid-run, and restart the stack
  once.
- Acceptance gates: Every scheduled slot has a run with a declared status. Request counts stay
  within budgets. The killed run retries without duplicates. Checkpoints survive the restart.
- Documentation target: `current/orchestration.md` listed in the [areas index](current.md#areas).

#### orchestration-implementation-audit

Generated flows run unattended, so scheduling, secrets, and failure handling must hold before real
sources run on them.

- Serves: `orchestration` -- [Orchestration](../design/spec.md#orchestration)
- Agent status: RUN NEEDED
- Requires: `kestra-service`, `kestra-flow-generation`, `scheduled-space-ingestion`
- Human prerequisites: `approve-space-source-enablement`, `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. Review the scheduled run
  and its recorded source budgets.
- User-visible outcome: Unattended runs start from verified, generated flows. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: flows generated only from reviewed configurations, with no hand edit
  surviving a deploy; deterministic generation; overlapping runs and concurrency limits; retries
  within source budgets; missed schedules after downtime; time zones and daylight-saving changes;
  secrets kept out of flow definitions and logs; removal of flows for disabled sources; Kestra
  upgrades against pinned versions. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/kestra/`, `src/kn/orchestration/`, `generated/kestra/`,
  `tests/orchestration/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
  Generate twice and compare, disable a source and redeploy, simulate downtime across a schedule,
  and search flows and logs for a planted secret.
- Acceptance gates: Generation is byte-identical. A disabled source has no deployed flow.
  Overlapping runs of one source are prevented. No secret appears in a flow or log. Every finding
  has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix starts from a
  failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/orchestration.md` listed in the [areas index](current.md#areas).

### Space analytics and dashboards -- `space-dashboards`

#### superset-service

Dashboards need a pinned, bilingual, read-only BI service.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Dependencies: A pinned Superset release that bundles a `uk` catalog.
- User-visible outcome: Superset runs with `en` and `uk` enabled, its own `superset` metadata
  database, a read-only `analytics` connection, and SQL Lab restrictions.
- Scope boundary: The service, roles, the overlay catalog for missing critical strings, and
  configuration. The proxy comes later, so Superset binds only to the internal network until then.
- Data and artifact paths: `deploy/superset/`, `deploy/compose.yaml`, `deploy/versions.yaml`.
- Execution path: Pin by digest, check the language switch, and test that the read-only role cannot
  reach other schemas.
- Acceptance gates: Both locales render. SQL Lab cannot read `raw`, `evidence`, or domain schemas
  directly. Timeouts and row limits apply through database roles.
- Documentation target: A new `current/space-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### space-analytics-marts

Dashboards may read only reviewed, tested marts.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: dbt Core and dbt-postgres in an isolated, pinned tool environment.
  [Source status projection](current/source-management.md#source-health-and-freshness)
  for the operations mart.
- User-visible outcome: The `analytics` schema holds every space mart in the
  [design](../design/domains/space.md#analytical-marts), with localized label joins and freshness
  models. The operations mart uses source status for stream health and freshness.
- Scope boundary: The dbt project, tests, sources from generated definitions, and freshness. No
  dashboards.
- Data and artifact paths: `analytics/dbt/`, `generated/dbt/`, `tests/analytics/`.
- Execution path: Build against the rebuilt fixture archive, with dbt tests for keys,
  comparability filters, and unknown handling.
- Acceptance gates: `dbt build` passes on fixtures and archived samples. No mart turns unknown into
  zero. Incomparable tariffs are filtered. Operations mart rows agree with source status for a
  fixture stream before and after an archive replay. The shared [book-rights
  fixture](current/book-sources.md#export-exclusion) passes `check_export` for every mart that reads
  evidence.
- Documentation target: `current/space-dashboards.md` listed in the
  [areas index](current.md#areas).

#### dashboards-as-code

Dashboards must deploy reproducibly from one definition in both locales.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `superset-service`
- Dependencies: The pinned Superset import and export API.
- User-visible outcome: `kn dashboards build` and `kn dashboards deploy` generate `en` and `uk`
  twin bundles with stable UUIDs from a semantic definition and detect drift.
- Scope boundary: The generator, deployment, and drift check, plus a fixture dashboard. Space
  content comes in the next task.
- Data and artifact paths: `src/kn/dashboards/`, `analytics/dashboards/`, `tests/dashboards/`.
- Execution path: Golden bundle tests, and a deploy test against the local service.
- Acceptance gates: Bundles are identical twice. The twins share datasets and filters. Drift is
  reported. Interface catalogs stay separate from data text; fixtures cover requested-language,
  English, and original fallback with the selected language and provenance visible.
- Documentation target: `current/space-dashboards.md` listed in the
  [areas index](current.md#areas).

#### analyst-fact-explanation

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `space-analytics-marts`, `dashboards-as-code`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The read-only [lineage view](current/object-identity.md#lineage-lookup), which
  counts withheld rows for operators; this view must leave no restricted value, locator or count.
  A fact version's outcome, deciding criterion and runner-up describe the version when it opened
  ([finding EMA-06](records/0053-evidence-model-evidence-model-implementation-audit.md#findings)).
  Competing values come from the claims current at the as-of time, read through the version's
  selection outcomes without claims superseded by then.
- User-visible outcome: An analyst can open "Why this fact?" on a selected value and see why
  it won, the evidence, permitted alternatives, and any applicable review decision.
- Scope boundary: Shared read-only analytics projection and bilingual dashboard detail view.
- Data and artifact paths: `analytics/dbt/`, `analytics/dashboards/`, `tests/dashboards/`.
- Execution path: Pass the canonical fact key and snapshot from the dashboard to the detail view.
  Reuse the audience-specific selection result and policy reason from the evidence model.
- Acceptance gates: From a fixture dashboard in each locale, verify the displayed winner, unit,
  rule, source locator, competing value, and review reason at two as-of dates. An unresolved
  conflict shows its reason. Restricted evidence leaves no value, locator, or count in the view.
  Human verification shows its optional time, reviewer, scope/version and decision, or an explicit
  unreviewed/stale state, independently of source verification labels and data observation dates.
- Documentation target: `current/space-dashboards.md` listed in the [areas index](current.md#areas).

#### space-dashboard-bundles

Operators need the SATCOM dashboards and map in both languages.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `analyst-fact-explanation`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: A map basemap decision with lawful terms, or the no-basemap fallback.
- User-visible outcome: The five space dashboards deploy in `en` and `uk`, with freshness
  indicators, evidence drill-down, and the coverage map.
- Scope boundary: Space content and the operations dashboard. The GDELT section comes in
  `gdelt-watch-dashboard`.
- Data and artifact paths: `analytics/dashboards/space/`, `tests/dashboards/`,
  `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Define the dashboards, deploy, and run screenshot checks for Cyrillic, filters,
  missing values, and map layers.
- Acceptance gates: Every [space dashboards](../design/spec.md#space-dashboards) evaluation holds.
  The map renders licensed boundaries without a paid key.
- Documentation target: `current/space-dashboards.md` listed in the
  [areas index](current.md#areas).

#### space-dashboards-implementation-audit

Dashboards are what analysts trust, so mart tests, bilingual builds, and fact explanation must be
right before other domains reuse the pattern.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Agent status: CLEAR
- Requires: `superset-service`, `space-analytics-marts`, `dashboards-as-code`,
  `analyst-fact-explanation`, `space-dashboard-bundles`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Other domains reuse a verified dashboard pattern. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: marts that read only reviewed models, with tests on grain, keys, and
  freshness; read-only database roles; deterministic builds in `en` and `uk`; fact explanation down
  to raw evidence for every shown value; filters, empty states, and denominators; map geometry and
  projection; deploy idempotency and Superset upgrades; reuse by the GDELT and microelectronics
  dashboards. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/superset/`, `analytics/`, `src/kn/dashboards/`,
  `tests/analytics/`, `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Build
  and deploy twice, explain a sample of values from each dashboard, and open each dashboard with an
  empty filter result and a stale source.
- Acceptance gates: Every sampled value explains down to its raw record. A repeated deploy changes
  nothing. The shared [book-rights fixture](current/book-sources.md#export-exclusion) passes again
  for every mart. Empty and stale states show a message, not an error or a silent zero. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/space-dashboards.md` listed in the [areas index](current.md#areas).

#### review-space-dashboards

Whether the SATCOM dashboards answer the operator's questions is the owner's judgment.

- Serves: `space-dashboards` -- [Space dashboards](../design/spec.md#space-dashboards)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `space-dashboards-implementation-audit`, `orchestration-implementation-audit`
- Dependencies: The deployed bundles on scheduled live data. An agent prepares a review guide with
  screenshots in both locales.
- User-visible outcome: Owner acceptance, or a list of changes attached to the owning tasks.
- Scope boundary: Product judgment on content, layout, and semantics.
- Data and artifact paths: The task record.
- Execution path: The owner walks the review guide, and the agent schedules any findings.
- Acceptance gates: An acceptance or a change list is recorded.
- Documentation target: `current/space-dashboards.md` listed in the
  [areas index](current.md#areas).

### GDELT collection and correlation -- `gdelt-elt`

#### gdelt-domain-contracts

GDELT signals need their own schema that never writes canonical domain facts.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: [GDELT design](../design/domains/gdelt.md).
- User-visible outcome: The `gdelt` schema holds watches, query runs, article metadata, native
  dictionaries, story clusters, signals, and candidate links.
- Scope boundary: Contracts and policies. The native Event and Mention tables are reserved until
  the optional stream import. No loader writes to space or microelectronics tables.
  Use the early evidence, verification and run-state interfaces. Offline compile/rebuild and role
  fixtures validate the schema; full archive/decision replay is a later integration gate.
- Data and artifact paths: `domains/gdelt/contracts/`, `src/kn/domains/gdelt/`,
  `tests/domains/gdelt/`.
- Execution path: Write the contracts from the design page, then compile and rebuild. Reconcile
  the pending field-mapping and ingestion-order proposals; defer native-only rows with reasons.
- Acceptance gates: The contracts compile. A role test proves the GDELT loader cannot write other
  domain schemas.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-source-terms-review

GDELT access paths need verified limits and dictionary editions before collection.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Research: yes
- Dependencies: Public GDELT documentation, codebooks, and lookup indexes.
- User-visible outcome: A dossier covering current DOC 2.0 API limits, terms, codebook editions,
  and dictionary locations, plus catalogue state `investigating`.
- Scope boundary: Documentation only; no data queries.
- Data and artifact paths: `domains/gdelt/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template, and confirm or correct the proposal's limits.
- Acceptance gates: Each access path has a dossier or a blocker. A finding that DOC limits defeat
  the watch design is a valid negative result.
- Documentation target: A new `current/gdelt-domain.md` page listed in the
  [areas index](current.md#areas).

#### authorize-gdelt-collection

GDELT dictionary and DOC watch collection needs the owner's authorization.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `gdelt-source-terms-review`
- Dependencies: The GDELT dossier and the proposed watch topics and budgets prepared by an agent.
- User-visible outcome: A recorded authorization for dictionaries and DOC watches, with budgets and
  approved topics.
- Scope boundary: Dictionaries and DOC watches only. Native streams and BigQuery need a separate
  decision.
- Data and artifact paths: `domains/gdelt/sources/dossiers/`, and the task record.
- Execution path: The owner reviews the dossier and topics, then approves, narrows, or rejects.
- Acceptance gates: A decision with budgets is recorded.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-source-dictionaries

Native codes must resolve against full official dictionaries, not workbook subsets.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-domain-contracts`, `authorize-gdelt-collection`
- Human prerequisites: `authorize-gdelt-collection`
- Dependencies: Collection authorization covering the lookup files and the
  [pending actor/geography and GCAM rows](current/ontology-taxonomy/seeds.md#unmapped-rows-and-ownership).
- User-visible outcome: CAMEO event codes, actor types, countries, known groups, GKG themes, and
  the GCAM codebook load as native schemes with edition and checksum.
- Scope boundary: Dictionary files only. Leading zeros are preserved. Sensitive actor attributes
  are restricted.
- Data and artifact paths: `domains/gdelt/sources/dictionaries.yaml`,
  `tests/fixtures/gdelt/dictionaries/`.
- Execution path: Follow onboarding steps 3-4, using bulk-file methods through the engine.
- Acceptance gates: Every proposal code is found in the official dictionary or flagged. Checksums
  are recorded. All earlier suites pass.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-source-doc-watches

Technology watches need bounded, honest media discovery.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-source-dictionaries`
- Human prerequisites: `authorize-gdelt-collection`
- Dependencies: Approved watch manifests for space and microelectronics topics.
- User-visible outcome: DOC 2.0 watch runs store article metadata with window splitting,
  truncation flags, and deduplication. Coverage statistics name the filters and gaps.
- Scope boundary: Metadata and permitted excerpts only. No full text, no native IDs for DOC
  results, and no exhaustiveness claims.
- Data and artifact paths: `domains/gdelt/sources/doc_watches.yaml`, `domains/gdelt/seeds/watches.json`,
  `tests/fixtures/gdelt/doc/`.
- Execution path: Follow the onboarding steps 3-4, with window and cap logic as general cursor
  features.
- Acceptance gates: A capped window splits. A non-JSON `200` fails. Syndicated items cluster.
  Signals stay unverified. All earlier suites pass.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-cross-domain-candidates

Media signals should point reviewers at domain entities without changing them.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-source-doc-watches`, `space-elt-implementation-audit`
- Human prerequisites: `authorize-gdelt-collection`, `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: Candidate links from GDELT documents to space entities appear in the review
  queue with evidence.
- Scope boundary: Candidate generation and review only. No automatic promotion.
- Data and artifact paths: `src/kn/domains/gdelt/linking.py`, `tests/domains/gdelt/`.
- Execution path: Fixture documents that mention known and ambiguous entities.
- Acceptance gates: Ambiguous mentions stay unresolved. An accepted link creates a reviewed relation
  candidate, never a canonical fact change.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-elt-implementation-audit

Media signals must never become canonical facts, and GDELT limits change outside KN, so boundary and
window defects would corrupt the domain silently.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-domain-contracts`, `gdelt-source-terms-review`, `gdelt-source-dictionaries`,
  `gdelt-source-doc-watches`, `gdelt-cross-domain-candidates`
- Human prerequisites: `authorize-gdelt-collection`, `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Watch signals rest on verified, bounded collection. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: the rule that GDELT never writes canonical domain facts; DOC 2.0 window
  splitting, result caps, and truncated windows; duplicate and syndicated articles; dictionary
  editions and unknown codes; article time zones; candidate links that stay in review; honest
  denominators; the optional native streams. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/gdelt/`, `src/kn/domains/gdelt/`, `tests/domains/gdelt/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant a
  window that hits the result cap, an unknown code, and a syndicated duplicate, and search the
  domain schemas for any GDELT write.
- Acceptance gates: A capped window is split or reported, never treated as complete. Unknown codes
  are reported. No GDELT path writes a canonical domain fact. Every finding has a severity,
  evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

### GDELT watch dashboard -- `gdelt-dashboards`

#### gdelt-watch-dashboard

Operators need the technology watch view with honest denominators.

- Serves: `gdelt-dashboards` -- [GDELT dashboards](../design/spec.md#gdelt-dashboards)
- Agent status: CLEAR
- Requires: `gdelt-elt-implementation-audit`, `space-dashboards-implementation-audit`
- Human prerequisites: `authorize-gdelt-collection`, `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: The `technology_signal_daily` mart and the watch section of the acquisition
  dashboard deploy in `en` and `uk`.
- Scope boundary: The mart and dashboard content. No new collection.
- Data and artifact paths: `analytics/dbt/models/gdelt/`, `analytics/dashboards/gdelt/`,
  `tests/dashboards/`.
- Execution path: dbt tests for story-cluster counting, then dashboard bundles and screenshots.
- Acceptance gates: Counts match fixtures, with syndicated items counted once.
  Canonical fact fields linked from the watch open "Why this fact?".
  The sample and denominator labels show in both locales.
- Documentation target: A new `current/gdelt-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### gdelt-dashboards-implementation-audit

The watch dashboard reports signal volume, so a denominator or window error would mislead without
any visible failure.

- Serves: `gdelt-dashboards` -- [GDELT dashboards](../design/spec.md#gdelt-dashboards)
- Agent status: CLEAR
- Requires: `gdelt-watch-dashboard`
- Human prerequisites: `authorize-gdelt-collection`, `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Watch figures are shown to match their marts. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: denominators and normalization; partial and current days; gaps from capped
  or failed windows; time zones; bilingual labels; consistency with the space dashboard pattern.
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/dbt/models/gdelt/`, `analytics/dashboards/gdelt/`,
  `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Load a
  day with a failed window and a partial current day, and compare dashboard totals with the mart.
- Acceptance gates: Failed windows show as gaps, not zero. Dashboard totals match the mart. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/gdelt-dashboards.md` listed in the [areas index](current.md#areas).

### Microelectronics sources and observations -- `microelectronics-elt`

#### microelectronics-domain-contracts

Product identity and condition-bound observations need typed contracts.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: [Microelectronics design](../design/domains/microelectronics.md), the
  [pending seed policies](current/ontology-taxonomy/seeds.md#unmapped-rows-and-ownership), and the
  59 domain-owned rows in the
  [attribute dictionary decisions](current/part-supply-model.md#attribute-dictionary-decisions).
- User-visible outcome: The `microelectronics` schema holds families, models, MPNs, dies, IP
  blocks, kits, facilities, projects, benchmark runs, and observations with condition sets and
  comparison groups.
- Scope boundary: Contracts and policies that extend the shared part and supply classes rather
  than redefining them. Origin facts are stored but never gate anything until the owner policy
  exists.
  Reuse the shared [measurement, attribute and condition
  definitions](current/part-supply-model.md#attribute-dictionary-and-comparison) and
  the common verification trait. Compile/rebuild fixtures validate these shapes before engines,
  raw replay, model matching or source permissions are available.
- Data and artifact paths: `domains/microelectronics/contracts/`, `src/kn/domains/microelectronics/`,
  `tests/domains/microelectronics/`.
- Execution path: Write the contracts from the design page and the reviewed attribute dictionary,
  then compile and rebuild. Resolve all 31 pending observation-schema, comparison-profile and
  rubric proposal rows to typed policies or explicit exclusions.
- Acceptance gates: MPN identity requires the legal manufacturer and the exact MPN. Typical and
  guaranteed values cannot share a field. Unit conversions are logged.
- Documentation target: `current/microelectronics-domain.md` listed in the [areas index](current.md#areas).

#### microelectronics-source-terms-review

Microelectronics sources need documented terms before sampling.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Dependencies: Public documentation for MLPerf Tiny results, CORDIS datasets, and the watchlist
  vendors' datasheet terms, plus official trade-policy publications for target markets. The
  [coverage licence findings](current/part-supply-model.md#licence-findings) record the vendor
  terms already read and those that were unreachable. Product page and API terms of the supply
  channels belong to `supply-source-terms-dossiers`; the first of the two tasks to run writes the
  vendor dossier and the other extends it.
- User-visible outcome: A dossier per first-wave source and catalogue state `investigating`.
- Scope boundary: Documentation only.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template.
- Acceptance gates: Each source has a dossier or a blocker. Prohibitive vendor terms move that
  vendor to curated datasheet observations or exclusion.
- Documentation target: A new `current/microelectronics-domain.md` page listed in the
  [areas index](current.md#areas).

#### authorize-microelectronics-sources

Microelectronics sampling needs the owner's authorization.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `microelectronics-source-terms-review`
- Dependencies: The dossiers and proposed budgets prepared by an agent.
- User-visible outcome: Recorded authorizations for MLPerf Tiny, CORDIS, datasheet capture,
  and official policy sources.
- Scope boundary: First-wave sources only.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`, and the task record.
- Execution path: The owner reviews and decides per source.
- Acceptance gates: Each first-wave source has a decision.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-source-mlperf-tiny

The benchmark layer starts from published MLPerf Tiny results.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-domain-contracts`, `authorize-microelectronics-sources`
- Human prerequisites: `authorize-microelectronics-sources`
- Dependencies: Sampling authorization covering MLPerf Tiny results.
- User-visible outcome: Benchmark runs load with version, division, workload, boundary, and
  energy where reported, linked to systems and MPNs only through evidenced identity.
- Scope boundary: Published results only. No derived rankings across versions.
- Data and artifact paths: `domains/microelectronics/sources/mlperf_tiny.yaml`,
  `tests/fixtures/microelectronics/mlperf_tiny/`.
- Execution path: Follow onboarding steps 3-4.
- Acceptance gates: Results from different versions or divisions never share a comparison group.
  All earlier suites pass.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-source-cordis

Funded research projects provide the prospective technology signal.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-source-mlperf-tiny`
- Human prerequisites: `authorize-microelectronics-sources`
- Dependencies: Sampling authorization covering the CORDIS datasets.
- User-visible outcome: Relevant projects, participants, funding, and dates load, with technology
  tags as candidates for review.
- Scope boundary: Official bulk datasets filtered by the approved topics. A project is never
  treated as a product.
- Data and artifact paths: `domains/microelectronics/sources/cordis.yaml`,
  `tests/fixtures/microelectronics/cordis/`.
- Execution path: Follow the onboarding steps 3-4, using the bulk-file method.
- Acceptance gates: Maturity stays separate from commercial availability. Tags are reviewable
  candidates. Exercise the shared mapping path with a reviewed concept and an unknown concept.
  Link the known target, keep the unknown code available for review, and retain the source
  locator. Rebuild reproduces the same candidate. All earlier suites pass.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-curated-datasheets

Product baselines need exact datasheet observations for the watchlist families.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-source-cordis`
- Human prerequisites: `authorize-microelectronics-sources`
- Dependencies: A curator and permitted datasheet access for the selected families.
- User-visible outcome: Curated observations for selected MPNs load with datasheet revision, page,
  table, conditions, and qualifier.
- Scope boundary: Curated files only; no vendor site scraping.
- Data and artifact paths: `domains/microelectronics/curation/`,
  `tests/fixtures/microelectronics/datasheets/`.
- Execution path: Use the curated-file schema for observations, with fixture tests for comparison
  profile gates.
- Acceptance gates: Records with unknown required fields are excluded from matched groups but stay
  visible. All earlier suites pass.
- Documentation target: `current/microelectronics-domain.md` listed in the
  [areas index](current.md#areas).

#### target-market-policy-observations

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-curated-datasheets`, `authorize-microelectronics-sources`
- Human prerequisites: `authorize-microelectronics-sources`
- Dependencies: Official publications and source-specific approval for live samples.
- User-visible outcome: Cited trade and export-control measures can be queried by target market
  and effective date, with source coverage and missing classifications visible.
- Scope boundary: Informational policy evidence, including country and bloc scope.
- Data and artifact paths: `domains/microelectronics/`, `tests/fixtures/microelectronics/`.
- Execution path: Use the shared source workflow for each authority. Archive approved publications,
  map revisions and stated conditions, and link evidence to the applicable market scope.
- Acceptance gates: Offline fixtures cover a cross-border rule, a bloc rule, a superseded
  measure, and missing coverage. Replay reproduces the as-of results and source locators.
- Documentation target: `current/microelectronics-domain.md` listed in the [areas
  index](current.md#areas).

#### microelectronics-elt-implementation-audit

Product identity and condition-bound observations are the hardest part of the domain to change once
comparisons depend on them.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `microelectronics-domain-contracts`, `microelectronics-source-terms-review`,
  `microelectronics-source-mlperf-tiny`, `microelectronics-source-cordis`,
  `microelectronics-curated-datasheets`, `target-market-policy-observations`
- Human prerequisites: `authorize-microelectronics-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Comparisons rest on verified product identity and observation conditions.
  The audit record gives every check a result and every finding a disposition. The current-state
  page lists known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: family, model, MPN, and die identity through the shared supply model;
  observation conditions such as temperature, voltage, and benchmark boundary; datasheet revisions
  and supersession; MLPerf version and division comparability; CORDIS project changes; policy
  measures with jurisdiction and validity; units; new product classes without contract changes.
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/microelectronics/`, `src/kn/domains/microelectronics/`,
  `tests/fixtures/microelectronics/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Load
  two datasheet revisions with a changed value, observations under different conditions, and results
  from two benchmark versions.
- Acceptance gates: A newer datasheet revision replaces the older one from the same source.
  Observations under different conditions or benchmark versions are never compared as equal. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/microelectronics-domain.md` listed in the [areas
  index](current.md#areas).

### Vendor and distributor crawlers -- `supply-crawlers`

Each important part and supply source gets its own crawler, tuned against real samples with the
owner. The channels and fields come from the
[coverage matrix](current/part-supply-model.md#studied-channels). Crawlers follow the
[onboarding workflow](../guide/source-onboarding.md) and the
[source safety rules](../design/spec.md#source-safety-and-data-rights). The owner supplies what an
agent cannot: accounts, terms accepted at sign-up, pages the agent's network cannot reach, and
judgment on sample output. All crawlers share the engine's single acquisition path. A
[framework evaluation](records/0085-adhoc-scraping-framework-evaluation.md) chose `parsel`
selectors on that path over embedding Scrapy or Crawlee.

#### provide-supply-source-access

Distributor APIs need the owner's accounts, and some vendor pages do not answer the agent's
network, although they open in the owner's browser.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Dependencies: An agent prepares the account list, the environment alias names, and the list of
  pages to save. The list holds terms pages and one sample product page per vendor that the
  [coverage study](current/part-supply-model.md#known-limitations) could not read: ST
  (`www.st.com` timed out), Mouser API terms (timed out), Infineon terms and a PSOC 6 part page
  (script-rendered or HTTP 404), and the Sensirion terms of sale.
- User-visible outcome: Developer accounts for the DigiKey Product Information v4, Mouser Search,
  and Nexar APIs, and website accounts for vendors with account-gated content (for example NXP
  documents marked "Account Required"), as the owner chooses. Credentials sit under environment
  aliases in each machine's `.env`. Owner-saved copies of the listed pages, with URL and save time, under
  `$DATA_DIR/microelectronics/owner-captures/`.
- Scope boundary: Accounts and saved pages only. No credentials in Git, logs, or fixtures. A page
  behind a paywall or captcha is not saved. A source without an account keeps its blocker.
- Data and artifact paths: `.env` (not tracked), `$DATA_DIR/microelectronics/owner-captures/`, and
  the task record.
- Execution path: The owner signs up where they choose and saves the listed pages from the browser.
  The agent records which aliases and pages exist, without their values.
- Acceptance gates: Each distributor has an account alias or a recorded decision not to open one.
  Each listed page is saved or recorded as unavailable.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-source-terms-dossiers

Crawlers for supply sources need terms read in full before any sample is fetched.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Research: yes
- Requires: `provide-supply-source-access`
- Human prerequisites: `provide-supply-source-access`
- Dependencies: The [coverage licence findings](current/part-supply-model.md#licence-findings), the
  owner-saved pages and account terms, and any accepted `microelectronics-source-terms-review`
  dossier for the same vendor.
- User-visible outcome: A terms dossier for each of DigiKey, Mouser, Nexar, NXP, Bosch Sensortec,
  Sensirion, STMicroelectronics, and Infineon. Each records the permitted route (API, permitted
  HTML, automated login, owner-assisted capture, curated only, or none), whether the account
  terms permit automated access, rate limits, caching and retention, redistribution, export
  policy, and a proposed request budget. Catalogue state `investigating`.
- Scope boundary: Documentation only; no data endpoints are called. Owner-saved pages are read as
  data.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`,
  `contracts/core/supply/coverage.yaml` licence blocks, and the task record.
- Execution path: Follow the dossier template. Extend an existing vendor dossier with its product
  page and API terms rather than writing a second one. Update each channel's licence block in the
  matrix.
- Acceptance gates: Each source has a dossier or a recorded blocker, and no matrix licence stays
  `not_read` without one. Terms that forbid storage route the source to curated observations or
  rejection, which is a valid negative result.
- Documentation target: [Part and supply model](current/part-supply-model.md#licence-findings).

#### authorize-supply-crawler-sampling

Bounded sampling of each supply source needs the owner's decision.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `supply-source-terms-dossiers`
- Dependencies: The dossiers. An agent proposes for each source a route, an MPN list from the
  watchlist families, a request budget, and a retention period.
- User-visible outcome: A recorded decision per source: route, MPN scope, budget, and retention,
  or a rejection with its reason. Catalogue state `sampling_authorized` where approved.
- Scope boundary: Bounded sampling only, not scheduled collection.
- Data and artifact paths: `domains/microelectronics/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows, or rejects it.
- Acceptance gates: Each of the eight sources has a decision.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### source-auth-profiles

Distributor APIs need API keys and OAuth 2.0 client credentials, but the engine sends only a
Bearer token.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: The [framework decision](records/0085-adhoc-scraping-framework-evaluation.md) and
  the shipped [HTTP acquisition](current/ingestion-engine.md#http-acquisition) controls.
- User-visible outcome: A crawler configuration declares an auth profile: `bearer`, `api_key` in
  a named header or query parameter, or `oauth2_client_credentials` with an allowlisted token
  endpoint. Credentials are named by environment alias. `auth_env` stays valid as `bearer`.
- Scope boundary: Engine and configuration schema only; no source-specific code. Website login
  and cookie sessions belong to `source-login-profiles`. No refresh-token or user-consent grants.
  No new dependency: the token request uses the engine's own vetted transport.
- Data and artifact paths: `src/kn/engine/http/`, `src/kn/sources/config/crawler.schema.json`,
  `docs/guide/templates/source-crawler-config.yaml`, `tests/engine/`.
- Execution path: Under the [TDD growth rule](../design/spec.md#ingestion-engine), extend a
  synthetic source with each profile against a local test server.
- Acceptance gates: Fixtures cover a key in a header and a key in the query, a token grant, an
  expired token refreshed once on `401`, and a second `401` failing as `auth_failed`. A token
  endpoint off the allowlist is refused, and the token request counts against the budget. The
  WARC, logs, and errors hold no key, secret, or token, and a token response is never archived.
  A replay makes no auth request. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#http-acquisition).

#### source-login-profiles

Account-gated vendor content needs automated login with the owner's account, and the engine
disables cookies.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `source-auth-profiles`
- Dependencies: The [framework decision](records/0085-adhoc-scraping-framework-evaluation.md) and
  the [source safety rules](../design/spec.md#source-safety-and-data-rights) on login.
- User-visible outcome: A crawler configuration declares a `form_login` profile, or a
  `session_import` profile for logins that need JavaScript, MFA, or single sign-on. Configuration
  validation refuses either profile unless the rights block names the dossier's finding on
  automated access and the approval names the account.
- Scope boundary: The engine, the configuration schema, and the crawler template. No captcha,
  MFA, or consent solving; no browser automation; no shared or purchased accounts. Cookies are
  sent only to the profile's allowlisted hosts.
- Data and artifact paths: `src/kn/engine/http/`, `src/kn/sources/config/`,
  `docs/guide/templates/source-crawler-config.yaml`, `tests/engine/`.
- Execution path: Under the [TDD growth rule](../design/spec.md#ingestion-engine), build a local
  test server with a login form, a CSRF token, an expiring session, and a challenge page.
- Acceptance gates: A login with a CSRF token succeeds and its data pages load. A wrong password
  ends `auth_failed` with no retry. A mid-run expiry logs in once more and continues, and a
  second expiry ends `auth_failed`. A captcha or MFA page ends `auth_failed` with a reason that
  asks for a session import. An expired imported session ends `auth_failed`. Login requests
  count against the budget. No credential, cookie, or login body appears in the WARC, logs, or
  errors. Replay makes no login request. A login profile without the rights finding and the
  account approval fails validation. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md#http-acquisition).

#### keyed-request-templates

Per-part lookups and search APIs need one reviewed request per key, sometimes as a `POST`, and the
engine runs only one fixed `GET` endpoint.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Dependencies: The framework decision and the shipped run statuses and checkpoints.
- User-visible outcome: A configuration runs a reviewed request template once per key of a
  reviewed key list, such as an authorized MPN list. A template may be a `GET` or a `POST` with a
  fixed body template, such as a GraphQL query or a search body. The run summary lists outcomes
  and error codes per key.
- Scope boundary: Keys come only from a reviewed list in Git or an approved sampling decision;
  there is no key discovery. Body templates substitute escaped values only. The budget, rate
  window, robots, and allowlist apply to every key.
- Data and artifact paths: `src/kn/engine/`, `src/kn/sources/config/`, `tests/engine/`.
- Execution path: TDD growth rule on a synthetic source with three keys against a local server.
- Acceptance gates: One failing key leaves the others loaded, and the run ends `partial` with
  that key and its code. All keys failing ends `failed` or `blocked` with exit status 1. An
  interrupted run resumes without refetching committed keys, and a rerun creates no duplicates.
  Replay reproduces the outcome for every key. A changed body template changes the configuration
  digest. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### html-page-acquisition

Permitted vendor pages need HTML acquisition with locators, template drift detection, and
per-page error propagation.

- Serves: `ingestion-engine` -- [Ingestion engine](../design/spec.md#ingestion-engine)
- Agent status: CLEAR
- Requires: `keyed-request-templates`
- Dependencies: The framework decision. `parsel` is the added dependency, pinned in `uv.lock`.
- User-visible outcome: `html_permitted` fetches listed or templated pages. Optional bounded
  discovery follows reviewed URL patterns within a depth and page cap. Parsers extract native
  records with `parsel` selectors. Each claim keeps the page URL and selector as its locator. A
  page template fingerprint is the native schema fingerprint.
- Scope boundary: Static HTML only; no JavaScript execution and no browser. No Scrapy or Crawlee
  engine. Discovery never leaves the allowlist or the URL patterns.
- Data and artifact paths: `src/kn/engine/`, `src/kn/sources/config/`, `tests/engine/`,
  `tests/fixtures/engine/html/`.
- Execution path: TDD growth rule on synthetic pages served by a local server.
- Acceptance gates: A changed template stops the batch as `schema_drift`. A missing required
  value quarantines the record as `payload_invalid`. A link outside the patterns is not followed,
  and the page cap ends discovery as `budget_exhausted`. A failed page ends the run `partial` with
  the page listed. Replay from WARC reproduces the claims and locators. Hostile markup and
  oversized pages are refused within the body limits. `make ci` passes.
- Documentation target: [Ingestion engine](current/ingestion-engine.md).

#### supply-crawler-review-kit

Tuning a crawler with the owner needs a sample report the owner can check, and a safe way to bring
in pages that the owner saved in a browser.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `html-page-acquisition`
- Dependencies: The fixed coverage matrix and supply contracts, the shipped
  [ingestion engine](current/ingestion-engine.md) and its prefetched packages.
- User-visible outcome: Each supply source run produces a review report. For every native field of
  the source's matrix channel, it gives the fill rate and the mapped field, or the raw-only or
  excluded reason. It lists natives absent from the matrix as schema drift, along with unit and
  condition parse failures, quarantined records, error codes, and request budget use. Pages saved
  by the owner enter as a prefetched package with a manifest of URL, save time, and saver, and
  parse like network captures.
- Scope boundary: General engine and source tooling only; the core never branches on a source ID.
  No browser automation. The package refuses hosts outside the source's allowlist.
- Data and artifact paths: `src/kn/sources/`, `src/kn/supply/`, `tests/sources/`, `tests/supply/`,
  `$DATA_DIR/source-review/<run-id>/`.
- Execution path: Under the [TDD growth rule](../design/spec.md#ingestion-engine), start from a
  synthetic source with a matrix channel. Extend the prefetched package profile to saved HTML
  pages.
- Acceptance gates: The report flags a planted unknown native, an empty mapped field, and a unit
  failure. A package is refused for a page outside the allowlist, a file missing from the manifest,
  or a changed hash. A rebuild gives the same report. `make ci` passes.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### manufacturer-name-resolution

Vendor channels spell one manufacturer differently, and each spelling must reach the known
organization instead of minting a second one, or every part it sells becomes a second part.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: Finding SMA-08 of the [supply model
  audit](records/0087-part-supply-model-part-supply-model-implementation-audit.md), the
  organization match profile, and the manufacturer names that matrix channels map to
  `part.manufacturer` and `organization.alias`.
- User-visible outcome: A manufacturer name that equals a known organization's legal name up to
  its legal form (`STMicroelectronics N.V.` and `STMICROELECTRONICS NV`, `Murata Manufacturing Co.,
  Ltd.` and `Murata Manufacturing`), or equals one of its accumulated aliases or brands, reaches that
  organization as a review candidate. Today such a name mints a new organization, and the parts it
  names become new manufacturer parts.
- Scope boundary: A versioned `legal-name-v2` normalizer with the legal forms of the studied
  manufacturers' jurisdictions, alias and brand values as organization blocking keys, and a
  profile version bump. Names still never link automatically, and recorded matches keep verifying
  under their own profile version. No learned matcher; weights wait for
  `identity-match-calibration`.
- Data and artifact paths: `src/kn/identity/matching/`,
  `contracts/core/identity/match-profiles/organization.json`, `tests/identity/`, `tests/supply/`.
- Execution path: Write failing fixtures from the manufacturer spellings in the matrix channels,
  then the normalizer and the alias blocking.
- Acceptance gates: Both STMicroelectronics spellings and a reviewed alias reach one organization as
  a review candidate, and another organization's name still mints. A match recorded under the
  earlier profile still verifies. `make ci` passes.
- Documentation target: [Object identity](current/object-identity.md).

#### supply-crawler-digikey

Watchlist parts need DigiKey identity, packaging variants, and offers within the API agreement.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `supply-crawler-review-kit`, `source-auth-profiles`, `manufacturer-name-resolution`,
  `authorize-supply-crawler-sampling`
- Human prerequisites: `authorize-supply-crawler-sampling`, `provide-supply-source-access`
- Dependencies: The DigiKey dossier and sampling decision, and the OAuth credentials under their
  alias. The matrix classifies 86 documented Product Information v4 fields.
- User-visible outcome: Authorized MPNs load as manufacturer parts, orderable variants, and offers
  with the source's identifiers, documents as link-and-hash references, and a review report.
- Scope boundary: The authorized MPN list only. Section 5.1(e) forbids building a database from
  DigiKey data, so only what the dossier and approval permit is stored. No price or stock history
  without DigiKey's written permission. No site scraping.
- Data and artifact paths: `domains/microelectronics/sources/digikey_product_information.yaml`,
  `src/kn/domains/microelectronics/digikey.py`, `tests/fixtures/microelectronics/digikey/`.
- Execution path: Onboarding steps 3-4: bounded sample, investigation report, configuration,
  parser, sanitized fixtures, and failing tests first. Use the `oauth2_client_credentials` auth
  profile and a keyed request template over the MPN list. Rate limits, `429` with `Retry-After`,
  and the schema fingerprint go through the general engine.
- Acceptance gates: Fixtures cover an MPN with two packaging variants counted as one part, a price
  break table, an unknown MPN, an expired token, `429`, and schema drift. A rerun creates no
  duplicates. Replay reproduces the sample. All earlier suites pass. A rejected route closes in the
  [closed-research register](future-research.md).
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-digikey

The DigiKey crawler is trusted only after the owner checks its sample output.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-digikey`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with DigiKey's own pages and marks wrong,
  missing, or unwanted fields. Every correction has a regression fixture. A replay shows no open
  correction.
- Scope boundary: Mapping, units, conditions, packaging variants, price breaks, exclusions, error
  handling, budget, and a proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-mouser

Mouser offers and compliance fields need their own crawler.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `supply-crawler-digikey`
- Human prerequisites: `authorize-supply-crawler-sampling`, `provide-supply-source-access`
- Dependencies: The Mouser dossier, sampling decision, and API key alias. The matrix classifies 53
  Search API V2 fields; `RTM`, `IPCCode`, `AttributeCost`, and `ActualMfrName` are undocumented.
- User-visible outcome: Authorized MPNs load with Mouser offers, price breaks, lead time, and
  compliance fields, and a review report that shows what the undocumented fields hold.
- Scope boundary: The Search API within its terms and budget. No site scraping.
- Data and artifact paths: `domains/microelectronics/sources/mouser_search.yaml`,
  `src/kn/domains/microelectronics/mouser.py`, `tests/fixtures/microelectronics/mouser/`.
- Execution path: Onboarding steps 3-4 as for DigiKey, with the `api_key` query profile and a
  keyed `POST` search template.
- Acceptance gates: Fixtures cover a multi-break price list, missing stock, an unknown MPN, a
  rejected key, `429`, and schema drift. An undocumented field stays raw-only until the sample
  shows its meaning. A rerun creates no duplicates, and all earlier suites pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-mouser

The Mouser crawler is trusted only after the owner checks its sample output.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-mouser`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with Mouser's own pages, including the
  undocumented fields. Every correction has a regression fixture. A replay shows no open
  correction.
- Scope boundary: Mapping, units, compliance values, price breaks, exclusions, error handling,
  budget, and a proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-nexar

Multi-distributor offers come from Nexar only within its 24-hour storage limit.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `supply-crawler-mouser`
- Human prerequisites: `authorize-supply-crawler-sampling`, `provide-supply-source-access`
- Dependencies: The Nexar dossier, sampling decision, and account alias. Nexar's terms limit
  storage to 24 hours (1.2(vi)) and forbid price or inventory trends (1.6).
- User-visible outcome: Authorized MPNs load as current offers per seller with an expiry. The
  GraphQL schema read by introspection classifies the remaining document, image, CAD, and
  description types in the matrix.
- Scope boundary: Current offers only; no history. Raw retention follows the 24-hour limit through
  `kn.licensePolicy`. Datasheets and images stay links to Octopart.
- Data and artifact paths: `domains/microelectronics/sources/nexar_supply.yaml`,
  `src/kn/domains/microelectronics/nexar.py`, `tests/fixtures/microelectronics/nexar/`.
- Execution path: Onboarding steps 3-4 with the `oauth2_client_credentials` profile, a keyed
  GraphQL `POST` template, the plan's part limit, and schema fingerprinting from introspection.
- Acceptance gates: Fixtures cover an expired offer, a seller with no stock, the plan's part limit,
  and schema drift. Data older than the limit is purged and never forms a time series. All earlier
  suites pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-nexar

The Nexar crawler is trusted only after the owner checks its sample output.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-nexar`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample offers with Octopart and checks the seller,
  expiry, and retention behavior. Every correction has a regression fixture. A replay shows no
  open correction.
- Scope boundary: Mapping, seller identity, expiry, retention, exclusions, error handling, budget,
  and a proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output within the retention limit.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-nxp

NXP part identity, lifecycle, and package quality data need a crawler for the static pages, with
owner captures for the script-rendered ones.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `supply-crawler-nexar`, `source-login-profiles`
- Human prerequisites: `authorize-supply-crawler-sampling`, `provide-supply-source-access`
- Dependencies: The NXP dossier and sampling decision. NXP permits reproduction only unmodified
  for personal non-commercial use, so facts enter as cited observations.
- User-visible outcome: The MCX N family's Package/Quality rows (part and package, 12NC, status,
  RoHS, REACH, MSL, reflow) load as cited observations. Ordering and parametric tables load from
  owner captures where the route allows.
- Scope boundary: Permitted HTML pages and owner captures of the authorized families only.
  Documents stay link-and-hash references. No browser automation.
- Data and artifact paths: `domains/microelectronics/sources/nxp_product_pages.yaml`,
  `src/kn/domains/microelectronics/nxp.py`, `tests/fixtures/microelectronics/nxp/`.
- Execution path: Onboarding steps 3-4 with `html_permitted` pages and `parsel` selectors, and a
  login profile for account-gated documents where the dossier and approval permit it. Fixtures
  cover each page template variant found in the sample.
- Acceptance gates: Fixtures cover a part with two 12NC codes, a changed table layout detected as
  schema drift, and an owner capture outside the allowlist. All earlier suites pass. If the terms
  leave only curated observations, the source closes in the
  [closed-research register](future-research.md) and its parts enter through
  `microelectronics-curated-datasheets`.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-nxp

The NXP crawler is trusted only after the owner checks its sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-nxp`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with NXP's pages in the browser,
  including the script-rendered ordering tables, and supplies any missing captures. Every
  correction has a regression fixture. A replay shows no open correction.
- Scope boundary: Page variants, mapping, units, exclusions, capture coverage, error handling,
  budget, and a proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-bosch-sensortec

Bosch Sensortec product pages and datasheet revisions need their own crawler.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `supply-crawler-nxp`
- Human prerequisites: `authorize-supply-crawler-sampling`, `provide-supply-source-access`
- Dependencies: The Bosch Sensortec dossier and sampling decision. The legal note forbids
  commercial copying and dissemination, so facts enter as cited observations.
- User-visible outcome: Authorized sensors load with package dimensions, technical parameters as
  native name and raw value, and document number, revision, and release date.
- Scope boundary: Product pages and the datasheet metadata of the authorized parts. Datasheet
  bytes are archived only where the dossier permits. The distributor table on the product page
  stays raw-only.
- Data and artifact paths: `domains/microelectronics/sources/bosch_sensortec_product_pages.yaml`,
  `src/kn/domains/microelectronics/bosch_sensortec.py`,
  `tests/fixtures/microelectronics/bosch_sensortec/`.
- Execution path: Onboarding steps 3-4 with `html_permitted` pages, `parsel` selectors, and
  conditional requests on the datasheet links.
- Acceptance gates: Fixtures cover a new datasheet revision that supersedes the old one, a
  parameter without a unit, and a moved page. All earlier suites pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-bosch-sensortec

The Bosch Sensortec crawler is trusted only after the owner checks its sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-bosch-sensortec`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with the product pages and datasheets.
  Every correction has a regression fixture. A replay shows no open correction.
- Scope boundary: Mapping, units, conditions, revisions, exclusions, error handling, budget, and a
  proposed schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-sensirion

Sensirion catalogue pages need their own crawler.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Requires: `supply-crawler-bosch-sensortec`
- Human prerequisites: `authorize-supply-crawler-sampling`, `provide-supply-source-access`
- Dependencies: The Sensirion dossier and sampling decision. The legal notice has no content-use
  clause; the dossier reads the terms of sale.
- User-visible outcome: Authorized sensors load with their specification table as native name and
  raw value, and their documents as link-and-hash references.
- Scope boundary: Catalogue pages of the authorized parts within the budget.
- Data and artifact paths: `domains/microelectronics/sources/sensirion_product_pages.yaml`,
  `src/kn/domains/microelectronics/sensirion.py`, `tests/fixtures/microelectronics/sensirion/`.
- Execution path: Onboarding steps 3-4 with `html_permitted` pages and `parsel` selectors.
- Acceptance gates: Fixtures cover a part with a sparse specification table, a value range, and a
  moved page. All earlier suites pass.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-sensirion

The Sensirion crawler is trusted only after the owner checks its sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-sensirion`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with the catalogue pages. Every correction
  has a regression fixture. A replay shows no open correction.
- Scope boundary: Mapping, units, ranges, exclusions, error handling, budget, and a proposed
  schedule. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, and the task record.
- Execution path: Review, correct test-first, replay the archived sample, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-st

STMicroelectronics pages do not answer the agent's network, so its crawler relies on owner
captures until a network route works.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `supply-crawler-sensirion`
- Human prerequisites: `authorize-supply-crawler-sampling`, `provide-supply-source-access`
- Dependencies: The ST dossier and sampling decision, read from the owner-saved terms page. The
  owner's saved STM32U5 product pages.
- User-visible outcome: The authorized STM32U5 parts load with order codes, packages, marketing
  status, quality and compliance fields, and documents, from owner captures or a permitted network
  route. The ST channel in the matrix moves from `blocked` to classified fields.
- Scope boundary: Owner captures and any route the dossier permits. The crawler records whether a
  network route answers, but it never retries around a block. No browser automation.
- Data and artifact paths: `domains/microelectronics/sources/st_product_pages.yaml`,
  `src/kn/domains/microelectronics/st.py`, `tests/fixtures/microelectronics/st/`.
- Execution path: Onboarding steps 3-4 on the owner-capture package, with the same `parsel`
  parser that a permitted network route would use. Classify the ST natives in the matrix.
- Acceptance gates: Fixtures cover two page templates, a part with several order codes, and a
  capture with a missing manifest entry. A network timeout maps to `transient_network` within the
  retry budget. All earlier suites pass. If no route is permitted, the source closes in the
  [closed-research register](future-research.md) and its parts enter through
  `microelectronics-curated-datasheets`.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-st

The ST crawler is trusted only after the owner checks its sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-st`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with ST's pages in the browser, saves any
  page variant the sample missed, and marks wrong, missing, or unwanted fields. Every correction
  has a regression fixture. A replay shows no open correction.
- Scope boundary: Page variants, capture coverage, mapping, units, exclusions, error handling, and
  the capture refresh routine. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, the owner-capture package, and
  the task record.
- Execution path: Review, correct test-first, replay the archived captures, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawler-infineon

Infineon part pages render their body by script, so its crawler starts from owner captures.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `supply-crawler-st`
- Human prerequisites: `authorize-supply-crawler-sampling`, `provide-supply-source-access`
- Dependencies: The Infineon dossier and sampling decision, read from the owner-saved terms page.
  The owner's saved PSOC 6 part pages.
- User-visible outcome: The authorized PSOC 6 and XENSIV parts load with OPN, package, status,
  parameters, compliance fields, and documents. The Infineon channel in the matrix moves from
  `blocked` to classified fields.
- Scope boundary: Owner captures and any data export or API that the dossier finds and permits.
  No browser automation.
- Data and artifact paths: `domains/microelectronics/sources/infineon_product_pages.yaml`,
  `src/kn/domains/microelectronics/infineon.py`, `tests/fixtures/microelectronics/infineon/`.
- Execution path: Onboarding steps 3-4 on the owner-capture package or the permitted export, with
  `parsel` selectors for saved pages. Classify the Infineon natives in the matrix.
- Acceptance gates: Fixtures cover a part page, a family page, a moved URL that answers HTTP 404,
  and schema drift. All earlier suites pass. If no route is permitted, the source closes in the
  [closed-research register](future-research.md) and its parts enter through
  `microelectronics-curated-datasheets`.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### tune-supply-crawler-infineon

The Infineon crawler is trusted only after the owner checks its sample output.

- Serves: `microelectronics-elt` -- [Microelectronics ELT](../design/spec.md#microelectronics-elt)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Requires: `supply-crawler-infineon`
- Dependencies: The investigation and review reports. An agent walks the owner through them and
  applies each correction.
- User-visible outcome: The owner compares sample parts with Infineon's pages in the browser,
  saves any page variant the sample missed, and marks wrong, missing, or unwanted fields. Every
  correction has a regression fixture. A replay shows no open correction.
- Scope boundary: Page variants, capture coverage, mapping, units, exclusions, error handling, and
  the capture refresh routine. Not enablement.
- Data and artifact paths: The source's configuration and fixtures, the owner-capture package, and
  the task record.
- Execution path: Review, correct test-first, replay the archived captures, and repeat until the
  owner signs off.
- Acceptance gates: The owner's sign-off names the reviewed run. Replay from the archive
  reproduces the reviewed output.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### supply-crawlers-implementation-audit

Crawler behavior is hard to change once collected supply data and its licence limits depend on it.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Agent status: CLEAR
- Requires: `supply-crawler-infineon`, `tune-supply-crawler-digikey`, `tune-supply-crawler-mouser`,
  `tune-supply-crawler-nexar`, `tune-supply-crawler-nxp`, `tune-supply-crawler-bosch-sensortec`,
  `tune-supply-crawler-sensirion`, `tune-supply-crawler-st`, `tune-supply-crawler-infineon`
- Human prerequisites: `provide-supply-source-access`, `authorize-supply-crawler-sampling`,
  `tune-supply-crawler-digikey`, `tune-supply-crawler-mouser`, `tune-supply-crawler-nexar`,
  `tune-supply-crawler-nxp`, `tune-supply-crawler-bosch-sensortec`,
  `tune-supply-crawler-sensirion`, `tune-supply-crawler-st`, `tune-supply-crawler-infineon`
- Dependencies: The accepted task records of the group, the owner sign-offs, and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Every supply crawler is robust and within its terms. The audit record gives
  every check a result and every finding a disposition, and each scheduled finding is a plan task.
- Scope boundary: Focus: one MPN from two manufacturers, packaging variants, price breaks, offer
  expiry and retention limits, schema drift, page template changes, owner-capture provenance and
  allowlists, error codes and retry classes, request budgets, and replay. Fixes only; new behavior
  becomes plan tasks.
- Data and artifact paths: `domains/microelectronics/sources/`, `src/kn/domains/microelectronics/`,
  `tests/fixtures/microelectronics/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands and every source suite, then work through
  the audit checks.
- Acceptance gates: No source stores data beyond its terms. Every crawler maps its matrix channel
  without unclassified natives. Every finding has a severity, evidence, and a disposition, no
  `blocker` is accepted, and every fix starts from a failing regression test. `make ci` passes
  with the scheduled tasks in the plan.
- Documentation target: [Part and supply model](current/part-supply-model.md).

#### approve-supply-crawler-enablement

Scheduled collection from the supply crawlers needs maintainer approval after review.

- Serves: `part-supply-model` -- [Part and supply model](../design/spec.md#part-and-supply-model)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `supply-crawlers-implementation-audit`
- Dependencies: The investigation reports, owner sign-offs, passing fixtures, and the crawler
  configurations. An agent prepares the approval checklist.
- User-visible outcome: Approval references recorded in each crawler configuration, and catalogue
  state `approved`.
- Scope boundary: Licence, rate, permission, retention, and redistribution sign-off per source.
  Owner-capture sources get a refresh routine instead of a cron schedule.
- Data and artifact paths: `domains/microelectronics/sources/`, and the task record.
- Execution path: The maintainer reviews each checklist. The agent records the approvals, and
  `kn source validate` confirms them.
- Acceptance gates: Every enabled source validates with an approval reference. A rejected source
  stays disabled.
- Documentation target: [Part and supply model](current/part-supply-model.md).

### Microelectronics comparison dashboards -- `microelectronics-dashboards`

#### microelectronics-comparison-marts

Comparisons need marts that only ever group matched condition sets.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: CLEAR
- Requires: `microelectronics-elt-implementation-audit`, `space-dashboards-implementation-audit`
- Human prerequisites: `authorize-microelectronics-sources`, `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: The `analytics` schema holds one comparison mart per profile, a technology
  scouting mart with rubric inputs and missing-evidence flags, and a watch mart.
- Scope boundary: dbt models and tests. Rank from the technical comparison profile.
- Data and artifact paths: `analytics/dbt/models/microelectronics/`, `tests/analytics/`.
- Execution path: dbt tests for comparison-group isolation, unit normalization, and unknown
  handling.
- Acceptance gates: Fixtures prove that incomparable records never share a comparison group. Missing
  conditions are listed. No score is computed with incomplete rubric inputs. The shared [book-rights
  fixture](current/book-sources.md#export-exclusion) passes `check_export` for every mart that reads
  evidence.
- Documentation target: A new `current/microelectronics-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### microelectronics-comparison-dashboards

Analysts need matched-condition comparisons and the scouting view in both languages.

- Serves: `microelectronics-dashboards`
  -- [Microelectronics dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: CLEAR
- Requires: `microelectronics-comparison-marts`, `gdelt-dashboards-implementation-audit`,
  `microelectronics-elt-implementation-audit`
- Human prerequisites: `authorize-gdelt-collection`, `authorize-microelectronics-sources`,
  `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: Comparison dashboards per profile, a technology scouting view that shows
  the rubric as editable policy, and a watch view, all in `en` and `uk`.
- Scope boundary: Dashboard bundles over the existing marts. No new collection.
- Data and artifact paths: `analytics/dashboards/microelectronics/`, `tests/dashboards/`,
  `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Define the bundles, deploy, and run screenshot checks in both locales.
- Acceptance gates: An analyst can open "Why this fact?" from a canonical comparison value.
  Switch target markets with zero, one, and multiple policy matches. Only the cited market
  detail changes. Assert identical product IDs, row counts, scores, and ranks.
  No chart ranks across comparison groups. Advertised and measured values are
  labeled. Both locales render.
- Documentation target: `current/microelectronics-dashboards.md` listed in the
  [areas index](current.md#areas).

#### microelectronics-dashboards-implementation-audit

Comparison dashboards must group only matched conditions, so a grouping error would produce
plausible but wrong rankings.

- Serves: `microelectronics-dashboards` -- [Microelectronics
  dashboards](../design/spec.md#microelectronics-dashboards)
- Agent status: CLEAR
- Requires: `microelectronics-comparison-marts`, `microelectronics-comparison-dashboards`
- Human prerequisites: `authorize-gdelt-collection`, `authorize-microelectronics-sources`,
  `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Comparisons are shown to group only matched conditions. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: matched-condition grouping in every mart; unit conversion; missing
  observations shown as missing; scouting signals kept apart from product facts; bilingual labels;
  reuse of the dashboard pattern. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/dbt/models/microelectronics/`,
  `analytics/dashboards/microelectronics/`, `tests/analytics/`, `tests/dashboards/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  observations that differ in one condition, a missing value, and a unit that needs conversion.
- Acceptance gates: Mismatched conditions never share a comparison group. Missing values show as
  missing. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/microelectronics-dashboards.md` listed in the [areas
  index](current.md#areas).

### Authored domain vocabularies and catalogues -- `domain-seeds`

#### domain-seed-import

The `roboai` and `distedge` proposals exist only as authored JSON, so neither domain has reviewed
vocabulary or catalogue rows, and the import code names the original three domains in several
places.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: CLEAR
- Execution stage: MODEL
- Dependencies: The authored proposal sets under `domains/roboai/seeds/proposals/` and
  `domains/distedge/seeds/proposals/`, the [AI and robotics design](../design/domains/roboai.md),
  the [distributed edge design](../design/domains/distedge.md), and the
  [authoring record](records/0082-adhoc-roboai-distedge-domains.md).
- User-visible outcome: Rebuild loads reviewed `roboai` and `distedge` vocabulary, verification,
  and source catalogue seeds, and the reconciliation classifies all nine proposal sets. One domain
  registry replaces the separate domain lists in the proposal reader, seed decisions, source seed
  loader, and the `system.source_catalogue` domain values.
- Scope boundary: Reader support for the `kn.seed-proposal.authored` manifest, import decisions
  for every authored sheet, reviewed seeds, publication verification or recorded unverified
  reasons for the named official schemes, and catalogue rows that stay `candidate`. Facet,
  standard-reference, maturity-ladder and content-boundary rows may stay `needs_mapping` with a
  reason for their domain contract task. No source is investigated or enabled.
- Data and artifact paths: `src/kn/semantic/`, `src/kn/sources/`, `domains/roboai/seeds/`,
  `domains/distedge/seeds/`, `contracts/core/`, `tests/semantic/`, `tests/sources/`,
  `$DATA_DIR/seed-import/<run-id>/`.
- Execution path: Add failing reader, reconciliation and catalogue tests for both domains, then
  generalize the domain registry, write the import decisions, stage with `make seed-import`, review
  and promote the reviewed files, and rerun `make seed-check` and a rebuild.
- Acceptance gates: Every authored row has a status and reason. An authored manifest with a changed
  sheet digest, a missing sheet, or a workbook digest is refused. Identifiers are stable across two
  runs and never collide with the converted domains. The catalogue holds the 70 new candidates with
  native IDs. The three original domains' reviewed seeds are byte-identical. `make ci` passes.
- Documentation target: [Ontology and taxonomy](current/ontology-taxonomy.md) and
  [Source management](current/source-management.md).

#### domain-seeds-implementation-audit

Both new domains build on these seeds, so a misread authored manifest or a colliding identifier
would spread into their contracts and catalogues.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: CLEAR
- Requires: `domain-seed-import`
- Dependencies: The accepted task record of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The new domains extend verified seeds and catalogue rows. The audit record
  gives every check a result and every finding a disposition. The current-state pages list known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: authored-manifest provenance, the single domain registry, identifier
  qualification and collisions, official-scheme verification states, catalogue lifecycle,
  reconciliation completeness, and unchanged output for the original domains. Fixes only; new
  behavior becomes plan tasks.
- Data and artifact paths: `src/kn/semantic/`, `src/kn/sources/`, `domains/roboai/seeds/`,
  `domains/distedge/seeds/`, `tests/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  an authored manifest that claims a workbook, a code that collides across domains, and a removed
  authored row.
- Acceptance gates: The planted cases are refused or reported. Every finding has a severity,
  evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: [Ontology and taxonomy](current/ontology-taxonomy.md).

### AI and robotics sources and observations -- `roboai-elt`

#### roboai-domain-contracts

AI model releases, robots and condition-bound results need typed contracts before any source
loads.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `domain-seeds-implementation-audit`
- Dependencies: [AI and robotics design](../design/domains/roboai.md) and the reviewed `roboai`
  seeds.
- User-visible outcome: The `roboai` schema holds model families and releases with typed lineage,
  datasets, benchmarks, condition-bound benchmark and policy results, robot systems, conformity
  claims, regulatory classifications, aggregate deployment statistics, and incident reports. Robot
  families, models, and components use the shared supply classes.
- Scope boundary: Contracts, policies, match profiles and fixtures that extend the shared part,
  measurement and condition definitions rather than redefining them. Metadata only: no weights,
  training data, or dataset episodes. No source parsers.
- Data and artifact paths: `domains/roboai/contracts/`, `src/kn/domains/roboai/`,
  `tests/domains/roboai/`.
- Execution path: Write the contracts from the design page and the reviewed attribute dictionary,
  comparison profiles and maturity ladder, then compile and rebuild. Resolve the pending profile,
  facet and standard-reference rows to typed policies or explicit exclusions.
- Acceptance gates: A model release requires the developer, exact name, and version, and a
  quantized or fine-tuned derivative is a separate release with lineage. A result without its
  benchmark version, harness version, or settings cannot join a comparison group. A success rate
  requires its trial count. Robot identity requires the legal manufacturer and the exact model. An
  announcement cannot set commercial availability.
- Documentation target: A new `current/roboai-domain.md` page listed in the
  [areas index](current.md#areas).

#### roboai-source-terms-review

AI and robotics sources need documented terms and limits before sampling.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `domain-seeds-implementation-audit`
- Dependencies: Public documentation for the Epoch AI datasets, the Hugging Face Hub API and terms,
  the watchlist manufacturers' datasheet terms, and EUR-Lex reuse terms.
- User-visible outcome: A dossier per first-wave source and catalogue state `investigating`.
- Scope boundary: Documentation only; no data endpoints are called.
- Data and artifact paths: `domains/roboai/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template, and confirm or correct the proposal's licence and
  limit notes.
- Acceptance gates: Each first-wave source has a dossier or a blocker. Prohibitive terms move a
  source to curated observations or rejection, which is a valid negative result.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### authorize-roboai-sources

AI and robotics sampling needs the owner's authorization.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `roboai-source-terms-review`
- Dependencies: The dossiers and proposed budgets prepared by an agent.
- User-visible outcome: Recorded authorizations for the Epoch AI data, Hugging Face Hub metadata,
  and datasheet capture, with budgets and catalogue state `sampling_authorized`.
- Scope boundary: First-wave sources and bounded sampling only.
- Data and artifact paths: `domains/roboai/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows, or rejects it.
- Acceptance gates: Each first-wave source has a decision and budget, or a rejection with its
  reason.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### roboai-source-notable-models

The model release registry starts from a published, licensed dataset.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Requires: `roboai-domain-contracts`, `authorize-roboai-sources`
- Human prerequisites: `authorize-roboai-sources`
- Dependencies: Sampling authorization covering the Epoch AI notable-models download.
- User-visible outcome: Model releases load with developer, release date and precision, access
  type, parameter counts, and training compute with its estimate qualifier and confidence.
  Developers resolve through evidenced identity.
- Scope boundary: The published bulk file only. Estimates stay estimates, and KN derives no
  compute value.
- Data and artifact paths: `domains/roboai/sources/epoch_notable_models.yaml`,
  `tests/fixtures/roboai/epoch_notable_models/`.
- Execution path: Follow onboarding steps 3-4, using the bulk-file method.
- Acceptance gates: Two releases of one family stay separate. A disclosed and an estimated compute
  value for one release are both kept with their qualifiers. A rerun creates no duplicates. All
  earlier suites pass.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### roboai-source-model-hub

Open model and dataset metadata come from the Hugging Face Hub.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Requires: `roboai-source-notable-models`
- Human prerequisites: `authorize-roboai-sources`
- Dependencies: Sampling authorization with the approved organizations and request budget.
- User-visible outcome: Repositories of approved organizations load with licence, declared
  base-model lineage, and model-card metadata, linked to model releases only through evidenced
  identity.
- Scope boundary: Metadata through the documented API; no weights, files, or dataset rows. An
  upload by another account is never a release by the named developer.
- Data and artifact paths: `domains/roboai/sources/hf_hub.yaml`, `tests/fixtures/roboai/hf_hub/`.
- Execution path: Follow onboarding steps 3-4, with pagination and conditional requests through
  general engine features.
- Acceptance gates: A re-upload, a quantized derivative, and a fine-tune are separate releases with
  typed lineage. A missing licence is a missing reason, never open. All earlier suites pass.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### roboai-curated-robot-datasheets

Robot baselines need exact datasheet observations for the watchlist families.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Requires: `roboai-source-model-hub`
- Human prerequisites: `authorize-roboai-sources`
- Dependencies: A curator and permitted datasheet access for the selected families.
- User-visible outcome: Curated observations for selected robot models load with datasheet
  revision, page, table, test conditions, qualifier, and maturity level.
- Scope boundary: Curated files only; no vendor site scraping.
- Data and artifact paths: `domains/roboai/curation/`, `tests/fixtures/roboai/datasheets/`.
- Execution path: Use the curated-file schema for observations, with fixture tests for the
  comparison profile gates.
- Acceptance gates: A repeatability value without its ISO 9283 conditions is excluded from matched
  groups but stays visible. A demonstration without a stated autonomy mode cannot rise above the
  recorded-demonstration level. All earlier suites pass.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

#### roboai-elt-implementation-audit

Release identity and condition-bound results are the hardest parts of the domain to change once
comparisons depend on them.

- Serves: `roboai-elt` -- [AI and robotics ELT](../design/spec.md#ai-and-robotics-elt)
- Agent status: CLEAR
- Requires: `roboai-domain-contracts`, `roboai-source-terms-review`, `roboai-source-notable-models`,
  `roboai-source-model-hub`, `roboai-curated-robot-datasheets`
- Human prerequisites: `authorize-roboai-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Comparisons rest on verified release and robot identity and on matched
  settings. The audit record gives every check a result and every finding a disposition. The
  current-state page lists known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: release identity and derivative lineage; benchmark, harness and setting
  comparability; trial counts; robot identity through the shared supply model; maturity levels;
  regulatory citations with application dates; metadata-only storage; licences. Fixes only; new
  behavior becomes plan tasks.
- Data and artifact paths: `domains/roboai/`, `src/kn/domains/roboai/`, `tests/fixtures/roboai/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  a re-uploaded model, a result with a changed harness version, a success rate without trials, and
  a demonstration claimed as available.
- Acceptance gates: The planted cases never share a comparison group or set availability. Every
  finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/roboai-domain.md` listed in the [areas index](current.md#areas).

### AI and robotics dashboards -- `roboai-dashboards`

#### roboai-analytics-marts

Model and robot comparisons need marts that group only matched settings.

- Serves: `roboai-dashboards` -- [AI and robotics dashboards](../design/spec.md#ai-and-robotics-dashboards)
- Agent status: CLEAR
- Requires: `roboai-elt-implementation-audit`, `space-dashboards-implementation-audit`
- Human prerequisites: `authorize-roboai-sources`, `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: The `analytics` schema holds a model release landscape mart, one comparison
  mart per profile, a robot platform mart with maturity levels, and a regulation and standards mart.
- Scope boundary: dbt models and tests. Rank only within a comparison group.
- Data and artifact paths: `analytics/dbt/models/roboai/`, `tests/analytics/`.
- Execution path: dbt tests for comparison-group isolation, maturity filtering, and unknown
  handling.
- Acceptance gates: Results with different settings never share a group. Availability counts only
  commercial maturity levels. The shared [book-rights
  fixture](current/book-sources.md#export-exclusion) passes `check_export` for every mart that reads
  evidence.
- Documentation target: A new `current/roboai-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### roboai-comparison-dashboards

Analysts need the model, benchmark, robot, and regulation views in both languages.

- Serves: `roboai-dashboards` -- [AI and robotics dashboards](../design/spec.md#ai-and-robotics-dashboards)
- Agent status: CLEAR
- Requires: `roboai-analytics-marts`
- Human prerequisites: `authorize-roboai-sources`, `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: Model landscape, benchmark comparison, robot platform, and regulation
  dashboards in `en` and `uk`.
- Scope boundary: Dashboard bundles over the existing marts. No new collection.
- Data and artifact paths: `analytics/dashboards/roboai/`, `tests/dashboards/`,
  `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Define the bundles, deploy, and run screenshot checks in both locales.
- Acceptance gates: An analyst can open "Why this fact?" from a canonical comparison value. No
  chart ranks across comparison groups or shows one overall model score. The maturity filter
  changes rows. Both locales render.
- Documentation target: `current/roboai-dashboards.md` listed in the
  [areas index](current.md#areas).

#### roboai-dashboards-implementation-audit

Benchmark dashboards invite rankings, so a grouping error would produce plausible but wrong
leaders.

- Serves: `roboai-dashboards` -- [AI and robotics dashboards](../design/spec.md#ai-and-robotics-dashboards)
- Agent status: CLEAR
- Requires: `roboai-analytics-marts`, `roboai-comparison-dashboards`
- Human prerequisites: `authorize-roboai-sources`, `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Comparisons are shown to group only matched settings. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: matched-setting grouping in every mart; maturity filters; derivative
  releases; missing values shown as missing; bilingual labels; reuse of the dashboard pattern.
  Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/dbt/models/roboai/`, `analytics/dashboards/roboai/`,
  `tests/analytics/`, `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  results that differ only in harness version, a derivative release, and a pilot shown as
  available.
- Acceptance gates: Mismatched settings never share a ranking, and missing values show as missing.
  Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and every
  fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/roboai-dashboards.md` listed in the
  [areas index](current.md#areas).

### Distributed edge sources and observations -- `distedge-elt`

#### distedge-domain-contracts

RF products, edge platforms, allocations, and the content boundary need typed contracts before any
source loads.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `domain-seeds-implementation-audit`
- Dependencies: [Distributed edge design](../design/domains/distedge.md) and the reviewed
  `distedge` seeds.
- User-visible outcome: The `distedge` schema holds software projects and releases, interface
  standards and conformity claims, equipment authorizations, spectrum allocations, benchmark
  results, datasets, and aggregate occupancy statistics. Hardware uses the shared supply classes,
  and parts that microelectronics owns are linked. Refused content classes are declared as domain
  data and checked by a general intake rule.
- Scope boundary: Contracts, policies, match profiles, the general refused-content intake rule, and
  fixtures. No source parsers and no per-source special case in the engine.
- Data and artifact paths: `domains/distedge/contracts/`, `src/kn/domains/distedge/`,
  `src/kn/engine/`, `tests/domains/distedge/`.
- Execution path: Write the contracts from the design page, the reviewed attribute dictionary,
  comparison profiles and content boundaries, then compile and rebuild. Add failing intake fixtures
  for every refused class before the engine rule.
- Acceptance gates: A fixture of each refused class (`CB01`-`CB07`) is refused before staging with a
  stable reason, and an allowed aggregate occupancy fixture loads. An allocation requires its
  jurisdiction, numeric range, service, status, and effective interval. Band labels derive from
  numeric ranges. An instantaneous bandwidth without its sample rate cannot join a comparison
  group. A product cannot hold an export-control entry that no source states.
- Documentation target: A new `current/distedge-domain.md` page listed in the
  [areas index](current.md#areas).

#### distedge-source-terms-review

Distributed edge sources need documented terms and limits before sampling.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Research: yes
- Requires: `domain-seeds-implementation-audit`
- Dependencies: Public documentation for MLPerf Inference results, the CNCF landscape repository,
  CEPT frequency information, and the watchlist vendors' datasheet terms.
- User-visible outcome: A dossier per first-wave source and catalogue state `investigating`. Each
  dossier states how the source stays clear of the refused content classes.
- Scope boundary: Documentation only; no data endpoints are called.
- Data and artifact paths: `domains/distedge/sources/dossiers/`, and the task record.
- Execution path: Follow the dossier template, and confirm or correct the proposal's licence and
  limit notes.
- Acceptance gates: Each first-wave source has a dossier or a blocker. A source whose content
  cannot be separated from the refused classes is rejected, which is a valid negative result.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### authorize-distedge-sources

Distributed edge sampling needs the owner's authorization.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `distedge-source-terms-review`
- Dependencies: The dossiers and proposed budgets prepared by an agent.
- User-visible outcome: Recorded authorizations for MLPerf Inference results, the CNCF landscape,
  CEPT frequency information, and datasheet capture, with budgets and catalogue state
  `sampling_authorized`.
- Scope boundary: First-wave sources and bounded sampling only. Export-control sources follow the
  microelectronics policy authorization.
- Data and artifact paths: `domains/distedge/sources/dossiers/`, and the task record.
- Execution path: The owner reviews each dossier and approves, narrows, or rejects it.
- Acceptance gates: Each first-wave source has a decision and budget, or a rejection with its
  reason.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-source-cncf-landscape

Edge platform identity starts from structured landscape data.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-domain-contracts`, `authorize-distedge-sources`
- Human prerequisites: `authorize-distedge-sources`
- Dependencies: Sampling authorization covering the landscape repository.
- User-visible outcome: Edge and data-platform projects load with maintaining organization,
  licence, repository, and dated maturity claims.
- Scope boundary: The landscape data file for approved categories. Membership is not adoption.
- Data and artifact paths: `domains/distedge/sources/cncf_landscape.yaml`,
  `tests/fixtures/distedge/cncf_landscape/`.
- Execution path: Follow onboarding steps 3-4.
- Acceptance gates: A project in two categories is one project. A changed maturity level is a new
  dated claim, and the old one stays as history. A rerun creates no duplicates. All earlier suites
  pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-source-spectrum-allocations

Market views need official allocation tables with their history.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-source-cncf-landscape`
- Human prerequisites: `authorize-distedge-sources`
- Dependencies: Sampling authorization covering CEPT frequency information.
- User-visible outcome: Allocations load by jurisdiction, numeric range, service, primary or
  secondary status, footnotes, and effective dates, with ITU and IEEE band tags derived by rule.
- Scope boundary: Official allocation tables only. No assignments, licensees, or station records.
- Data and artifact paths: `domains/distedge/sources/cept_allocations.yaml`,
  `tests/fixtures/distedge/cept_allocations/`.
- Execution path: Follow onboarding steps 3-4.
- Acceptance gates: Overlapping allocations in two jurisdictions stay separate. A superseded table
  keeps history, and as-of queries return the allocation in force. A range on a band edge tags by
  the declared rule. All earlier suites pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-curated-rf-datasheets

RF and edge product baselines need exact datasheet observations for the watchlist families.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-source-spectrum-allocations`
- Human prerequisites: `authorize-distedge-sources`
- Dependencies: A curator and permitted datasheet access for the selected families.
- User-visible outcome: Curated observations for selected SDR, receiver, monitoring, timing, and
  edge products load with datasheet revision, page, table, conditions, and qualifier.
- Scope boundary: Curated files only; no vendor site scraping. Product metadata only.
- Data and artifact paths: `domains/distedge/curation/`, `tests/fixtures/distedge/datasheets/`.
- Execution path: Use the curated-file schema for observations, with fixture tests for the
  comparison profile gates.
- Acceptance gates: A noise figure without its frequency and gain is excluded from matched groups
  but stays visible. A bearing accuracy without its test environment stays labeled vendor-stated
  and unranked. All earlier suites pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-source-mlperf-inference

Edge system performance starts from published MLPerf Inference results.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-curated-rf-datasheets`, `microelectronics-elt-implementation-audit`
- Human prerequisites: `authorize-distedge-sources`, `authorize-microelectronics-sources`
- Dependencies: Sampling authorization covering the edge-category results.
- User-visible outcome: Edge results load with round, division, scenario, model, accuracy target,
  system, and measured power where reported. Systems link to parts only through evidenced identity.
- Scope boundary: Published results only, through the same MLPerf parser and comparison rules as
  MLPerf Tiny. One collection serves the distedge candidate `E01` and the microelectronics
  candidate `D17` (MLPerf Edge), and each result loads once. No derived ranking across rounds.
- Data and artifact paths: `domains/distedge/sources/mlperf_inference.yaml`,
  `tests/fixtures/distedge/mlperf_inference/`.
- Execution path: Follow onboarding steps 3-4, extending the general MLPerf parser instead of adding
  a second one.
- Acceptance gates: Results from different rounds, divisions, scenarios, or power boundaries never
  share a comparison group. Both catalogue rows point to the one source definition, and a rerun
  creates no duplicate results. The MLPerf Tiny suite still passes. All earlier suites pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-policy-references

Export-control entries cited for RF and edge products need the shared policy evidence.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-source-mlperf-inference`
- Human prerequisites: `authorize-distedge-sources`, `authorize-microelectronics-sources`
- Dependencies: The target-market policy observations from the microelectronics group and an
  approval covering the control-list sources named in the dossier.
- User-visible outcome: Control-list entries relevant to SDR, monitoring, and edge products are
  queryable by jurisdiction and effective date through the shared policy observations. Products
  link to them only through cited classifications.
- Scope boundary: Informational policy evidence through the shared mechanism. No new policy model
  and no determination.
- Data and artifact paths: `domains/distedge/`, `tests/fixtures/distedge/`.
- Execution path: Extend the shared policy sources with the cited entries and link products through
  curated classification statements.
- Acceptance gates: A product without a cited classification shows unknown. A superseded list
  version keeps history. Switching markets changes only the policy detail. All earlier suites pass.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

#### distedge-elt-implementation-audit

The content boundary and condition-bound RF observations decide whether the domain stays technology
awareness and whether its comparisons hold.

- Serves: `distedge-elt` -- [Distributed edge ELT](../design/spec.md#distributed-edge-elt)
- Agent status: CLEAR
- Requires: `distedge-domain-contracts`, `distedge-source-terms-review`,
  `distedge-source-cncf-landscape`, `distedge-source-spectrum-allocations`,
  `distedge-curated-rf-datasheets`, `distedge-source-mlperf-inference`,
  `distedge-policy-references`
- Human prerequisites: `authorize-distedge-sources`, `authorize-microelectronics-sources`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The domain rests on enforced content boundaries and matched conditions. The
  audit record gives every check a result and every finding a disposition. The current-state page
  lists known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: refused content classes at every intake path, including curated files and
  replay; RF observation conditions; band derivation at edges; allocation history and
  jurisdictions; MLPerf round and division comparability; export-control citations; shared supply
  identity. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `domains/distedge/`, `src/kn/domains/distedge/`,
  `tests/fixtures/distedge/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  an I/Q recording in a curated file, an emitter identifier with coordinates in a dataset record, a
  range on a band edge, and two allocation table editions.
- Acceptance gates: Every planted refused class is rejected before staging at every intake path,
  and allocation history answers as-of queries. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test.
  `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/distedge-domain.md` listed in the [areas index](current.md#areas).

### Distributed edge dashboards -- `distedge-dashboards`

#### distedge-analytics-marts

RF and edge comparisons need marts that group only matched conditions.

- Serves: `distedge-dashboards` -- [Distributed edge dashboards](../design/spec.md#distributed-edge-dashboards)
- Agent status: CLEAR
- Requires: `distedge-elt-implementation-audit`, `space-dashboards-implementation-audit`
- Human prerequisites: `authorize-distedge-sources`, `authorize-microelectronics-sources`,
  `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: The `analytics` schema holds one comparison mart per RF and edge profile,
  an edge platform mart, an allocation mart by jurisdiction and date, and a watch mart.
- Scope boundary: dbt models and tests. Rank only within a comparison group. No emitter, sensor, or
  device location appears in any mart.
- Data and artifact paths: `analytics/dbt/models/distedge/`, `tests/analytics/`.
- Execution path: dbt tests for comparison-group isolation, band filtering by numeric range, and
  unknown handling.
- Acceptance gates: Incomparable records never share a comparison group. Band filters select by
  numeric range. The shared [book-rights fixture](current/book-sources.md#export-exclusion) passes
  `check_export` for every mart that reads evidence.
- Documentation target: A new `current/distedge-dashboards.md` page listed in the
  [areas index](current.md#areas).

#### distedge-comparison-dashboards

Analysts need RF, edge platform, allocation, and watch views in both languages.

- Serves: `distedge-dashboards` -- [Distributed edge dashboards](../design/spec.md#distributed-edge-dashboards)
- Agent status: CLEAR
- Requires: `distedge-analytics-marts`, `microelectronics-dashboards-implementation-audit`
- Human prerequisites: `authorize-distedge-sources`, `authorize-gdelt-collection`,
  `authorize-microelectronics-sources`, `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: RF comparison, edge platform, allocation, and watch dashboards in `en` and
  `uk`, with the shared market panel for allocation and export-control detail.
- Scope boundary: Dashboard bundles over the existing marts and the shared market panel. No new
  collection, no map of emitters, sensors, or devices, and no live spectrum display.
- Data and artifact paths: `analytics/dashboards/distedge/`, `tests/dashboards/`,
  `$DATA_DIR/e2e/<run-id>/`.
- Execution path: Define the bundles, deploy, and run screenshot checks in both locales.
- Acceptance gates: An analyst can open "Why this fact?" from a canonical comparison value.
  Switching jurisdiction changes only the cited allocation and policy detail, with identical product
  IDs, row counts, and ranks. No chart ranks across comparison groups. Both locales render.
- Documentation target: `current/distedge-dashboards.md` listed in the
  [areas index](current.md#areas).

#### distedge-dashboards-implementation-audit

Market panels sit beside technical rankings, so a leak of policy or allocation into a rank would
mislead without any visible failure.

- Serves: `distedge-dashboards` -- [Distributed edge dashboards](../design/spec.md#distributed-edge-dashboards)
- Agent status: CLEAR
- Requires: `distedge-analytics-marts`, `distedge-comparison-dashboards`
- Human prerequisites: `authorize-distedge-sources`, `authorize-gdelt-collection`,
  `authorize-microelectronics-sources`, `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Rankings are shown to depend only on matched technical conditions. The
  audit record gives every check a result and every finding a disposition. The current-state page
  lists known limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: matched-condition grouping; band filters at edges; jurisdiction switches;
  missing values shown as missing; absence of any location or live spectrum surface; bilingual
  labels. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `analytics/dbt/models/distedge/`, `analytics/dashboards/distedge/`,
  `tests/analytics/`, `tests/dashboards/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Plant
  observations that differ in one condition, a range on a band edge, and a market with no cited
  entry.
- Acceptance gates: Mismatched conditions never share a ranking, and a market switch never changes
  a rank. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/distedge-dashboards.md` listed in the
  [areas index](current.md#areas).

### Supplier inquiries and response evidence -- `supplier-inquiries`

#### inquiry-contact-lists

Operators need a justified list of business channels for a specific request.

- Serves: `supplier-inquiries` -- [Supplier inquiries](../design/spec.md#supplier-inquiries)
- Agent status: CLEAR
- Dependencies: Approved-source fixtures with synthetic organizations, channels and relations.
- User-visible outcome: An operator can review matches for a product, company or topic and
  export selected contacts or just email addresses for an RFI, RFP or RFQ.
- Scope boundary: Versioned briefs, identity and topic resolution, cited channel observations,
  eligibility, ranking, deduplication, selection, suppression and private export. No live
  discovery, personal contacts, mailbox access or message delivery.
- Data and artifact paths: `contracts/core/`, `src/kn/inquiries/`, `tests/inquiries/` and
  `$DATA_DIR/inquiries/<run-id>/`.
- Execution path: Register contracts and use the existing source, identity, semantic and
  evidence layers. Exercise the CLI from brief through review and export with a fixed clock.
- Acceptance gates: Assert exact ordered results, reasons and citations across target and
  request types. Cover ambiguous aliases, regional filters, duplicate paths, shared inboxes,
  forms, stale evidence and empty lists. Changed selections invalidate approval. Recheck
  restrictions at export and verify zero prohibited addresses and zero outbound calls.
  `make ci` and the database integration tests pass.
- Documentation target: New `current/supplier-inquiries.md` in the [areas index](current.md#areas).

#### inquiry-response-evidence

Operators need to trace a supplier's answer to the exact question and terms it covers.

- Serves: `supplier-inquiries` -- [Supplier inquiries](../design/spec.md#supplier-inquiries)
- Agent status: CLEAR
- Requires: `inquiry-contact-lists`
- Dependencies: Synthetic replies and permissions only.
- User-visible outcome: Operators can record recipient outcomes, import sanitized answers,
  inspect revisions and review disputed or incomplete evidence.
- Scope boundary: Private prefetched packages, per-recipient events, suppression, conditional supply
  observations, rights, retention and replay. Exclude correspondence, awards and ordering.
- Data and artifact paths: `contracts/core/`, `src/kn/inquiries/`, `tests/inquiries/`,
  `tests/integration/` and `$DATA_DIR/inquiries/<run-id>/`.
- Execution path: Validate the reviewed package profile and rights before staging. Exercise
  CLI intake through identity resolution, claim selection and supply projections. Rebuild
  twice from permitted inputs and decisions.
- Acceptance gates: Match answers to the correct request revision and respondent. Test
  duplicate, corrected, conflicting and unmatched replies, missing quantities, expired prices,
  declines and silence. Verify opt-outs across inquiries, refusal before storage, redacted
  diagnostics and identical replay without restoring purged data. `make ci` and `make ci-local`
  pass.
- Documentation target: `current/supplier-inquiries.md` in the [areas index](current.md#areas).

#### supplier-inquiries-implementation-audit

Verify the full path from a brief to a rights-filtered answer before integrated backfill.

- Serves: `supplier-inquiries` -- [Supplier inquiries](../design/spec.md#supplier-inquiries)
- Agent status: CLEAR
- Requires: `inquiry-response-evidence`
- Dependencies: Both task records and the [audit checks](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: Reproducible contact lists and response lineage with documented limits.
- Scope boundary: CLI, access controls, contracts, evidence, supply and recovery. No live contact.
- Data and artifact paths: `src/kn/`, `tests/`, `$DATA_DIR/inquiries/<run-id>/` and the task record.
- Execution path: Repeat both fixture suites through the CLI. Withdraw rights between review
  and export, then restore with a suppressed address and a restricted quote.
- Acceptance gates: All six audit checks have evidence. No blocked channel or private value
  reaches an unauthorized reader. Every finding has a disposition, no blocker remains and
  fixes start with failing regressions. `make ci` and the database integration tests pass.
- Documentation target: `current/supplier-inquiries.md` in the [areas index](current.md#areas).

### Integrated model and backfill -- `model-baseline`

#### development-model-baseline

Release evaluation needs one integrated rebuild and backfill across the complete registry.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Execution stage: MODEL
- Requires: `data-interchange-implementation-audit`, `space-elt-implementation-audit`,
  `gdelt-elt-implementation-audit`, `microelectronics-elt-implementation-audit`,
  `roboai-elt-implementation-audit`, `distedge-elt-implementation-audit`,
  `supplier-inquiries-implementation-audit`
- Human prerequisites: `authorize-distedge-sources`, `authorize-gdelt-collection`,
  `authorize-microelectronics-sources`, `authorize-roboai-sources`,
  `authorize-space-source-sampling`
- Dependencies: The [contract workflow](../guide/schema-first-development.md), registered
  core/domain contracts, reviewed seeds and deterministic fixture data. No live source is needed.
  [Record 0030](records/0030-data-contracts-development-model-baseline.md) prepares the
  [registered-subset check](current/data-contracts/model-baseline.md); the complete checkpoint
  also needs fixtures from every registered owner.
- User-visible outcome: One compiled development baseline contains the identity, evidence, human
  verification, supply/measurement, inquiry, source/run, exchange and five domain models together.
  Runtime tasks can use these definitions without introducing another interpretation of a key,
  timestamp, unit, missing reason or review scope.
- Scope boundary: Cross-contract compatibility, common traits and field IDs, constraints, seed
  references, permissions, rebuild/backfill and fixture round trips. This is a development
  checkpoint, not the release freeze or a promise that no future additive fields will be needed.
- Data and artifact paths: `contracts/`, `src/kn/contracts/resources/`, `generated/contracts/`,
  `src/kn/db/`, `tests/integration/`, `$DATA_DIR/model-baseline/<run-id>/`.
- Execution path: Compile the complete registry, load representative fixtures for every model,
  rebuild twice, and compare identifiers, values, review metadata and all contract markers.
  Extend `make model-baseline` and its fixture-owner coverage as prerequisite models register;
  the registered-subset run alone does not satisfy this checkpoint.
- Acceptance gates: Every registered contract compiles and rebuilds as one set. IDs and references,
  typed measurements, multilingual text, verification targets, cursors and exchange keys agree
  across owners. The real SATCOM fixture remains lossless. Two rebuilds preserve deterministic
  model data and human decision provenance; no live fetch or runtime engine is required. Review
  the generated diff as one baseline. Record recovery inputs, the development database backfill
  and post-rebuild verification in the checkpoint record. `make ci` and `make ci-local` pass.
  Existing snapshot-shaped SATCOM tables and new canonical tables have explicit ownership and
  non-colliding names/field IDs; original source fields are not silently reinterpreted.
- Documentation target: [Data contracts](current/data-contracts.md).

#### model-baseline-implementation-audit

Later engines and counterpart adapters will depend on the shared model boundaries and keys.

- Serves: `data-contracts` -- [Data contracts](../design/spec.md#data-contracts)
- Agent status: CLEAR
- Requires: `development-model-baseline`
- Human prerequisites: `authorize-distedge-sources`, `authorize-gdelt-collection`,
  `authorize-microelectronics-sources`, `authorize-roboai-sources`,
  `authorize-space-source-sampling`
- Dependencies: The model task records and [implementation audit](../guide/planning-workflow.md#implementation-audits)
  checks. No live pipeline or owner access is needed.
- User-visible outcome: The integrated model has a documented result for every audit check and
  a disposition for every finding before release migration work.
- Scope boundary: Keys and versions, cross-model references, shared verification and measurement
  traits, source/run and exchange state, source preservation, extension points and rebuild replay.
  Fix in-scope defects; new capabilities follow the planning workflow.
- Data and artifact paths: `contracts/`, `src/kn/`, `tests/integration/`, and the task record.
- Execution path: Rerun model acceptance fixtures, plant mismatched references/traits, a changed
  review target, a missing unit/condition and a replay interruption, then complete the six checks.
- Acceptance gates: Every finding has severity, evidence and disposition. No blocker is accepted;
  fixes start with a failing regression. Extensions cannot silently redefine stable field IDs.
  `make ci` and the applicable integration checks pass.
- Documentation target: [Data contracts](current/data-contracts.md).

### Bilingual dashboard and map acceptance -- `localization`

#### bilingual-acceptance-suite

Release needs end-to-end proof that dashboards and maps work in both languages.

- Serves: `localization` -- [Localization](../design/spec.md#localization)
- Agent status: CLEAR
- Requires: `space-dashboards-implementation-audit`, `gdelt-dashboards-implementation-audit`,
  `microelectronics-dashboards-implementation-audit`, `roboai-dashboards-implementation-audit`,
  `distedge-dashboards-implementation-audit`
- Human prerequisites: `authorize-distedge-sources`, `authorize-gdelt-collection`,
  `authorize-microelectronics-sources`, `authorize-roboai-sources`,
  `authorize-space-source-sampling`
- Dependencies: Browser automation when product browser surfaces exist. The available CLI and
  multilingual data checks are documented in
  [current acceptance coverage](current/localization.md#bilingual-acceptance); the open
  [task record](records/0013-localization-bilingual-acceptance-suite.md) preserves partial evidence.
- User-visible outcome: One command verifies dashboard controls, filters, and maps in both languages
  and saves screenshots.
- Scope boundary: Dashboard and map interface text, formatting, and fact display. Source text in
  any language retains its language and provenance through ingestion and later translation.
- Data and artifact paths: `tests/e2e/`, `$DATA_DIR/e2e/<run-id>/` for screenshots, and `locales/`.
- Execution path: Extend `make test-bilingual` with browser paths against multilingual fixtures.
  Check key coverage, Cyrillic rendering, dates, numbers, units, and missing-value labels. Run
  `make bilingual-acceptance` to require all release paths. Retain screenshots and fallback metadata
  for both languages.
- Acceptance gates: Both languages pass on every dashboard and map with no untranslated critical
  strings. Missing data translations use the documented fallback and retain original metadata.
- Documentation target: `current/localization.md` listed in the [areas index](current.md#areas).

#### localization-implementation-audit

Message keys, plural rules, and locale fallback need verification across dashboards and maps.

- Serves: `localization` -- [Localization](../design/spec.md#localization)
- Agent status: CLEAR
- Requires: `bilingual-acceptance-suite`
- Human prerequisites: `authorize-distedge-sources`, `authorize-gdelt-collection`,
  `authorize-microelectronics-sources`, `authorize-roboai-sources`,
  `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Every dashboard and map works in `en` and `uk`. The audit record gives
  every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Dashboard and map key parity, Ukrainian plurals, number/date/unit formatting,
  missing-interface-key rejection, text expansion, Cyrillic rendering, and source-text fallback.
  Verify that the CLI uses English and that its JSON contract is stable.
- Data and artifact paths: `src/kn/i18n/`, `locales/`, `tests/e2e/`, `docs/impl/plan.md`, and the
  task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Remove
  one `uk` key, add a pseudo-locale with long strings, and render the plural cases 0, 1, 2, 5, 11,
  12, 21, and 22.
- Acceptance gates: A missing key fails the catalog check in either direction. The pseudo-locale
  shows no truncated or hard-coded string on the tested surfaces. Plural forms follow the CLDR rules
  for `uk`. Every finding has a severity, evidence, and a disposition, no `blocker` is accepted, and
  every fix starts from a failing regression test. `make ci` passes with the scheduled tasks in the
  plan.
- Documentation target: `current/localization.md` listed in the [areas index](current.md#areas).

#### review-ukrainian-terminology

Core Ukrainian terminology needs review by a Ukrainian technical speaker.

- Serves: `localization` -- [Localization](../design/spec.md#localization)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `localization-implementation-audit`
- Dependencies: A Ukrainian technical speaker named by the owner. An agent prepares a glossary
  export of every `uk` UI string and every vocabulary label that still falls back to English, with
  context and the [translation review fields](current/ontology-taxonomy/text.md#label-and-review-rules).
- User-visible outcome: Reviewed Ukrainian terminology for dashboards, maps, and vocabulary labels.
- Scope boundary: Review and corrections of catalogs and labels.
- Data and artifact paths: `locales/uk/`, `domains/<domain>/seeds/`, and the task record.
- Execution path: The agent exports the glossary. The reviewer annotates it. The agent applies the
  corrections and reruns the bilingual checks.
- Acceptance gates: The reviewer signs off in the task record, and the bilingual checks pass after
  the corrections.
- Documentation target: `current/localization.md` listed in the [areas index](current.md#areas).

### Security, recovery and performance -- `operations-hardening`

#### provide-target-server-and-backup

Measured operations need the real host and an off-host backup destination.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Dependencies: The owner provides access to the target server (at least 32 GB RAM, 4 TB disk,
  NVIDIA 16 GB VRAM), confirmed CPU, disk, and driver details, and an encrypted off-host backup
  destination. An agent prepares the host checklist.
- User-visible outcome: A recorded host profile and backup destination.
- Scope boundary: Access and facts only. Credentials stay out of Git.
- Data and artifact paths: `deploy/hosts/` (non-secret profile), and the task record.
- Execution path: The owner supplies access, and the agent records the non-secret profile.
- Acceptance gates: The host profile and backup destination are recorded, and the agent can reach
  the host with the provided access.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### reverse-proxy-auth

Superset and Kestra must not be reachable without TLS and authentication.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: CLEAR
- Requires: `space-dashboards-implementation-audit`, `orchestration-implementation-audit`
- Human prerequisites: `approve-space-source-enablement`, `authorize-space-source-sampling`
- Dependencies: The owner's choice of authentication backend; the default is proxy basic or OIDC
  authentication on a private network.
- User-visible outcome: Caddy fronts Superset and Kestra with TLS and authentication. Superset
  roles map to database roles.
- Scope boundary: The proxy, its certificates, and role mapping. No public exposure.
- Data and artifact paths: `deploy/proxy/`, `deploy/compose.yaml`, `tests/integration/`.
- Execution path: Pin by digest, and test unauthenticated, analyst, and admin access.
- Acceptance gates: Unauthenticated requests are refused. An analyst cannot reach Kestra. No
  service port bypasses the proxy.
- Documentation target: A new `current/operations.md` page listed in the
  [areas index](current.md#areas).

#### security-test-suite

Security properties need one consolidated, repeatable proof.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: CLEAR
- Requires: `reverse-proxy-auth`, `obsidian-export-implementation-audit`,
  `inventree-exchange-implementation-audit`, `supplier-inquiries-implementation-audit`
- Human prerequisites: `approve-space-source-enablement`, `authorize-space-source-sampling`
- Dependencies: none.
- User-visible outcome: `make security` runs the checks for schema isolation, loader DDL denial,
  restricted-fact denial, unauthorized users, secrets in logs and ZIPs, SSRF, archive traversal,
  decompression bombs, counterpart writes without approval, and personal data in counterpart
  reads.
- Scope boundary: Consolidation and gap filling across existing tests.
- Data and artifact paths: `tests/security/`, `Makefile`.
- Execution path: Map each property in the specification to a test. Withdraw permission for one
  of two supporting claims and rebuild the mart and ZIP from the remaining permitted evidence.
  Repeat with both supports restricted and verify that the value disappears from both outputs.
  Check that private inquiry lists and replies cannot leak through logs, analytics, vaults,
  interchange packages or counterpart writes.
- Acceptance gates: Every property has a passing test, and a planted violation fails each test.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### backup-restore-drill

Recovery objectives must be measured, not assumed.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: RUN NEEDED
- Requires: `provide-target-server-and-backup`, `security-test-suite`
- Human prerequisites: `approve-space-source-enablement`, `authorize-space-source-sampling`,
  `provide-target-server-and-backup`
- Dependencies: The target server, the off-host backup destination, and the archive
  [backup and restore order](current/raw-archive.md#back-up-and-restore).
- User-visible outcome: Nightly backups of databases, globals, committed archive batches,
  withdrawal and purge records, decision logs, the identity event log, and the exchange ledger.
  A written runbook
  covers recovery with and without the optional fetch-index backup.
- Scope boundary: Backup jobs, retention, the restore drill into an isolated instance, and
  achieved RPO and RTO.
- Data and artifact paths: `deploy/backup/`, `docs/guide/operations-runbook.md`,
  `$DATA_DIR/backups/`, and the task record.
- Execution path: Restore into an isolated stack with an explicit archive root. Apply current
  withdrawal records and reapply reported purges before opening reader access. Rebuild the fetch
  index in its configured root and verify hashes, constraints and dashboard queries. Time the drill
  including index recovery.
- Acceptance gates: The restore passes its checks with the index backup withheld. The achieved
  RPO and RTO are recorded against the proposed 24 h and 8 h objectives.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### performance-gate

The target host must handle the declared load within the memory budget.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: RUN NEEDED
- Requires: `backup-restore-drill`, `gdelt-dashboards-implementation-audit`
- Human prerequisites: `approve-space-source-enablement`, `authorize-gdelt-collection`,
  `authorize-space-source-sampling`, `provide-target-server-and-backup`
- Dependencies: Access to the target server.
- User-visible outcome: A measured report covering synthetic load, dashboard and map p95, ingestion
  memory, disk growth and the scale triggers for the raw archive index.
- Scope boundary: Synthetic data only (50k catalog rows, 100k articles, 1M observations), with 2
  readers and 1 ingest. Exercise both many small sources across domains and one bulk-heavy source.
- Data and artifact paths: `tests/performance/`, `$DATA_DIR/perf/<run-id>/`, and the task record.
- Execution path: Declare lookup and reindex budgets before measuring, with full reindex inside
  the restore time budget. Generate the load, measure query plans and timings, and adjust the
  Compose limits. For each archive shape, record domain, source and capture counts, stored bytes,
  archive and index file counts, scoped lookup p95, file planning time, and full and scoped
  reindex duration and peak memory.
  Profile the warmed PostgreSQL identity submit benchmark on the target host to diagnose the
  [scale gate miss recorded on the base tree](records/0058-ingestion-engine-ingestion-state-contracts.md#findings).
  The [lifecycle registry record](records/0062-source-management-source-lifecycle-registry.md#findings)
  reproduces it on the original revision for that task.
- Acceptance gates: Dashboard and map p95 are at most 5 s. There is no out-of-memory failure. Any
  deviation is recorded with measurements. Record whether either archive shape meets the
  [reopening condition](future-research.md#raw-archive-format-selection----avro-and-iceberg-for-the-raw-archive).
  Verify the existing median submit ratio of at most 2.0 between 50,000 and 5,000 objects.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

#### operations-hardening-implementation-audit

Authentication, isolation, and recovery protect every service, so a gap found after deployment
exposes the whole host.

- Serves: `operations-hardening` -- [Operations hardening](../design/spec.md#operations-hardening)
- Agent status: RUN NEEDED
- Requires: `reverse-proxy-auth`, `security-test-suite`, `backup-restore-drill`,
  `performance-gate`
- Human prerequisites: `approve-space-source-enablement`, `authorize-gdelt-collection`,
  `authorize-space-source-sampling`, `provide-target-server-and-backup`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. Inspect the measured
  restore and performance reports.
- User-visible outcome: The host runs on verified security controls. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: TLS and authentication on every endpoint published beyond loopback,
  and authentication on loopback endpoints such as the database port; session and cookie
  settings; schema isolation and least-privilege roles; loader DDL denial; secrets in the
  environment, logs, and backups; dependency and image vulnerability scans; outbound network limits;
  a test for each threat the specification names. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/proxy/`, `deploy/compose.yaml`, `tests/security/`,
  `tests/integration/`, `Makefile`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Run
  `make security`, scan every published port without credentials, try each role against a schema it
  must not reach, and search logs and generated files for a planted secret.
- Acceptance gates: No endpoint published beyond loopback answers without TLS and
  authentication, and no loopback endpoint answers without authentication. Each role is
  refused outside its grants. No planted secret appears in any output. Every finding has a severity,
  evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/operations.md` listed in the [areas index](current.md#areas).

### Vocabulary publication namespace -- `vocabulary-namespace`

#### vocabulary-namespace-implementation-audit

Verify the owner's decision and its effect on the published interface.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: CLEAR
- Dependencies: The [namespace decision and its retained evidence](records/0041-ontology-taxonomy-decide-vocabulary-uri-namespace.md).
- User-visible outcome: Exports reflect the approved namespace and preserve internal keys.
- Scope boundary: The approved public URI base, exports and stable internal term IDs.
- Data and artifact paths: The owner task record, its artifacts and the numbered audit record.
- Execution path: Re-export multilingual SKOS fixtures and compare term identities across parses.
- Acceptance gates: Check the group's evidence and downstream compatibility under the
  [audit procedure](../guide/planning-workflow.md#implementation-audits). Fix or gate blockers,
  assign every finding and run `make ci`.
- Documentation target: [Ontology and taxonomy](current/ontology-taxonomy.md).

### Release migration -- `release-readiness`

#### approve-release

Leaving the development phase is the owner's decision.

- Serves: `release-readiness` -- [Release readiness](../design/spec.md#release-readiness)
- Lane: HUMAN
- Agent status: HUMAN-GATED
- Requires: `review-ukrainian-terminology`, `review-space-dashboards`,
  `counterpart-acceptance-implementation-audit`, `model-baseline-implementation-audit`,
  `localization-implementation-audit`, `operations-hardening-implementation-audit`,
  `vocabulary-namespace-implementation-audit`
- Dependencies: The evidence of every capability evaluation, compiled by an agent into a release
  checklist. Through their own prerequisites, these gates cover the bilingual suite, all five
  domains' dashboards, scheduled ingestion, security, the restore drill, InvenTree exchange with
  `vl-itree`, and identity calibration. If a newer stable InvenTree release exists at approval,
  the upgrade check runs on it first, so the joint release ships on the newest stable release.
- User-visible outcome: Approval of the release scope, or a narrowed scope with deferred
  capabilities named.
- Scope boundary: Release decision only.
- Data and artifact paths: The task record.
- Execution path: The owner reviews the checklist and decides.
- Acceptance gates: A recorded decision with its scope.
- Documentation target: `current/release.md` listed in the [areas index](current.md#areas).

#### release-migration-mode

After release approval, schema change must preserve data instead of rebuilding.

- Serves: `release-readiness` -- [Release readiness](../design/spec.md#release-readiness)
- Agent status: CLEAR
- Research: yes
- Requires: `approve-release`
- Human prerequisites: `align-vl-itree-release`, `approve-inventree-write-exchange`,
  `approve-release`, `approve-space-source-enablement`, `authorize-distedge-sources`,
  `authorize-gdelt-collection`, `authorize-microelectronics-sources`, `authorize-roboai-sources`,
  `authorize-space-source-sampling`, `provide-inventree-instance-access`,
  `provide-target-server-and-backup`, `review-space-dashboards`, `review-ukrainian-terminology`
- Dependencies: The release approval and its scope.
- User-visible outcome: Contracts at `1.0.0` and versioned migrations generated from contract
  diffs. Destructive-change refusal, dataset versions, and the released-environment guard on
  rebuild are active. The interchange contract is frozen at `1.0.0` with its upgrade chain.
- Scope boundary: Release verification of the SQLAlchemy/Alembic governance against the full
  generated model, then baseline and guard. No feature work.
- Data and artifact paths: `contracts/`, `migrations/`, `src/kn/db/`, `tests/integration/`.
- Execution path: Verify Alembic on full-model fixture diffs, baseline, and add release migration tests.
- Acceptance gates: An empty-database migration and an additive `1.0.0` -> `1.1.0` change preserve
  records, identifiers, and provenance. A breaking change without a plan is refused. Rebuild is
  refused when released.
- Documentation target: A new `current/release.md` page listed in the
  [areas index](current.md#areas).

#### release-readiness-implementation-audit

Release migration mode ends rebuild-based development, so it must preserve every durable input and
decision before the first versioned migration ships.

- Serves: `release-readiness` -- [Release readiness](../design/spec.md#release-readiness)
- Agent status: CLEAR
- Requires: `release-migration-mode`
- Human prerequisites: `align-vl-itree-release`, `approve-inventree-write-exchange`,
  `approve-release`, `approve-space-source-enablement`, `authorize-distedge-sources`,
  `authorize-gdelt-collection`, `authorize-microelectronics-sources`, `authorize-roboai-sources`,
  `authorize-space-source-sampling`, `provide-inventree-instance-access`,
  `provide-target-server-and-backup`, `review-space-dashboards`, `review-ukrainian-terminology`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The first release migrates without losing durable state. The audit record
  gives every check a result and every finding a disposition. The current-state page lists known
  limitations, and each scheduled finding is a plan task.
- Scope boundary: Focus: migration generation from contract diffs; forward and rollback paths;
  preservation of identity, claims, decisions, and bindings; the move from the last development
  rebuild; the interchange contract freeze; joint release pins; drift between migrations and
  contracts. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `contracts/`, `migrations/`, `src/kn/db/`, `tests/integration/`,
  `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Apply
  every migration to a copy of the development database, roll back one step, and compare the data
  before and after.
- Acceptance gates: Migrations keep every identity, claim, decision, and binding row. A rollback
  restores the previous schema without data loss. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test. `make
  ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/release.md` listed in the [areas index](current.md#areas).

### Vocabulary drift monitoring -- `vocabulary-drift`

#### official-publication-drift-check (optional)

The publication reviews pin checksums of mutable URLs, but nothing notices when a publisher
replaces the bytes behind a reviewed edition.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: RUN NEEDED
- Dependencies: Network access to the publishers listed in the
  [publication reviews](current/ontology-taxonomy/verification.md#primary-publications). The ESA
  GPT and OECD downloads may need the owner's browser, as in record 0022 and record 0023.
- User-visible outcome: `kn vocabulary drift-check` re-fetches each pinned publication within a
  request budget and reports `unchanged`, `drifted`, or `unreachable` per scheme, with the new
  checksum. A drifted publication keeps its reviewed state, marked as drifted, until a new
  comparison.
- Scope boundary: Fetch, checksum, and report only, through the source-safety rules: allowlisted
  hosts, size limits, no credentials. No automatic re-verification and no seed change.
- Data and artifact paths: `src/kn/semantic/`, `$DATA_DIR/taxonomy-verification/drift-<run-id>/`,
  `tests/semantic/`.
- Execution path: Unit tests use a local stub server for unchanged, drifted, redirected, oversized
  and unreachable publications; the declared run checks the real publishers once.
- Acceptance gates: Every stub case gives its status without network access. The declared run
  reports a status for every pinned publication and is retained under `DATA_DIR`. `make ci` passes.
- Documentation target: `current/ontology-taxonomy.md` listed in the
  [areas index](current.md#areas).

#### vocabulary-drift-implementation-audit (optional)

Verify the vocabulary drift monitoring handoff against its specification and the next consumer.

- Serves: `ontology-taxonomy` -- [Ontology and taxonomy](../design/spec.md#ontology-and-taxonomy)
- Agent status: RUN NEEDED
- Requires: `official-publication-drift-check`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Compare an unchanged publication with a changed edition. Check that drift
  preserves reviewed terms and opens an actionable review.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: [Current-state areas](current.md#areas).

### Incremental InvenTree updates -- `inventree-feed`

#### inventree-change-feed (optional)

Listing every resource is wasteful once the instance can report its own changes.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `counterpart-acceptance-implementation-audit`
- Human prerequisites: `align-vl-itree-release`, `approve-inventree-write-exchange`,
  `provide-inventree-instance-access`
- Dependencies: Access to `/api/audit/` for the exchange user on the target release.
- User-visible outcome: Incremental imports read the InvenTree audit log as a change feed and fetch
  only the changed objects. A periodic full listing catches missed events.
- Scope boundary: A cursor over audit events per resource and a profile capability flag. No
  webhooks or plugins.
- Data and artifact paths: `src/kn/interchange/inventree/`, `tests/interchange/inventree/`.
- Execution path: Use fixture audit pages from the target release, then compare live with a full
  listing.
- Acceptance gates: On the test service, a change-feed import followed by a full listing finds no
  difference. An audit gap triggers a full listing.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).

#### inventree-feed-implementation-audit (optional)

Verify the incremental inventree updates handoff against its specification and the next consumer.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Requires: `inventree-change-feed`
- Human prerequisites: `align-vl-itree-release`, `approve-inventree-write-exchange`,
  `provide-inventree-instance-access`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Replay a gap and a duplicate audit page. Compare the result with a full listing
  and verify the recorded cursor.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: [Current-state areas](current.md#areas).

### Additional space sources -- `space-extensions`

#### space-source-space-track (optional)

Space-Track would corroborate catalog identity and status.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: An owner-provided Space-Track account and approval of its terms. Credentials stay
  in the environment only.
- User-visible outcome: Catalog status corroboration claims linked by NORAD ID, kept separate from
  GP data.
- Scope boundary: Authenticated API use within the documented limits. No redistribution beyond
  the terms.
- Data and artifact paths: `domains/space/sources/space_track.yaml`,
  `tests/fixtures/space/space_track/`.
- Execution path: Follow the onboarding workflow with credentials redacted from every record.
- Acceptance gates: Corroboration claims link without merging sources. Redaction tests pass. All
  earlier suites pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-source-regulatory-registers (optional)

UNOOSA registration and ITU filing evidence would add registration and intent facts.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: A terms review and sampling authorization for UNOOSA and ITU Space Explorer.
- User-visible outcome: Registration and filing records load as `regulatory_record` claims, never
  as deployment or ownership.
- Scope boundary: Permitted exports or pages only. Filing, licence, and deployment stay distinct.
- Data and artifact paths: `domains/space/sources/`, `tests/fixtures/space/`.
- Execution path: Follow the onboarding workflow, with document extraction last in parser order.
- Acceptance gates: No filing creates a constellation count or availability. All earlier suites
  pass.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

#### space-extensions-implementation-audit (optional)

Verify the additional space sources handoff against its specification and the next consumer.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Requires: `space-source-space-track`, `space-source-regulatory-registers`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Recheck each source authorization, quota and redistribution rule. Replay each
  permitted fixture and check refusal paths for denied access.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).

### GDELT native stream sampling -- `gdelt-native`

#### gdelt-selective-native-streams (optional)

Selected GKG, Events, and Mentions rows would add native context to watches.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-elt-implementation-audit`
- Human prerequisites: `authorize-gdelt-collection`, `authorize-space-source-sampling`
- Dependencies: Collection authorization for the 15-minute files. BigQuery only with an approved
  budget.
- User-visible outcome: Rows that match the watch criteria load with native grain and joins.
  Unselected files are discarded after filtering.
- Scope boundary: Bounded windows only; no archive mirror.
- Data and artifact paths: `domains/gdelt/sources/native_streams.yaml`,
  `tests/fixtures/gdelt/native/`.
- Execution path: A streaming filter over the manifest files, recording checksums and selected
  counts.
- Acceptance gates: Joins follow the documented keys. Coverage statistics name the missing
  intervals. The byte budget holds.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

#### gdelt-native-implementation-audit (optional)

Verify the gdelt native stream sampling handoff against its specification and the next consumer.

- Serves: `gdelt-elt` -- [GDELT ELT](../design/spec.md#gdelt-elt)
- Agent status: CLEAR
- Requires: `gdelt-selective-native-streams`
- Human prerequisites: `authorize-gdelt-collection`, `authorize-space-source-sampling`
- Dependencies: Group acceptance records and the
  [audit procedure](../guide/planning-workflow.md#implementation-audits).
- User-visible outcome: The group has reproducible acceptance evidence and owned follow-up work.
- Scope boundary: Verify this group's outputs, failure paths and downstream compatibility.
- Data and artifact paths: Group fixtures, the numbered audit record and the forward plan.
- Execution path: Replay a bounded interval with missing joins. Verify coverage counts, edition
  keys and the authorized byte budget.
- Acceptance gates: Reproduce the member gates, run the six audit checks and record each finding
  with evidence, severity and disposition. Fix blockers before handoff and run `make ci`.
- Documentation target: `current/gdelt-domain.md` listed in the [areas index](current.md#areas).

### Local extraction evaluation -- `ai-extraction`

#### local-llm-candidate-extraction (optional)

Local inference could propose candidate claims and translations from permitted text.

- Serves: `ai-extraction` -- [AI extraction](../design/spec.md#ai-extraction)
- Agent status: RUN NEEDED
- Requires: `space-elt-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The NVIDIA driver and Container Toolkit on the target host, and a model whose
  licence permits this use.
- User-visible outcome: An optional `gpu` profile serves a benchmarked model. Candidate claims
  enter the review queue with source spans.
- Scope boundary: Candidates and derived translations only. No tools, network, SQL, secrets, or
  writes for the inference service.
- Data and artifact paths: `deploy/inference/`, `src/kn/ai/`, `tests/ai/`,
  `$DATA_DIR/ai-eval/<run-id>/`.
- Execution path: Label the fixtures, benchmark candidate models within 16 GB VRAM, and evaluate
  precision, recall, and hallucinated evidence.
- Acceptance gates: Zero unsupported published claims on labeled fixtures. Ingestion passes with
  the service down. A model that misses the gate stays disabled, which is a valid negative result.
- Documentation target: A new `current/ai-extraction.md` page listed in the
  [areas index](current.md#areas).

#### ai-extraction-implementation-audit (optional)

Model-proposed candidates must stay candidates, so leakage into canonical facts or unrecorded
prompts would be costly to unwind.

- Serves: `ai-extraction` -- [AI extraction](../design/spec.md#ai-extraction)
- Agent status: RUN NEEDED
- Requires: `local-llm-candidate-extraction`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks. The rerun needs the `gpu`
  profile host that the extraction task uses.
- User-visible outcome: Model candidates are shown to stay in review. The audit record gives every
  check a result and every finding a disposition. The current-state page lists known limitations,
  and each scheduled finding is a plan task.
- Scope boundary: Focus: candidate claims that stay in review until accepted; the model and prompt
  version recorded with every candidate; licence limits on input text; reproducibility with fixed
  seeds; evaluation drift between model versions; `gpu` profile resource limits; translations kept
  as candidates. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `deploy/inference/`, `src/kn/ai/`, `tests/ai/`, `docs/impl/plan.md`, and
  the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks. Rerun
  extraction with the recorded model, prompt, and seed, and search canonical tables for a candidate
  that skipped review.
- Acceptance gates: No candidate reaches a canonical value without a review decision. A rerun with
  the same model, prompt, and seed reproduces the candidates. Every finding has a severity,
  evidence, and a disposition, no `blocker` is accepted, and every fix starts from a failing
  regression test. `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/ai-extraction.md` listed in the [areas index](current.md#areas).

### Book knowledge extensions -- `book-extensions`

#### book-obsidian-references (optional)

KN's evidence notes can name a book page, but the operator's book vault already holds the page's
recovered text, so a reader has no route from a KN note to the passage it cites.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Requires: `obsidian-export-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The `vault_file` and `vault_anchor` of each citation row in the package.
- User-visible outcome: A KN evidence note that cites a book names the PDF page and the book vault
  note and anchor as an explicit reference.
- Scope boundary: Explicit references only, never a wikilink into another vault; nothing for a
  book whose export audience excludes the reader.
- Data and artifact paths: `src/kn/books/`, the Obsidian export modules, `tests/books/`.
- Execution path: Export the fixture book's evidence notes under each rights case.
- Acceptance gates: Every cited span resolves to its vault reference; the vault link check treats
  them as explicit references; restricted books add none. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).

#### book-concept-identity-matching (optional)

Book concepts and typed terms that equal a KN concept or object are classified `needs_mapping`,
but nothing proposes the match, so the reviewer starts every one from a label.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Dependencies: The identity match engine, the reviewed vocabulary, and the
  [book sources audit](records/0081-book-sources-book-sources-implementation-audit.md).
- User-visible outcome: Each `needs_mapping` concept and typed term carries scored match
  candidates with their method, reviewable through `kn review`.
- Scope boundary: Candidates only; a label alone never merges, and a decision stays a KN review.
- Data and artifact paths: `src/kn/books/`, `src/kn/identity/matching/`, `tests/books/`.
- Execution path: Plant equal, near, and conflicting labels in a fixture KN vocabulary.
- Acceptance gates: Equal labels yield a top candidate, conflicting ones a review item, and no
  candidate is accepted without a decision. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).

#### book-claim-extraction (optional)

A book's statements stay as text spans; KN cannot yet propose claims from them for review.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: RUN NEEDED
- Requires: `ai-extraction-implementation-audit`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The local extraction service and its gate; a book whose rights permit
  extraction.
- User-visible outcome: Candidate claims from permitted book text cite their page and span,
  carry the evidence class `extracted_candidate`, and wait for review.
- Scope boundary: Permitted text only, never a span over a marker, never a published claim
  without review, and never a book-ocr review decision as a human verification.
- Data and artifact paths: `src/kn/books/`, the extraction modules, `tests/books/`.
- Execution path: Labeled fixture spans from the pinned fixture package, then a declared local run
  on a recovered book sample.
- Acceptance gates: Zero unsupported claims on the labeled fixtures; every candidate resolves to
  a page and span outside markers; precision and recall recorded. A model that cannot meet the
  gate is not enabled. `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).

#### book-extensions-implementation-audit (optional)

The extensions reach the Obsidian export, identity matching, and model extraction, where a book's
rights or its uncertainty could leak into shared output.

- Serves: `book-sources` -- [Book sources](../design/spec.md#book-sources)
- Agent status: CLEAR
- Requires: `book-obsidian-references`, `book-concept-identity-matching`,
  `book-claim-extraction`
- Human prerequisites: `authorize-space-source-sampling`
- Dependencies: The accepted records of the group.
- User-visible outcome: Every extension clause names its test and every finding its disposition.
- Scope boundary: Rights per audience, marker spans, and review boundaries. Fixes only.
- Data and artifact paths: `src/kn/books/`, `tests/books/`, and the task record.
- Execution path: Rerun the group's acceptance commands with restricted and permitted books.
- Acceptance gates: No restricted book content in any export, no accepted match or claim
  without a decision, and `make ci` passes.
- Documentation target: [Book sources](current/book-sources.md).
