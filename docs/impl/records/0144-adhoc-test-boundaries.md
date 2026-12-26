# Development and acceptance checks

Status: accepted.

## Work contract

The owner approved focused task checks in KN and agent-py, broad group audits, earlier escalation
for data risks and a separate release check of the actual InvenTree installation. Development uses
the pinned disposable service. Preserve data integrity ahead of test cost.

## Failure cases

- Prose or presentation edits start a database. An unchanged regression for a production edit never runs.
- A deleted, renamed, skipped or accidentally heavy boundary test gives false assurance. A shared
  change has no mapping and silently passes.
- A task count forces an unrelated full run. A pass is reused for different test inputs.
- Transactional cases share mutated seed rows, archives or identity journals.
- A retry duplicates claims, a rollback leaks rows, a reviewed change picks the wrong owner, replay
  loses history, or a public export reveals private evidence.

## Implementation and decisions

The task gate in both projects reads the Git diff including untracked files, resolves actual fixture
markers during collection and selects unchanged boundary tests from a path map. Uncertain impact
widens to group checks. Prose alone gets document checks. The complete service-free gate remains
required for merge. A pass now covers its inputs without a task counter. It is local run evidence under
`$DATA_DIR/cache/`, not a file of the repository. A YAML template in the
documentation changes the digest.

KN keeps the broad group suite during adoption. The worker template gets reviewed seeds once.
Identity, late-claim and package cases that only needed setup now use the existing rollback
transaction. Independent commits, schema changes and clean recovery retain their separate checks.

## Observed defect

The new history had 13 claims before a rebuild and 12 afterward. The package planner skipped every
field of a merged part, including the historical MPN. A live import still skips inactive objects. A
rebuild now restores only fields with a recorded delivery position, without linking the inactive ID
again. The history checks both the original MPN and the absence of a new delivery for that ID. It
explicitly refreshes the facts after the reviewed merge before comparing them with the rebuilt
projection.

## Verification

- Initial checks in both projects exposed the fixed task list and the periodic counter. A digest
  regression caught the pass file including itself. Changing a template invalidates reuse.
- A metadata-only selection ran two unit tests without PostgreSQL. An identity store selection ran
  407 unit cases and the rollback and concurrent writer cases. All passed.
- The seeded worker matched row counts and content digests of a clean rebuild. The real history
  passed with 13 claims after each rebuild.
- Five planted faults in an isolated copy each failed the intended assertion. They reported a
  duplicate as a new delivery, committed before interruption, ignored a redirect, permitted a
  private price and omitted the history of an inactive ID. The copy was removed. The failures are
  under `$DATA_DIR/quality/test-boundaries/mutations.log`.
- `make test-inventree` passed 25 cases on the pinned test stack. Production verification waits
  until after the plan and before release.
- Template `make ci-full ci-task` passed with 159 unit tests and no configured service. Its task
  check reused the content pass.
- Template `make ci-release ci-task` passed. The starter has no configured service, heavy check or
  adapter. A focused CLI edit selected three unit tests. In both repositories, a required case
  missing alongside passing cases made pytest exit with code 1.
- KN `make ci-local` passed 3,214 service-free tests, 338 ordinary database cases, the isolated
  clean history and SKOS validation. The selector resolved all 18 domain mappings. The test and
  group logs are under `$DATA_DIR/quality/test-boundaries/`.
- `make test-heavy TESTS="tests/integration/test_identity_write_scale.py
  tests/integration/test_identity_reference_check.py -rP"` passed both scale cases on the seeded
  template. The full KN release run and production checks were outside this development request.
  Existing SQLAlchemy warnings about PostGIS geometry reflection remain.
- KN `make ci-task` reused the group pass and checked the final static rules. No change to either
  plan in this request. KN remains at 165 tasks and the template at two.

This is a direct owner request outside the plan. No planned task was added or removed, and the
plan-task review requirement does not apply.
