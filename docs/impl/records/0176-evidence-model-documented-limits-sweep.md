# Documented limits sweep

## Work contract

Direct request of the project owner: handle all old limitations and fix wrong documentation. It ran this
plan task:

```markdown
#### documented-limits-sweep

The current-state pages list problems that no task owns, so each one waits for a person to read it and
remember it.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Discovered in: [Record 0175](records/0175-adhoc-scope-control-and-exchange-scope.md), D-5
- Dependencies: Observed: the pages list 131 known limits. 15 name an open task, 37 only say when to
  reopen the question, and 79 say neither. Some are intended boundaries. Others read like defects: a
  fragment whose parent was split loses its owner, a late version claims no field that newer versions
  left out, an owner edit in InvenTree metadata stays unseen until KN's own value changes, and a
  record that moves between pages during a listing stops the batch.
- User-visible outcome: Every known problem is fixed or has a task, and a page lists only true boundaries.
- Scope boundary: The limits in `docs/impl/current/` and the boundaries in `docs/impl/current.md`. Small
  defects are fixed here. Larger ones get bugfix tasks of at most medium size, collected by capability
  and root cause, in this group before its audit or in the open group that owns the outcome.
- Data and artifact paths: `docs/impl/current/`, `docs/impl/plan.md`, the code of each small fix,
  `src/kn/quality/`, `tests/quality/`.
- Execution path: Check each limit against the current code, because some no longer hold. Then give it
  one result: outdated and removed, fixed, planned, or a boundary that the specification states and the
  product refuses or reports. Finish with a check in `make lint-spec-plan` that refuses a limit without
  a task outside a section for boundaries, and add it to the project template.
- Acceptance gates: The record lists every limit with its result and evidence. Each fix starts from a
  failing regression test. Each boundary links its specification section and the test of its refusal
  or report. The new check fails on a planted limit without a task and passes on all pages.
  `make ci` passes.
- Documentation target: [Current-state areas](current.md#areas).
```

The same request adds a workflow rule: a decision that needs a person is asked at once, with the option
to create a human task. It holds here and in the project template.

## Failure cases

- Order and time: two decisions about one claim in every order, recorded together, and with a later
  revocation: `test_the_latest_decision_about_a_claim_wins_across_items_in_every_order`,
  `test_decisions_recorded_together_keep_the_rejection`.
- Recovery: a retry of a recorded reversal is not asked again
  (`test_a_rejected_claim_returns_only_by_a_decision_that_names_the_rejection`). A refused reversal
  leaves the journal and the tables unchanged (the same test).
- Bad input: impossible dates (`tests/test_partial_dates.py`), a changed `import.json`
  (`test_a_changed_stored_result_is_refused_with_its_file`), a named decision that opposes nothing.
- Scale: does not apply. Scale limits went to `performance-gate`.

## Implementation and decisions

Every limit was read and got one result. The numbers follow the order of the pages before this
change. Of 131 limits in lists, 7 are fixed or were outdated, 51 have an open task and 73 are
boundaries. The pages now keep limitations with a task apart from `Boundaries`, and
`known_limits.py` in `make lint-spec-plan` refuses a limitation without an open task. The project
template has the same check.

Decisions of the owner, asked during the work:

- D-1, a claim that is rejected in one review item and accepted in another: the second decision is
  refused with the first one and its effect. When the person repeats it knowing that, the latest
  decision wins. The specification and the
  [verification design](../../design/human-verification.md) hold the rule. It works in both
  directions.
- D-2, a late version claims the fields that no newer version states or empties. The specification holds
  the rule, and `late-version-claims` implements it.
- D-3, record keys and archive IDs stay visible to a restricted lineage audience.
- An answer can rest on a mistake. When significant evidence speaks against it, an agent asks once more
  with the details and the effect on the product. This is now a rule in the
  [planning workflow](../../guide/planning-workflow.md#ask-for-a-decision) of both repositories.

The evidence of a boundary is the refusal, the report or the specification rule. A plain fact, a
cost or a property of the environment has no refusal to test, and the table says so. The original
gate asked for a specification section and a test for each boundary;
`documented-limits-implementation-audit` tries to get a wrong result from each one.

| Limit | Page | Result and evidence |
| --- | --- | --- |
| L-1 | book-sources | Boundary. Refused as `package_location` (`test_package_files.py`) |
| L-2 | book-sources | Fixed: a changed file is refused with `stored_result`. `test_a_changed_stored_result_is_refused_with_its_file` |
| L-3 | book-sources | Boundary. Refused as `package_projection` (`runner.py`); no earlier format is read |
| L-4 | book-sources | Boundary. Fact of a rebuild, promised for every source |
| L-5 | book-sources | Boundary. Measured cost |
| L-6 | book-sources | Boundary. Refused as `duplicate_proposal` (`test_package_hazards.py`) |
| L-7 | book-sources | Boundary. Measured cost |
| L-8 | book-sources | Task `obsidian-export-core` and `space-analytics-marts` |
| L-9 | book-sources | Boundary. Withheld and counted (`test_export_rights.py`) |
| L-10 | book-sources | Boundary. Fact: the package keeps the file |
| L-11 | book-sources | Boundary. Fact |
| L-12 | data-interchange | Boundary. Drift fails `test_catalog.py` |
| L-13 | data-interchange | Boundary. Subject rules of the contract (`records.py`) |
| L-14 | data-interchange | Boundary. Specification, Data interchange |
| L-15 | data-interchange | Boundary. Specification, Data interchange |
| L-16 | data-interchange | Task `instance-exchange-removal` |
| L-17 | data-interchange | Boundary. Conflict is reported (`test_interchange_key_independence.py`) |
| L-18 | data-interchange | Task `instance-exchange-removal` |
| L-19 | data-interchange | Task `natural-key-export` |
| L-20 | data-interchange | Task `instance-exchange-removal` |
| L-21 | data-interchange | Task `identity-change-effects` |
| L-22 | data-interchange | Task `public-identifier-spellings` |
| L-23 | data-interchange | Task `natural-key-export` |
| L-24 | data-interchange | Task `instance-exchange-removal` |
| L-25 | data-interchange | Boundary. Fact |
| L-26 | data-interchange | Task `late-version-claims` |
| L-27 | data-interchange | Boundary. Reported as breaking (`test_evolution_contract.py`) |
| L-28 | data-interchange | Task `instance-exchange-removal` |
| L-29 | data-interchange | Boundary. Fact |
| L-30 | data-interchange | Outdated: `export/apply.py`, `http.py` and `place.py` write through the session |
| L-31 | data-interchange | Boundary. Fact: the journal is the record, a rebuild fills the tables |
| L-32 | evidence-model | Boundary. Specification, no cross-contract keys; orphans are refused (`test_review_queue.py`) |
| L-33 | evidence-model | Outdated: `check_match` refuses a review without its observation and profile, and no earlier journal exists |
| L-34 | evidence-model | Task `performance-gate` |
| L-35 | evidence-model | Task `database-role-separation` |
| L-36 | evidence-model | Boundary. Fact |
| L-37 | evidence-model | Boundary. Fact: no policy gives no canonical fact |
| L-38 | evidence-model | Task `identity-change-effects` |
| L-39 | evidence-model | Task `investigation-evidence-review` |
| L-40 | evidence-model | Boundary. Content is the same in every order; only the explanation differs |
| L-41 | evidence-model | Fixed: canonical equivalence and tag case agree. `test_spellings_of_one_text_agree_and_different_texts_do_not` |
| L-42 | evidence-model | Fixed by the owner's rule (D-1). `test_a_rejected_claim_returns_only_by_a_decision_that_names_the_rejection` |
| L-43 | evidence-model | Task `performance-gate` |
| L-44 | ingestion-engine | Task `source-auth-profiles` and three more` |
| L-45 | ingestion-engine | Boundary. Refused in `engine/profile.py` |
| L-46 | ingestion-engine | Boundary. Bound through the configuration digest and counted by the run |
| L-47 | ingestion-engine | Boundary. Reported: the run ends `partial` |
| L-48 | ingestion-engine | Boundary. Refused by the mapping |
| L-49 | ingestion-engine | Task `engine-identity-decisions` |
| L-50 | ingestion-engine | Task `retired-record-loads` |
| L-51 | ingestion-engine | Task `performance-gate` |
| L-52 | ingestion-engine | Boundary. Refused before the load; the next run repeats it |
| L-53 | ingestion-engine | Task `microelectronics-source-cordis` |
| L-54 | inventree-exchange | Task `inventree-rejected-matches` |
| L-55 | inventree-exchange | Task `inventree-read-corrections` |
| L-56 | inventree-exchange | Boundary. `make test-inventree` checks the list |
| L-57 | inventree-exchange | Boundary. Refused without approval (`test_write_export.py`) |
| L-58 | inventree-exchange | Outdated: the code that moved stacks of the old host name is removed. `test_a_stack_with_another_site_url_is_refused_and_kept` |
| L-59 | inventree-exchange | Boundary. Specification: a record that stops appearing keeps its claims, and they age |
| L-60 | inventree-exchange | Boundary. Fact; `supply-row-writer` covers the tables |
| L-61 | inventree-exchange | Task `inventree-read-corrections` |
| L-62 | inventree-exchange | Boundary. Private archive, never mapped or exported |
| L-63 | inventree-exchange | Boundary. `test_a_delete_and_a_create_between_pages_never_lose_a_bound_object` |
| L-64 | inventree-exchange | Boundary. Test stack only |
| L-65 | inventree-exchange | Boundary. `approve-release` runs the check |
| L-66 | inventree-exchange | Task `inventree-read-corrections` |
| L-67 | inventree-exchange | Boundary. `test_plan_objects.py` |
| L-68 | inventree-exchange | Boundary. `test_native.py`, `test_crosswalks.py` |
| L-69 | inventree-exchange | Boundary. `test_import_reading.py` |
| L-70 | inventree-exchange | Boundary. `test_access.py`; the contract has no such class |
| L-71 | inventree-exchange | Boundary. Specification, InvenTree exchange |
| L-72 | inventree-exchange | Boundary. Fact of the counterpart |
| L-73 | inventree-exchange | Boundary. Fact of the schema snapshot |
| L-74 | inventree-exchange | Boundary. Reported with its code (`test_capture.py`) |
| L-75 | inventree-exchange | Boundary. Environment |
| L-76 | inventree-exchange | Boundary. `test_only_allowlisted_resources_are_requested` |
| L-77 | inventree-exchange | Boundary. Reported as skipped |
| L-78 | inventree-exchange | Boundary. Environment |
| L-79 | inventree-exchange | Boundary. Environment |
| L-80 | inventree-exchange | Boundary. Fact; each write is read back |
| L-81 | object-identity | Boundary. Fact of a test helper |
| L-82 | object-identity | Task `performance-gate` |
| L-83 | object-identity | Task `retired-record-loads` |
| L-84 | object-identity | Task `manufacturer-name-resolution` |
| L-85 | object-identity | Boundary. Fact; receipts stay with the journal |
| L-86 | object-identity | Task `late-version-claims` |
| L-87 | object-identity | Boundary. Specification: order by version, then by time |
| L-88 | object-identity | Task `performance-gate` |
| L-89 | object-identity | Boundary. Owner decision (D-3), now in the specification |
| L-90 | object-identity | Task `identity-change-effects` |
| L-91 | object-identity | Boundary. Specification: a merge needs a review |
| L-92 | object-identity | Task `engine-identity-decisions` |
| L-93 | object-identity | Task `retired-record-loads` |
| L-94 | object-identity | Task `identity-change-effects` |
| L-95 | object-identity | Boundary. Reported: review only without calibration |
| L-96 | object-identity | Boundary. Fact of the data |
| L-97 | ontology-taxonomy | Task `review-ukrainian-terminology` |
| L-98 | ontology-taxonomy | Boundary. The schema holds one parent |
| L-99 | ontology-taxonomy | Boundary. SKOS allows it |
| L-100 | ontology-taxonomy | Task `official-publication-drift-check` |
| L-101 | part-supply-model | Task `supply-row-writer` |
| L-102 | part-supply-model | Task `provide-supply-source-access` and three crawler tasks `supply-crawler-st` |
| L-103 | part-supply-model | Task `supply-crawler-nexar` |
| L-104 | part-supply-model | Task `supply-crawler-mouser` |
| L-105 | part-supply-model | Task `supply-row-writer` |
| L-106 | part-supply-model | Boundary. The adapter profile maps units (`test_coverage_rules.py`) |
| L-107 | part-supply-model | Task `supply-row-writer` |
| L-108 | part-supply-model | Boundary. Values with different symbols never compare |
| L-109 | part-supply-model | Task `stored-value-guards` |
| L-110 | part-supply-model | Boundary. `test_an_mpn_that_differs_in_punctuation_is_another_part` |
| L-111 | part-supply-model | Task `manufacturer-name-resolution` |
| L-112 | part-supply-model | Task `stored-value-guards` |
| L-113 | raw-archive | Boundary. Refused as `capture_redaction` |
| L-114 | raw-archive | Boundary. Refused; the batch comes back from a backup |
| L-115 | raw-archive | Boundary. Fact |
| L-116 | raw-archive | Boundary. Verification and replay check every digest |
| L-117 | raw-archive | Outdated: no earlier release exists, and the local archive holds no such directory |
| L-118 | runtime-platform | Boundary. Password is needed |
| L-119 | runtime-platform | Task `security-test-suite` |
| L-120 | runtime-platform | Task `database-role-separation` |
| L-121 | runtime-platform | Task `release-migration-mode` |
| L-122 | runtime-platform | Boundary. Local gates cover it |
| L-123 | runtime-platform | Boundary. Environment |
| L-124 | runtime-platform | Task `database-role-separation` |
| L-125 | runtime-platform | Boundary. Environment |
| L-126 | runtime-platform | Boundary. Fact of the test runner |
| L-127 | runtime-platform | Boundary. Measured; a run on the small computer reopens it |
| L-128 | runtime-platform | Boundary. Fact of the test runner |
| L-129 | source-management | Boundary. Refused with `enabledState` (`test_snapshot.py`) |
| L-130 | source-management | Task `space-analytics-marts` |
| L-131 | source-management | Task `keyed-request-templates` and `source-auth-profiles` |
| L-132 | data-contracts, digits below a microsecond | Task `stored-value-guards` |
| L-133 | data-contracts, resources beside `registry.json` | Boundary. The registry loads no other file |
| L-134 | data-contracts, digest of the source document | Boundary. A reorder changes the digest and costs a rebuild |
| L-135 | current, unmapped space and supply tables | Task `supply-row-writer`; `space-source-celestrak-gp` maps the first space source |

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-4, `src/kn/evidence/values.py`, `src/kn/supply/rows.py`, engine mapping | The limit named only the database check. The typed values also accepted `2026-13`, `2026-02-31` and `0000`, and only the interchange refused them. Root cause: four places had their own date rule | Fixed: `kn.partial_dates` is the one rule. `tests/test_partial_dates.py` failed before |
| D-5, `supply` tables | No task owned the production writer of the supply rows, although the crawlers and dashboards expect them | New task `supply-row-writer`: a synthetic source fills every row class |
| D-6, `scripts/shared/common.sh` | Every `kn` command connects as the superuser, so the rule that a loader cannot run DDL holds only in tests | Fixed by the task `database-role-separation` (record 0191): a load runs without the superuser |
| D-7, `src/kn/review/selection.py` | A reversed rejection still counted as a dispute of its source | Fixed with D-1. `test_the_latest_decision_about_a_claim_wins_across_items_in_every_order` |

## Acceptance evidence

Status: accepted.

- The new cases for dates, texts, the stored book result and the reversal of a decision failed
  before their fixes and pass now. `tests/quality/test_known_limits.py` refuses planted limitations
  without an open task and passes on all pages, here and in the project template.
- `make ci-task` passes, with the integration tests, the heavy tests and the InvenTree tests that it
  selected. `make ci` passes here and in the project template.
- Not run: `make ci-local` and `make ci-release` as a whole. The group audit runs them.

The evidence contract declares the key of a reversed decision, so its digest changed. An installed
development database refuses `make db-up` until it is rebuilt. The tests ran on their own databases.

## Task review

Not required, the group audit reviews it.

## Handoff

Before: 173 tasks, 151 agent, 22 human; CLEAR=136. After: 177 tasks, 155 agent, 22 human; CLEAR=140.
`documented-limits-sweep` left the plan. `late-version-claims`, `database-role-separation`,
`stored-value-guards` and `inventree-read-corrections` joined its group, and `supply-row-writer` joined
`source-acquisition`. Ten open tasks got more evidence and acceptance checks. The affected capabilities
are `object-identity`, `runtime-platform`, `data-contracts`, `inventree-exchange` and
`part-supply-model`. Priority agent task: `exchange-free-coverage`.
