# Counterpart acceptance implementation audit

## Work contract

```markdown
#### counterpart-acceptance-implementation-audit

Verify the owner instance exchange and calibration handoff against its specification and the next consumer.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: RUN NEEDED
- Dependencies: Group acceptance records, the
  [category and tag import](records/0119-inventree-exchange-inventree-category-tag-import.md), the
  [write acceptance](records/0118-inventree-exchange-vl-itree-write-acceptance.md), the
  [calibration record](records/0117-object-identity-identity-match-calibration.md), and the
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
```

The request also asks to run the audit, fix and improve the implementation, and then update the
documentation and the plan. The group's accepted records are 0114 (read acceptance), 0115 and
0116 (write approval and the local grant), 0117 (calibration), 0118 (write acceptance) and 0119
(category and tag import).

## Implementation and decisions

Work started on 2026-12-19. Plan counts before editing are in the handoff.

Every fixed defect began with a failing test on the unchanged sources. The failing reports are
`journal-samples-red.xml` and `crosswalks-red.xml` in the evidence directory. Live operations
stayed within their authorization: the read import of the enabled `vl-itree` profile, a dry-run
plan, and reads of the token's roles. No plan was applied.

### Findings

| ID | Severity | Evidence and affected consumer | Owner and disposition |
| --- | --- | --- | --- |
| CAA-01 | major | `samples_from_state` gave every record all authoritative identifiers of its object. Identifier events name the object, and a record linked by `scored_match` can register its own keys there, so a scored link became a proven positive pair: ground truth from the decision under measurement. No test covered the journal path (`journal-samples-red.xml`). Affects any later `kn identity calibrate` with a populated journal and the release checklist. | Object identity. Fixed: an object that holds or ever held a `scored_match` link gives none of its records an identifier (`samples.py`). `tests/identity/test_calibration_journal.py`, two cases. |
| CAA-02 | minor | Masking leaves InvenTree listing samples nothing to score for manufacturer parts, offers, variants and documents: their only attributes are their natural keys. On the fixture listing, 19 of 23 samples kept no attribute; organizations kept `organization.name` (`mask-probe.txt`). Their keys are scoped to company records of one instance, so positives come only from duplicates inside it. The reopening condition did not say so. | Object identity. Accepted: listed under known limits of object identity; the closed-research section now requires scorable attributes after masking and lists both dead directions. Reopens when a source supplies identity attributes beyond those keys. |
| CAA-03 | minor | Two crosswalk rows for one category loaded, and `assignments` wrote two concept mappings with one ID (`crosswalks-red.xml`). | InvenTree exchange. Fixed: the crosswalk file allows one row per instance and path string and is refused with `E_CONTRACT`. `test_two_rows_for_one_category_are_refused_when_the_file_loads`. |
| CAA-04 | minor | A crosswalk could target a concept of a `native` scheme, such as another category of the instance, and its parts were tagged `reviewed analyst crosswalk` without any KN classification. The specification maps categories to a KN classification scheme (`crosswalks-red.xml`). | InvenTree exchange. Fixed: the target must be a stored concept of a scheme whose origin is not `native`. `test_a_crosswalk_to_a_native_concept_is_refused`; `test_a_crosswalk_to_a_kn_concept_maps_its_category` keeps the accepted case. |
| CAA-05 | minor | A reviewed row whose path the instance no longer lists, after a rename or move, classified nothing and its earlier mapping was deleted without a trace (`crosswalks-red.xml`). | InvenTree exchange. Fixed: the import logs a warning that names the path. `test_a_crosswalk_whose_category_is_not_listed_is_reported`. |
| CAA-06 | minor | A crosswalk classifies the parts filed directly in its category, not those in subcategories. The current-state page did not say which. | InvenTree exchange. Accepted: a reviewed row should classify only parts its reviewer saw. The page states the rule; reopen when an owner asks for inheritance. |
| CAA-07 | minor | `vl-itree` held no records, so the read import, the approved write (0 objects, 0 receipts) and the calibration are vacuous on the owner's instance. Receipts, read-back, bindings and identity matches ran only on the test stack, on the same release with the same code. | InvenTree exchange. Accepted: listed under known limits. The first plan with objects is the first real write; apply verifies each read-back itself. The registry row is `shipped` on this evidence. |
| CAA-08 | minor | `pairs.py` used an unexplained window literal `5`, and `fit.py` repeated the `SCORE_ID` constant of `measure.py`. | Object identity. Fixed without a behavior change: `UNBLOCKED_NEIGHBOURS = 4` with its reason, the same four neighbours; `fit.py` imports `SCORE_ID`. |

No finding is a `blocker`.

### Reconciliation with the owner's approval

| Approved in record 0115 | Found on 2026-12-19 |
| --- | --- |
| Write approval `approve-inventree-write-exchange-0115`, bidirectional | Instance profile `exchange` block; `kn source validate`: `enabled`, `valid` |
| Export profile `vl-itree`, `create_parts: true`, `create_categories: false` | `interchange/inventree/exports/vl-itree.yaml`; plan `export_profile: vl-itree` |
| Field ownership: adapter defaults | `field_ownership: []` |
| View `part_category`, `part`, `purchase_order`; add and change on `part` and `purchase_order`; staff; never superuser; no delete | `GET /api/user/me/roles/`: `part` and `purchase_order` view, add, change; `part_category` view; `is_staff` true; `is_superuser` false (`vl-itree-roles.json`); token file mode 600 |
| Approved first plan `c726b913...` | Two new dry runs gave the same ID; the stored plan's digest `080b6f5f...` equals record 0118's |
| Apply receipts | 0 receipts; ledger 81 lines, digest `7fc59c3b...`, unchanged since record 0114 |
| Read import within 500 requests | New import `3590b164-152f-4022-a66a-29309e02e04b`: `success`, 12 requests, 0 claims; rerun `not_modified`; replay 0 requests, `skipped`. Unmapped fields fell from 50 to 41 because category and tag names are read since record 0119; the native category and tag schemes of `vl-itree` exist |

### Calibration recompute

`kn identity calibrate --run-id 0120-audit-calibration` read 0 records. Every class is
`review_only` with `held_out_positive_pairs_below_200`. The report equals record 0117's apart from
its run ID. All seven profiles stay `calibrated: false`. The decision stands. After CAA-01 a
journal sample can no longer prove itself through a scored link.

## Specification conformance

Clauses of [InvenTree exchange](../../design/spec.md#inventree-exchange) and
[Object identity](../../design/spec.md#object-identity) that this group added or closed.

| Clause | Test or evidence |
| --- | --- |
| Part categories map to a KN classification scheme through analyst crosswalks | `test_native.py`, `test_crosswalks.py` (CAA-03 to CAA-05), `tests/integration/test_inventree_categories.py` |
| Tags map to tag concepts | `tests/integration/test_inventree_categories.py`; live `test_live_import.py` |
| Evaluation: `vl-itree` read and approved write exchange | Records 0114 and 0118; reconciliation above; CAA-07 |
| Calibration from held-out pairs proven by authoritative identifiers, masked | `test_calibration.py`, `test_calibration_journal.py` (CAA-01) |
| A class that misses the gate stays review-only | `test_fewer_than_200_held_out_positives_stay_review_only`; recompute above |
| Least-privilege write account | `test_access.py`, `tests/scripts/test_inventree_grant_shell.py`; live roles above |

No behavior outside the boundary was found: the grant refuses KN stacks and remote URLs, no
crosswalk is inferred, and calibration never rewrites a profile.

## Audit checks

1. **Implementation validation.** On the starting tree, the group's unit suites passed 738 cases
   with 25 live-only skips (`baseline.xml`) and the six integration files 39 cases
   (`baseline-integration.xml`). `make test-inventree` passed 25 (`live.log`). The live gates of
   records 0114 to 0119 reproduce as the reconciliation shows. The current-state pages matched
   the commands; they now state the crosswalk rules, the journal ground-truth rule and the new
   limits.
2. **Specification conformance.** See the table. Consumers: `approve-release` no longer needs the
   audit and cites this record; `inventree-change-feed` (optional) starts from the accepted read
   import; object-identity calibration reopens under the corrected condition.
3. **Design scope.** These decisions would be expensive to change later.
   - Native concept codes are InvenTree primary keys and namespace codes come from the instance
     ID. Counterpart IDs cannot hold underscores, so replacing hyphens cannot collide.
   - Crosswalks key on the category path string, so a rename needs a new reviewed row (CAA-05
     makes that visible).
   - Journal ground truth is per object; an exact per-record attribution would need a record on
     identifier events, a journal contract change.
   - The write grant runs Django code in the server container and stays local-only.

   A second instance adds a profile, its own native schemes and its own crosswalk rows.
4. **Corner cases.** Duplicate and native-target crosswalks, an unlisted path, a scored link in
   the journal, an empty owner catalogue (read, write and calibration), a rerun that is
   `not_modified` and an applied replay that is `skipped`. Hostile keys cannot reach the native
   schemes: page items need an integer `pk`, and a code that fails the native pattern is skipped.
5. **Best practices.** Production code passes `mypy`. No dependency was added. The token never
   left its file; the role read printed only role names. Tests are deterministic and network-free
   apart from the live suite. Code and documents are ASCII.
6. **Debt.** No `TODO`, `FIXME`, `noqa`, `type: ignore` or `print` in the group's modules. CAA-08
   removed a literal and a repeated constant. The serial integration baseline flagged four
   matching tests from record 0106 over 10 seconds without the heavy marker. The parallel rerun
   with `-n 4` flagged none, so the marker stays as it is.

## Acceptance evidence

Status: accepted on 2026-12-19. Every gate passed. No blocker remains.

Evidence is under `$DATA_DIR/exchange/0120-audit/`: `baseline.xml`, `baseline-integration.xml`,
the failing reports `journal-samples-red.xml` and `crosswalks-red.xml`, `vl-itree-live.log`,
`vl-itree-roles.json`, `vl-itree-import.log`, `mask-probe.txt`, `live.log`,
`integration-green.xml` and `ci.log`. The calibration report is
`$DATA_DIR/identity-eval/0120-audit-calibration/report.json`.

| Gate | Evidence |
| --- | --- |
| Reproduce the member gates | Reconciliation and calibration recompute above; unit, integration and live suites |
| Six audit checks with findings, severity and disposition | Findings table and audit checks |
| Fixes start from a failing regression | The two red reports |
| `make ci` | See the verification commands |

### Verification commands

From the checkout, load `scripts/shared/common.sh` and run `kn_load_env`. For PostgreSQL, also run
`kn_db_test_env`. Plan and import commands also need `KN_DATABASE_URL` and
`KN_DATABASE_PASSWORD_FILE`.

- `make inventree-check INSTANCE=vl-itree`: InvenTree 1.7.6 (API 570), write-capable.
- `uv run kn source validate interchange/inventree/instances/vl-itree.yaml`: `enabled`, `valid`.
- `uv run kn inventree probe --instance vl-itree`: `matched`, digest `ca276b5d...`.
- `uv run kn inventree plan --instance vl-itree`, twice: `c726b913...`, 0 objects, estimate 2.
- `uv run kn source run interchange/inventree/instances/vl-itree.yaml`, twice: `success` with 12
  requests, then `not_modified`.
- `uv run kn source replay interchange/inventree/instances/vl-itree.yaml --archive-run-id
  3590b164-152f-4022-a66a-29309e02e04b`: `skipped`, 0 requests.
- `uv run kn identity calibrate --run-id 0120-audit-calibration`: 0 records, all `review_only`.
- `uv run pytest tests/identity tests/interchange/inventree/test_crosswalks.py
  tests/interchange/inventree/test_native.py`: passed, 6 of them new.
- `make lint-md`, `make plan-status`, `git diff --check`: passed.
- The six integration files of the baseline with `-n 4`: 39 passed (`integration-green.xml`).
- `make test-inventree`: 25 passed (`live.log`).
- `make ci`: passed every check and 2,545 lightweight tests (`ci.log`), 2,539 at record 0119.

## Handoff

Before: 129 tasks, agent 108, human 21, agent tasks with human prerequisites 75. Statuses:
BLOCKED BY HUMAN 9, CLEAR 97, HUMAN-GATED 12, RUN NEEDED 11. Stages: DELIVERY 122, MODEL 7.
Priority agent task `counterpart-acceptance-implementation-audit`. Priority human task
`provide-supply-source-access`.

After: 128 tasks, agent 107, human 21, agent tasks with human prerequisites 75. Statuses:
BLOCKED BY HUMAN 9, CLEAR 97, HUMAN-GATED 12, RUN NEEDED 10. Stages: DELIVERY 121, MODEL 7.
Priority agent task `space-domain-contracts`. Priority human task
`provide-supply-source-access`.

The audit and its group heading left the plan. `approve-release` and `inventree-change-feed` no
longer require it. `inventree-exchange` is `shipped` and links its current-state page; only
optional work serves it. `object-identity` stays `planned` because no class is calibrated. No
commit or push was made.
