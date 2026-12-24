# Space model implementation audit

## Work contract

```markdown
#### space-model-implementation-audit

Investigations and space sources both build on the space model and its time semantics.

- Serves: `space-elt` -- [Space ELT](../design/spec.md#space-elt)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group, including
  [record 0127](records/0127-evidence-model-evidence-origin-corroboration.md), and the
  [implementation audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Space sources and topic investigations consume a verified space model. The
  audit record gives every check a result and every finding a disposition.
- Scope boundary: Space contracts, the added tables and derived band field, contract location,
  selection at a valid time and origin-aware corroboration. Fixes only; new behavior becomes
  plan tasks.
- Data and artifact paths: `domains/space/`, `src/kn/domains/space/`, `src/kn/evidence/`,
  `tests/domains/space/`, `tests/evidence/`, `docs/impl/plan.md`, and the task record.
- Execution path: Rerun the group's acceptance commands, then work through the audit checks.
  Rebuild twice and query a scheduled tariff change at dates before and after it takes effect.
- Acceptance gates: Every group gate reproduces. Every finding has a severity, evidence, and a
  disposition, no `blocker` is accepted, and every fix starts from a failing regression test.
  `make ci` passes with the scheduled tasks in the plan.
- Documentation target: `current/space-domain.md` listed in the [areas index](current.md#areas).
```

The request also asks to run the audit, fix and improve the implementation, and then update the
documentation and the plan. The group's accepted records are
[0122](0122-space-model-space-domain-contracts.md) (space domain contracts),
[0123](0123-evidence-model-evidence-scheduled-supersession.md) (scheduled supersession) and
[0127](0127-evidence-model-evidence-origin-corroboration.md) (origin-aware corroboration).

## Failure cases

Record opened before any code change. Work started on 2026-12-24 from revision
`c01796a5` on branch `kn-23-space-model`, with a clean tree. Plan counts before editing are in the
handoff.

- Order and time: A scheduled change with two corrections must give the same claims in
  `claims_as_of` and `select` (SMA-03). A later `current` maturity assessment of one
  configuration is a new dated row, not a duplicate (SMA-02). A later forecast for one interval and
  an observation of it are separate rows (SMA-07).
- Recovery: Rewriting the same space rows adds nothing; a changed row under a stored key is
  refused, never silently dropped (SMA-04). Two development rebuilds give the same scheduled tariff
  selections.
- Bad input: A negative or zero frequency is refused. A known frequency range outside the reviewed
  IEEE bands stays `unknown` and does not take the stated designation (SMA-06). Edits to table
  specs that change enums, required flags, presence rules, indexes or policies fail a test until
  the committed contract is regenerated (SMA-01).
- Scale: Selection still walks only the claims of one subject; following every correction branch
  of a scheduled successor stays within that claim set.

## Implementation and decisions

Every fix began with a failing test on the unchanged sources (`red.xml`). Two findings guard
behavior that was already correct, so their tests were shown to fail on a mutated copy of the
tree instead (`contract-drift-red.xml`, `weather-index-red.xml`). No fix changed a contract: the
`kn.space.model` digest stays `985487da...` and `kn.core.evidence` stays `fea5bee2...`.

The development database first refused `kn db upgrade` with contract digest drift, as record
0123 announced for databases older than `revision_kind`; the first rebuild of the execution path
cleared it. The first `make ci` run failed 74 book tests because `.venv` still held book-ocr 1.0.0
and kn-ontology 0.1.0 while `uv.lock` pins 3.1.0 of both. `make bootstrap` synced the
environment to the committed lock; no lock or dependency changed.

### Findings

| ID | Severity | Evidence and affected consumer | Owner and disposition |
| --- | --- | --- | --- |
| SMA-01 | minor | The reviewed table specs could drift from the registered contract. On the starting tree, adding `mutated_reason` to `MISSING` and dropping `required` from `tariff_observation.market` left all 42 tests in `tests/domains/space` green, while `contract_document()` no longer matched the packaged contract. `binding_problems()` compares names, field IDs, logical types and policy modes only. Affects every space source that writes rows with the Python vocabularies, and dossier profiles. | Space model. Fixed: `test_the_committed_contract_and_profiles_regenerate_from_the_reviewed_specs` requires the committed contract, references and 13 match profiles to equal the emitter output. The same mutation now fails it (`contract-drift-red.xml`). `odcs.encoded` is public and shared by `profiles.write_profiles`, which gained `profile_name`. |
| SMA-02 | minor | `maturity_pair_problems` keyed on subject, configuration and basis, so a later `current` assessment after a failed replication was reported as a duplicate. The storage index `maturity_assessment_subject_basis_idx` includes `assessed_on`, and the design lets a failed replication supersede `current` (`red.xml`). Affects `investigation-satellite-io`. | Space model. Fixed: the policy takes its key from the storage index. `test_a_failed_replication_adds_a_later_current_row_and_keeps_the_peak`. |
| SMA-03 | minor | With two corrections of one scheduled claim, `select` followed only the earliest-recorded branch, while `claims_as_of` retired the predecessor at the earliest start of any branch. At mid-February `select` still evaluated the January value and gave a conflict; `claims_as_of` returned only the backdated correction (`red.xml` and a parity probe). The evidence page promised the same rules. Affects `investigation-starlink-decisions`, which selects at a decision-date valid time. | Evidence model. Fixed: `supersession._schedule_starts` walks every correction branch, and the earliest head start retires the predecessor. Unit `test_a_scheduled_change_with_two_corrections_starts_at_the_earliest_one`; integration `test_claims_as_of_and_select_agree_on_a_schedule_with_two_corrections` compares both readers at three valid times. |
| SMA-04 | minor | `kn.domains.space.store.write` returned 0 for a row whose key held other content, so a second reading silently vanished. The evidence and ledger writers refuse such a row (`red.xml`). Affects the model baseline and any loader that reuses the writer. | Space model. Fixed: a differing stored row fails the batch with `ValueError`. PostgreSQL compares every column, so geometry compares as geometry. `test_a_changed_row_under_a_stored_key_is_refused_not_dropped`, `test_a_stored_geometry_repeats_as_a_no_op_and_a_moved_point_is_refused`. |
| SMA-05 | minor | Every `kn db` command and rebuild logs SQLAlchemy's `Did not recognize type 'geometry'` warning and Alembic's `Couldn't determine database type` lines for the two space geometry columns (`rebuild-1.log`). Space is the first registered contract with geometry. Structural verification already compares geometry types and SRIDs (record 0017, DC-08), so no drift hides behind it. | Data contracts. Accepted: listed under known limitations of the space page; reopen when an operator job needs warning-free database output. |
| SMA-06 | minor | `ieee_band` placed negative or zero frequencies by the stated designation, and a known range whose center lies outside the reviewed bands took the designation: 130-174.8 GHz stated as `W` gave `W`. The design places a known range by its center (`red.xml`). Affects the dossier band-by-role matrix. | Space model. Fixed: bounds must be positive, and a known range always returns its center placement, `unknown` outside 3 MHz to 110 GHz. `test_band_placement_refuses_non_positive_frequencies`, `test_a_known_range_outside_the_reviewed_bands_stays_unknown`. |
| SMA-07 | minor | No test failed if the `space_weather_observation` key lost `kind` or `issue_time`. Record 0122's evidence for separate forecasts and observations was a field-set check. | Space model. Fixed (test): `test_a_forecast_and_an_observation_of_one_interval_stay_separate_rows`. With the index reduced to product, index and valid-from it fails (`weather-index-red.xml`). |

No finding is a `blocker`, and none needed a forward task.

## Specification conformance

Clauses of [Space ELT](../../design/spec.md#space-elt) that the model owns, and the
[selection at a valid time](../../design/spec.md#selection-at-a-valid-time) and
[update policy](../../design/spec.md#update-policy) clauses this group added. Source loading,
live samples, visibility computation and the archive rebuild belong to later `space-elt` tasks.

| Clause | Test or evidence |
| --- | --- |
| Planned and actual launches, cataloged and operational spacecraft, and declared and planned counts are never conflated | `test_contract.py`, `separate_field_problems`, PostgreSQL presence refusals in `test_space_model.py` |
| Tariffs keep recurring and one-time amounts, country, currency, customer class, tax basis and date separate | `tariff_observation` fields, `recurring_pair` refusal, `test_space_model.py` (SMA-04) |
| Unknown values display as unknown | Closed `MISSING` vocabulary with `stale_elements` and the page reasons; null never defaults to zero |
| Visibility geometry never becomes coverage | No coverage fields on visibility and weather tables (`test_visibility_and_weather_stay_apart_from_coverage`); derived lineage `space.visibility-geometry-v1` |
| Space weather forecasts keep their issue time and never overwrite observations | SMA-07 |
| Band matrix: one cell per assignment, derived `ieee_band` from center frequency with lineage | `test_policies.py` (SMA-06), lineage `space.ieee-band-v1` |
| Maturity: no commercial stage; current and historical peak separate; a failed replication lowers `current` only | `test_policies.py` (SMA-02); PostgreSQL refuses `commercial` |
| Selection at a valid time: every case of the specification table | `tests/evidence/test_valid_time.py`, `tests/integration/test_evidence_valid_time.py` (SMA-03); tariff probe below |
| Corroboration counts independent origins | `tests/evidence/test_origins.py`; origin cases of the probe below |

No behavior outside the boundary was found: no table stores propagated positions or orbit-derived
coverage, SATCOM import writes no canonical rows (`IMPORT_WRITES_CANONICAL` is false), and no
production caller passes a valid time or origin groups yet.

## Audit checks

1. **Implementation validation.** On the starting tree the space and evidence unit suites passed
   242 cases (`baseline-unit.xml`) and the nine integration files of records 0122, 0123 and 0127
   passed 42 (`baseline-integration.xml`). `make contract-check` gave digests `985487da...` for
   `kn.space.model` and `fea5bee2...` for `kn.core.evidence`, equal to records 0122 and 0123.
   `make seed-check` reconciled 1173 proposal rows, and `make model-baseline` passed. The tariff
   and origin gates reproduce in the rebuild probe below. The current-state pages matched the
   commands except for SMA-03; they now state the fixed rules and the new limits.
2. **Specification conformance.** See the table. Consumers: `space-source-celestrak-gp`,
   `dossier-profiles`, `starlink-subset-mapping`, `investigation-starlink-decisions` and
   `investigation-satellite-io` no longer require the audit; `space-elt-implementation-audit`
   keeps its other prerequisites. Investigation evidence review still owns persistence of
   origin-group decisions.
3. **Design scope.** These decisions would be expensive to change later.
   - Canonical field IDs are `space.<table>.<column>` beside SATCOM's `space.satcom.*` in one
     schema, and object rows key on `kn_id`, not the design page's `entity_id`.
   - Space contracts are package resources with byte-identical reviewed copies, now enforced
     against the emitters (SMA-01).
   - Observation keys are free-text IDs. Loaders must derive them deterministically, or a rerun
     adds rows instead of repeating them.
   - Each observation row has one `missing_reason`, so a reading with one known and one unknown
     amount cannot give the unknown its own reason. Per-field reasons would be additive columns.
   - `revision_kind` is nullable and omitted from claim keys when null, so earlier keys hold.
   - Origins live on `Context` in memory; their journal belongs to investigation evidence review.
   - `select` takes cross-subject retirements as plain keys, retired at every valid time; the
     evidence page now tells valid-time callers to pass only keys retired by then.

   New sources, a D-band column or a later visibility method fit by extension: a vocabulary or
   table-spec change regenerates the contract, and new rows keep their method version.
4. **Corner cases.** Covered: branched corrections (SMA-03), a dated reassessment (SMA-02), a
   later forecast for one interval (SMA-07), a changed or moved row under a stored key (SMA-04),
   non-positive and out-of-band frequencies (SMA-06), arrival order and knowledge time before a
   successor (`test_valid_time.py`), an empty origin group and an unknown claim key
   (`test_origins.py`), and two rebuilds with identical selections. Naive timestamps are refused
   by `kn.review.model.utc`. Supersession cycles cannot occur because a claim key hashes its
   predecessor's key. Concurrent writers meet `ON CONFLICT`, and the content check then refuses
   a differing row.
5. **Best practices.** Production code passes `mypy`, Ruff and the complexity gate. No dependency
   was added. Tests are deterministic and network-free apart from the PostgreSQL suites. Code and
   documents are ASCII.
6. **Debt.** No `TODO`, `FIXME`, `noqa`, `print` or skipped test in the group's modules. The policy
   helpers and `SATCOM_MAPPINGS` have no production caller yet; they are the declared extension
   points for the space source tasks. `src/kn/evidence/ranking.py` has 260 lines, close to the
   soft limit, with no clear seam to split.

## Acceptance evidence

Status: accepted on 2026-12-24. Every gate passed. No blocker remains.

Evidence is under `$DATA_DIR/space/0128-audit/`: `baseline-unit.xml`, `baseline-integration.xml`,
`member-gates.log`, the failing reports `red.xml`, `contract-drift-red.xml` and
`weather-index-red.xml`, `rebuild-1.log`, `rebuild-2.log`, `rebuild-final-a.log`,
`rebuild-final-b.log`, the probe `tariff_probe.py` with its outputs `tariff-after-rebuild-1.json`,
`tariff-after-rebuild-2.json`, `probe-final-a.json` and `probe-final-b.json`, `bootstrap.log`,
`member-gates-final.log`, `integration-green.xml` and `ci.log`.

### Scheduled tariff change across rebuilds

The probe writes the specification's tariff case into the rebuilt development evidence schema:
50 EUR valid from January and a `scheduled` 60 EUR valid from March, recorded in February, then a
`correction` that moves the March price to April. It reads the claims back from storage, asks
`claims_as_of` and `select` at each valid time and rolls back.

| Valid time | Scheduled change | With the April correction |
| --- | --- | --- |
| Mid-February | 50 (`2fd4956e...`) | 50 |
| Mid-March | 60 (`572e03d7...`) | 50 |
| Mid-April | 60 | 60 (`33b68788...`) |
| Mid-March, known in January | 50 | 50 |

Both readers agree in every cell. Two syndicated copies of one report stay `unreviewed`, and an
independent operator report makes them `corroborated`. After each of the last two rebuilds the
probe output is byte-identical (`probe-final-a.json`, `probe-final-b.json`), as were the first two
tariff runs.

| Gate | Evidence |
| --- | --- |
| Every group gate reproduces | Audit check 1 and the probe above |
| Every finding has severity, evidence and disposition; no accepted `blocker` | Findings table |
| Every fix starts from a failing regression test | `red.xml`, `contract-drift-red.xml`, `weather-index-red.xml` |
| `make ci` with the scheduled tasks in the plan | No task was scheduled; see the verification commands |

### Verification commands

From the checkout, load `scripts/shared/common.sh` and run `kn_load_env`; for the PostgreSQL
suites also run `kn_db_test_env`.

- `make db-up`, then `KN_ENVIRONMENT=development make db-rebuild` four times and `make db-verify`:
  verified each time.
- `make contract-check`, `make seed-check`, `make model-baseline`: passed.
- `uv run pytest tests/domains/space tests/evidence`: 247 passed, 5 of them new.
- The nine integration files of the baseline plus `tests/integration/test_model_baseline.py` with
  `-n 4`: 47 passed, 4 of them new (`integration-green.xml`).
- `.venv/bin/python $DATA_DIR/space/0128-audit/tariff_probe.py` with `PROBE_DATABASE_URL` and
  `PROBE_PASSWORD_FILE` naming the development superuser: identical output after two rebuilds.
- `make ci`: passed every check and 2,665 lightweight tests (`ci.log`), 2,660 at record 0127.

## Task review

Group audits are reviews themselves, so the [task review](../../guide/task-review.md) does not
apply.

## Handoff

Before: 164 tasks, agent 142, human 22, agent tasks with human prerequisites 85. Statuses:
BLOCKED BY HUMAN 9, CLEAR 127, HUMAN-GATED 13, RUN NEEDED 15. Stages: DELIVERY 154, MODEL 10.
Priority agent task `space-model-implementation-audit`. Priority human task
`provide-supply-source-access`.

After: 163 tasks, agent 141, human 22, agent tasks with human prerequisites 85. Statuses:
BLOCKED BY HUMAN 9, CLEAR 126, HUMAN-GATED 13, RUN NEEDED 15. Stages: DELIVERY 153, MODEL 10.
Priority agent task `digest-display-policy`. Priority human task
`provide-supply-source-access`.

The audit and its `space-model` group heading left the plan. Six tasks dropped it from
`Requires`: `space-source-celestrak-gp`, `space-elt-implementation-audit`, `dossier-profiles`,
`starlink-subset-mapping`, `investigation-starlink-decisions` and `investigation-satellite-io`.
`dossier-profiles` now names the audited space page under `Dependencies`. No human prerequisite
changed. `space-elt` stays `planned` because no source loads yet; its registry row now links the
[space domain page](../current/space-domain.md). `evidence-model` stays `planned`. The local
database started for this audit was stopped with `make db-down`; its volume is kept. No commit or
push was made.
