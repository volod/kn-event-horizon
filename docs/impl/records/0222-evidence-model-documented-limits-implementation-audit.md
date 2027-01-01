# Documented limits implementation audit

## Work contract

```markdown
#### documented-limits-implementation-audit

A defect that was sorted as a boundary would disappear from the plan for good.

- Serves: `evidence-model` -- [Evidence model](../design/spec.md#evidence-model)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: The pages hold no hidden defect.
- Scope boundary: The results of
  [record 0176](records/0176-evidence-model-documented-limits-sweep.md) and the bugfix tasks of this
  group. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `docs/impl/current/`, `docs/impl/plan.md`, the fixed modules, `tests/`, and
  the task record.
- Execution path: Rerun the group's acceptance commands. Try to produce a wrong result or lost data from
  each limit in a `Boundaries` section. Then complete the six checks.
- Acceptance gates: No boundary gives a wrong result or loses data without a refusal or a report. Every
  finding has a severity, evidence and a disposition, no `blocker` is accepted, and every fix starts
  from a failing regression test. `make ci` and `make ci-release` pass.
- Documentation target: [Current-state areas](current.md#areas).
```

## Failure cases

- Order and time: two sources state one price, in both orders and at one time
  (`test_one_source_readings.py`). A relation is loaded before its target, and its target is retired
  later (`test_relation_targets.py`).
- Recovery: a list changes while it is read, with and without an update cursor
  (`test_an_object_that_moves_between_two_pages_is_never_skipped`). The claims, facts and review items
  of the relation cases are the same after a rebuild.
- Bad input: a stored capture that a stricter redaction refuses, in its own source and beside another
  one (`test_a_capture_that_a_stricter_redaction_refuses_can_be_withdrawn`,
  `test_a_refused_capture_keeps_no_withdrawn_claim_current`).
- Scale: one more object in each page of a full listing after the first, and one metadata request
  for each object with a field that KN no longer has. No other request or query was added.

## Implementation and decisions

The audit read each entry under `Boundaries` of the current-state pages, and tried to get a wrong result
or lost data from it with a probe, or named the check that refuses or reports the case. Six entries hid
a defect.

- **One source record supplies an observation.** The export took the latest statement of each field,
  whatever its record. It now takes the whole reading of one source record, with the metadata record
  of the same InvenTree object (`declarations.py`, `record_parts.py`), by one rule for observations
  and relations, and the loss report names what the others state otherwise. The newest record of a
  source speaks for it, as record 0220 settled: after the owner deletes an object in InvenTree, its
  old price must not return when a newer one is emptied. Between sources, one that still has its
  value stands first. Without that rule, a vendor that keeps the currency of a price that it took
  back would replace the whole reading of another vendor.
- **A refused capture is no kept copy.** The sweep could stop, pass over the capture, or leave the kept
  copies of its source alone. To stop keeps withdrawn claims readable. To pass over it can bring back
  an older value that the refused capture ended. So the source gets no kept copy, and the result says
  so.
- **A record version keeps its relation targets.** The content of a version includes the objects
  that its relations name. They are now read as they stood when KN first recorded the version. To
  give such a version the relation later needs a claim that arrives after its version, which is new
  behavior: D-5.
- **Each page of a full listing starts with the last object of the page before it.** The alternative
  was to order a full listing by its update time. Objects without one have no order there, so the
  list could fail for good. For the same reason a listing with a cursor compares only the counts. A
  new object stands first there, so only a lower count can hide one.
- **A plan names what KN left behind.** The plan does not clear the value, because no deletion is
  propagated. The entry goes to `blocked`, which every output already shows.

No contract, journal or stored format changed, so the local database needs no rebuild.

### Boundaries

| Page | Result |
| --- | --- |
| Evidence model | Hold. D-8 moved one entry that stood before the introduction. The fact history of a merge is the [promised effect](../../design/spec.md#object-identity) |
| Raw archive | The redaction entry gave an instruction that could not be followed: D-2. A damaged manifest stops with an error, and the other entries are costs |
| Ingestion engine | The relation entry hid D-4 and D-5. The cursor, identifier and duplicate key entries are refused with a named rule |
| Object identity, data contracts, runtime | Hold: refused, reported, or facts of the environment |
| Ontology, source management, books, supply | Hold: refused, or design rules without a promise behind them |
| Data interchange | The entry about one condition set hid D-1 |
| InvenTree exchange | The listing entry hid D-3, and the entry about a parameter that stays hid D-6. The other reading entries are reported in the import result |

### Audit checks

| Check | Result |
| --- | --- |
| Implementation validation | `make ci-release` passed before the first change, so every gate of the group's records reproduces. After the fixes: see the acceptance evidence |
| Specification conformance | D-1 broke the rule that prices and stock [never overwrite each other](../../design/spec.md#part-and-supply-model). D-3 broke the promise that a cursor run reads each change. No promise of the specification changed |
| Design scope | The choice of one source lives in the export alone, so no stored claim depends on it. D-7 leaves one open question to its task: how an unchanged price of the owner counts beside a daily vendor price |
| Corner cases | Order, duplicates and time, interruption and repetition, bad input and rebuild: see the failure cases |
| Best practices | No new dependency, credential or absolute path. New code is typed and logs no source value. `make ci` passes |
| Debt | The two list readers of the import and the plan are one now. `test_relation_targets.py` is the first check of the `relation_unresolved` report. No skipped check and no `TODO` note in the changed modules |

### Planted defects

Each defect was planted alone in a copy of the final code, and the named check failed.

| Planted defect | Check that failed |
| --- | --- |
| Fields of several sources joined in one observation | `test_no_field_of_another_record_joins_a_reading` |
| Fields of two records of one source joined in one observation | `test_no_field_of_another_record_joins_a_reading` |
| An object and its metadata are two readings | `test_an_object_and_its_metadata_state_one_reading` |
| An older record of a source returns when its newest one is emptied | `test_a_reading_without_its_value_speaks_only_for_its_source` |
| A source without its value stands before one with it | `test_a_reading_without_its_value_speaks_only_for_its_source` |
| The other reading is not reported | `test_no_field_of_another_record_joins_a_reading` |
| The sweep applies the redaction to a capture | `test_a_capture_that_a_stricter_redaction_refuses_can_be_withdrawn` |
| A refused capture stops the search for kept copies | `test_a_refused_capture_keeps_no_withdrawn_claim_current` |
| A package withdrawal reads the whole descriptor of a kept capture | `test_a_kept_capture_that_the_redaction_refuses_holds_its_rows` |
| A page with another first object is accepted | `test_changes_that_keep_every_count_hide_no_object` |
| A lower count in a cursor listing is accepted | `test_an_object_that_moves_between_two_pages_is_never_skipped` |
| The plan does not name what KN left | `test_outdated_values.py` |
| The plan names a value that the owner replaced | `test_outdated_values.py` |
| A relation target is read as it stands today | Both tests of `test_relation_targets.py` |

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, major, `src/kn/interchange/export/observations.py` | Vendor A states 5.5 with the qualifier `max`, and vendor B later 3.3 under the same conditions. The export wrote 3.3 with `max`, which neither states, and reported nothing. The same mix reached packages and write plans, also from two records of one source (R-1). Cause: the latest statement was chosen for each field instead of each reading | Fixed. `test_one_source_readings.py` runs each case with two sources and with two records of one source, and the relation tests of `test_relation_grouping.py` pass |
| D-2, major, `src/kn/archive/sweep.py`, `src/kn/engine/kept_copies.py`, `src/kn/engine/packages/withdrawals.py` | The page says to withdraw a capture that fails with `capture_redaction`. The sweep, the only way to withdraw, read the capture through the same check and stopped, also for every other source. With that fixed, `kn raw enforce-retention` still failed while it looked for kept copies, first for every source and then for each source with an earlier withdrawal (R-2). The tombstones were written and the claims stayed current. Cause: steps read a whole descriptor and need only its retention or its batch, or can do without the capture | Fixed: the sweep reads the retention alone, a package withdrawal the batch alone, and a refused capture is no kept copy. `test_a_capture_that_a_stricter_redaction_refuses_can_be_withdrawn`, both cases of `test_a_refused_capture_keeps_no_withdrawn_claim_current` and `test_a_kept_capture_that_the_redaction_refuses_holds_its_rows` pass, and each failed before |
| D-3, major, `src/kn/interchange/inventree/imports/acquire.py`, `export/remote.py` | An object is deleted from a page that was already read. The next object moves into that page and is skipped. With an update cursor the listing was accepted and the cursor moved on, so the change was never read. In a full listing a create beside the deletion kept the count. A plan read its lists without any check. Cause: the count alone cannot show that an offset moved. No enabled profile uses a cursor today | Fixed with one list reader, `paging.py`. `test_an_object_that_moves_between_two_pages_is_never_skipped` passes for both modes, and `test_changes_that_keep_every_count_hide_no_object` for a full listing |
| D-4, major, `src/kn/engine/loader.py` | A source states record versions. A related record arrives in a later page, or is retired, and the record that names it has the same version. That run and every later one ended with a bare `E_INPUT`, and nothing of the source loaded. Cause: the content of a version held the objects of today | Fixed. Both tests of `test_relation_targets.py` pass, each with a rebuild |
| D-5, minor, `src/kn/engine/loader.py` | After D-4 such a relation stays unstated until the record has a new version. Each run that reads it reports `relation_unresolved`. Same cause as D-4 | `late-relation-targets`: the relation loads in the first run after its target has one object |
| D-6, major, `src/kn/interchange/inventree/export/build.py` | KN writes a price, and then its vendor takes it back. InvenTree keeps showing the price, and the plan had no object, conflict, blocked entry or undecided field. The same held for a parameter, its details and a field of a company. Cause: a plan starts from the values that KN has | Fixed. `test_outdated_values.py` passes for the four cases, and the entry goes after the owner acts |
| D-7, minor, `src/kn/interchange/export/claim_read.py` | Price 5 of A, then 9 of B, then A repeats 5. The fact holds 5, and the export wrote 9. Since D-1 the loss report names the other reading. Cause: the export does not read confirmations | `observation-source-choice`: the fact, the package and the plan take the same source |
| D-8, minor, `docs/impl/current/evidence-model.md` | An entry of `Boundaries` stood before the sentence that introduces the section | Fixed: moved, and checked against the specification |
| D-9, minor, `tests/e2e/support.py` | `test_cli_golden_paths` failed once in `make ci`: `kn contract compile --check` ran longer than 30 s. It takes 5.7 s alone, and the test starts up to 20 commands at once beside 19 other test processes. Cause: the limit that ends a hanging command was close to the normal time under load | Fixed: 120 s. The test passes in `make ci-release` |
| D-10, minor, `src/kn/interchange/export/observations.py` | A vendor states a public price, and the owner a newer private one for the same conditions. A package for a shared audience has no price and reports `rights_excluded`, and the fact of that audience holds the price of the vendor. Older than this audit. Cause as D-7: the export chooses a source by its own rule, here before the rights | `observation-source-choice`: an audience gets the newest reading that it may read |
| D-11, minor, `tests/interchange/` | The first fix of D-1 broke the export of InvenTree parameters (R-4), and `make ci-task` passed. Each task gate runs every unit test for a shared module, but of the database tests only the named ones of `task_policy.py`. Cause: only database tests outside that selection showed that one observation comes from two source records | Fixed: `test_an_object_and_its_metadata_state_one_reading` shows it without a database, so each such gate runs it. The selection is small on purpose and did not change |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| `make ci-release` on the untouched checkout | Pass: 3,226 unit, 754 database, 1 recovery history, SKOS, 14 heavy and 33 InvenTree tests. The gates of the group reproduce |
| `make ci-release` on the code before the review | Pass: 3,245 unit, 757 database, 1 recovery history, SKOS, 14 heavy and 33 InvenTree tests |
| `make ci-task` after the fixes of R-1 and R-2 | Pass: 3,293 tests, with the selected database cases, and 33 InvenTree tests. It did not show R-4, see D-11 |
| `make ci-release` on the final code | Pass: 3,249 unit, 759 database, 1 recovery history, SKOS, 14 heavy and 33 InvenTree tests in 45 min. Only documents changed afterwards |
| `make ci` | Pass, as part of `make ci-release` |
| `make ci-task` on the tree without the audit in the plan | Pass: the static checks and 33 InvenTree tests. It reused the recorded group run for the others, because the tested inputs are identical |
| `make db-verify` of the local `kn` | Pass. No contract or stored format changed, so it was not rebuilt |
| Planted defects | Each defect of the table above fails its named test |
| Independent review | `pass` in the third round, see below |

No gate was skipped. One wider run of database files was stopped before its end, because `make ci-release`
runs the same tests. It is no evidence.

## Task review

One fresh reviewer (`claude-opus-5-6`) read the range from `fc4dd64` with the uncommitted work of this
audit. First verdict: `fail`, with R-1 and R-2. Both were reproduced and fixed from a failing test. The
one recheck of these fixes closed both, and its verdict was `fail` again: the fix of R-1 had
introduced R-4. The next recheck, of the fix of R-4, closed it, confirmed R-1 and R-2 again and found
nothing new. Final verdict: `pass`.

The review guide allows one recheck. The project owner was asked on 2027-01-01 and allowed up to five
more, with fixes in between, because each of the two rounds had found a defect in a fix that the
author's own checks had passed. One of them was used.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |
| R-1 | major | One source has two records for one observation: 5.50 EUR, then 3.30 USD from the other record, then 5.60. The package holds 5.60 USD and reports no loss | Fixed with D-1. Nine of 18 cases of the extended test failed before |
| R-2 | major | A source has an earlier withdrawal and a refused capture, and the captures of another source expire. The sweep ends with `capture_redaction`, and all four withdrawn claims stay current | Fixed with D-2. The `same-source` case failed before, and the scenario of the reviewer now ends with no current claim |
| R-3 | unverified | The name of a silent load is written before the commit. A stop between both, and then the earlier page again, could let a rebuild load a page that the database never loaded | False alarm: the next run completes the stopped load from its archived page before it fetches anything. A probe stopped there and then showed the earlier or a new page, with and without a rebuild in between, on the HTTP and the curated path. All eight cases gave equal rebuilds |
| R-4 | major, from the recheck | An import stores a parameter as two source records: `parameter:<pk>` with the value, and `parameter:<pk>/metadata` with the qualifier and the limits. The fix of R-1 took them for two readings and exported only one. 15 tests in `test_inventree_edited_limits.py`, `test_inventree_parameter_details.py` and `test_inventree_moved_observations.py` failed. The hand-picked database tests and `make ci-task` had passed, because neither runs these files | Fixed: an object and its metadata are one declaration (`src/kn/interchange/record_parts.py`, which the import uses too). `test_an_object_and_its_metadata_state_one_reading` failed before. It needs no database, so each task gate runs it from now on |

## Handoff

- Before: 194 tasks, 170 agent and 24 human, with 155 CLEAR and 11 from discovered work. After: 195
  tasks, 171 agent and 24 human, with 156 CLEAR and 13 from discovered work. The audit left the plan,
  and `late-relation-targets` and `observation-source-choice` are new.
- The group `documented-limits` is closed and has no heading in the plan any more. Both new tasks
  are in the group `source-acquisition`, and its audit requires them.
- Affected: `evidence-model`, `raw-archive`, `ingestion-engine`, `data-interchange` and
  `inventree-exchange`. Registry status and human prerequisites are unchanged.
