# Identity effects implementation audit

## Work contract

```markdown
#### identity-effects-implementation-audit

Every domain pipeline writes facts through these identity rules, so an effect that is missing here
damages data in all of them.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: The accepted task records of the group and the [implementation
  audit](../guide/planning-workflow.md#implementation-audits) checks.
- User-visible outcome: Identity changes are safe on every path in use, and every finding has a
  disposition.
- Scope boundary: The paths in use before the first release: ordinary sources, the InvenTree exchange,
  reviews, the full export and a rebuild. Fixes only; new behavior becomes plan tasks.
- Data and artifact paths: `src/kn/identity/`, `src/kn/engine/`, `src/kn/review/`,
  `src/kn/interchange/`, `tests/`, `docs/impl/plan.md` and the task record.
- Execution path: Rerun the group's acceptance commands. Compare the table of effects in the
  specification with the code, and plant a missing effect in one cell of each row. Search for
  code that nothing reaches since the removal, and start with the inputs that only tests give:
  `Observation.aliases`, `Reading.named` and `ObjectRef`
  ([record 0181](records/0181-ingestion-engine-retired-record-loads.md), D-11). Remove each one, or
  name the open task that gives it a producer. Then complete the six checks.
- Acceptance gates: Every group gate reproduces, and each planted defect fails a test. Every finding
  has a severity, evidence, a root cause and a disposition, no `blocker` is accepted, and every fix
  starts from a failing regression test. `make ci` and `make ci-release` pass.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

- Order and time: a stopped write that gets its receipt after a later write is not KN's last write
  (`test_a_late_receipt_does_not_make_its_write_the_last`). An import counts only the writes before its
  own time. A conflict that was decided before or after a merge keeps its decision
  (`test_a_merge_keeps_the_question_and_its_decision`).
- Recovery: an apply stops before or after its value is in InvenTree, a merge refuses its plan, and the
  next import and plan come first (`test_unconfirmed_writes.py`,
  `test_an_import_takes_no_stopped_write_of_kn_for_an_owner_claim`, with a rebuild).
- Bad input: a journal line of a merge, split, reclassification or restoration without a decision is
  refused (`test_only_a_review_decision_changes_an_identity`).
- Scale: the last writes come from one pass over the exchange journal, which each import and plan
  already read. No other read changed.

## Implementation and decisions

The audit compared each row of the effects table with the code, planted one defect in each row, and
listed every input and function of the identity, engine, review, evidence and interchange packages
that no production code gives or calls.

The owner decided on 2026-12-29:

- `Observation.aliases` and the `alias` route are removed. An alias is only a value that finds
  candidates, and `manufacturer-name-resolution` adds it as a blocking key.
- `Reading.named`, `Statement.resolved`, `ObjectRef` and `MappedRecord.objects` are removed with
  `src/kn/engine/references.py` and `identities.py`. Git keeps them at `4391c6c`.
- `Merge.authoritative` is removed. Every merge is a review decision.

Other decisions:

- An intent without a receipt is not finished over the network by an import or a plan. An import
  that ran beside an apply could then store a receipt before the write is in place. The journal
  alone gives the values that KN may have left, and it gives the same ones in a rebuild.
- `Session.recover` had no production caller, and that rule makes it unnecessary. It is removed. A
  resumed apply still finishes its own intent.
- The input check `tests/identity/test_input_producers.py` stays in the unit tests, so a new input
  without a producer fails.

### Audit checks

| Check | Result |
| --- | --- |
| Implementation validation | Every gate of records 0178 to 0185 reproduces through `make ci-release`, before and after the fixes. The object identity, data interchange and InvenTree pages match the code after this change |
| Specification conformance | Each effects row has code and a test that fails without it, see the planted defects. Three promises had no code in use or no test: D-1, D-2 and D-5. The specification no longer states the first two |
| Design scope | Expensive to change later: the append-only event payloads, the exchange journal lines, the candidate key of a conflict, and the classes of an object as a relation. The first lost one optional field. The other three are unchanged. New classes and disjoint pairs are ontology rows |
| Corner cases | Order, duplicates and time: the order tests of records 0181, 0183 and 0185. Interruption and repetition: `test_identity_effects.py`, `test_identity_bindings.py`, and the stopped writes of D-4. Bad input: the invalid transitions of `test_state.py`. Rebuild: every effect case compares one |
| Best practices | `make ci` passes. No new dependency, credential or absolute path. The changed modules are typed and log no value of a source |
| Debt | D-1, D-2 and D-3. No skipped check and no `TODO` note in the audited packages. The remaining functions that only tests call are the documented read interfaces `claims_as_of`, `relations_as_of`, `retired_concept_claims`, `display`, `verify_match` and `replay_target` |

### Planted defects

Each defect was planted in a private copy of the checkout and failed the named test.

| Row of the effects table | Defect | Failed test |
| --- | --- | --- |
| Entity classes and classifications | A merge ends the classes and gives the survivor none | `test_a_merge_gives_the_survivor_the_classes_of_both_once` |
| Claims | The parent link of a version is ignored | `test_a_fragment_claim_follows_its_parent_link_to_one_split_successor` |
| Facts and selection outcomes | Nothing is selected again | `test_a_change_leaves_what_a_rebuild_gives`, seven cases, and the interruption test |
| Values that name the object | Only the claims about the object are read | None at first, see D-6. Now the case `merge_of_a_named_value` |
| Record links, identifiers and attributes | A retirement keeps its links; a merge moves only links | `test_a_person_chooses_between_the_successors_of_a_split`; `test_all_event_kinds_round_trip_and_replay_to_identical_rows` |
| Later records of a source | A link that a retirement closed does not name its object | `test_a_record_of_a_retired_object_never_mints` |
| Unanswered review items | They stay | The cases `merge_after_a_late_claim` and `split_without_a_parent_link` |
| Decisions between claims | The answered item is not restored; the same question is asked again | The cases `merge_after_a_decision` and `split_after_a_decision`; none at first for the second, see D-6, now `merge_into_an_unnamed_object_after_a_decision` |
| InvenTree bindings | An ended class keeps its binding; two bound objects give no conflict | `test_only_the_binding_of_an_ended_class_closes`; `test_two_bound_objects_give_one_redirect_and_one_conflict` |
| Open conflicts of an exchange | The object is part of the question; the counterpart value is not | `test_a_merge_keeps_the_question_and_its_decision`, new with D-5; `test_a_changed_value_opens_a_new_item` |
| Export plans | Any class of the object is enough; a retired object stays in the plan | `test_an_apply_refuses_a_plan_that_a_change_has_overtaken`; `test_a_plan_names_only_active_objects` |
| Package export | The merged object names no survivor | `test_rebuilt_objects_keep_merged_and_retired_identity` |

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/identity/matching/`, `src/kn/engine/` | Minor. No production code gave `Observation.aliases`, `Reading.named`, `Statement.resolved` or `MappedRecord.objects`. Only tests ran the rules for them, and the specification promised a rule for an alias that names a KN ID. Root cause: the removal of the exchange between instances left its inputs behind | Fixed by removal after the owner's decision. `test_production_code_gives_each_input` failed for exactly these inputs and passes now. An ordinary source still cannot state a KN object as a value: `supply-row-writer` has that case in its acceptance gates |
| D-2 `src/kn/identity/transitions.py`, `events.py` | Minor. A merge could be forced by a shared identifier without a review, and no production code made one. Root cause: as in D-1 | Fixed by removal after the owner's decision. `test_only_a_review_decision_changes_an_identity` covers the four changes |
| D-3 `src/kn/evidence/`, `src/kn/engine/profile.py`, `src/kn/interchange/` | Minor. `value_claim` and `object_values` had no caller. Only tests called `source_counts`, `field_policy`, `snapshot_profile`, `Release.pin_lines` and `Session.recover`. Root cause: no check lists a function without a caller | Fixed by removal. The tests use the functions that production uses |
| D-4 `src/kn/interchange/inventree/`, `src/kn/interchange/sync/` | Major. An apply that stops between its call and its receipt leaves an intent. When an identity change then refuses the plan, nothing finishes the intent. The next import stored the value of KN as a claim of the owner with evidence class `primary`, and the next plan showed an owner edit that nobody made. The same import before a resume had the same effect. A write that never arrived also became an owner edit after its receipt. Root cause: the last write was read from receipts only, and a receipt counted as arrived whatever it read back | Fixed with `kn.interchange.sync.sent`. `test_unconfirmed_writes.py` failed in two of four cases, and the probe that became `test_an_import_takes_no_stopped_write_of_kn_for_an_owner_claim` stored the claim. All pass now, with a rebuild |
| D-5 `src/kn/interchange/sync/reviews.py` | Major. After a merge the next plan opened a second item about the same two values, because the key of an item holds the KN ID. The table promises that the conflict keeps its item. Root cause: the stored item was found by its key and not by its question | Fixed: an item is found by its kind and candidate. `test_a_merge_keeps_the_question_and_its_decision` failed in two of four cases before |
| D-6 `tests/integration/test_identity_effects.py` | Minor. Two planted defects failed no test: the facts that hold a merged object as a value, and the check that an answered question is not asked again. Both work. Root cause: the case for the first had one claim, so its fact did not change, and every survivor of the second had a claim of its own | Fixed with a second maker in `merge_of_a_named_value` and with the new case `merge_into_an_unnamed_object_after_a_decision`. Both planted defects fail now |
| D-7 `src/kn/interchange/inventree/export/` | Minor. A counterpart that answers each write with the old value gets the same write in every new plan. Before D-4 a person was asked about an edit that nobody made. The receipt states `read_back_differs` each time | Fixed as the promised behavior: the [InvenTree page](../current/inventree-exchange.md) states it, and `test_a_write_that_did_not_land_is_planned_again` holds it |
| D-8 `src/kn/identity/claim_placement.py`, `src/kn/review/settle.py` | Major, R-1 of the review. An object is retired, restored and split, so no link of its record is assigned. A person then chooses the successor. The earlier claims moved to it, but the facts were not selected again: the decision ended with `stored fact versions differ from the projection`, and so did each later decision until a rebuild. A later retirement of the successor took the claims away again at the next rebuild. Root cause: the owner of a claim came from the current link of the record, and only a merge and a split settled facts | Fixed with one rule: the latest link that names a successor decides, also after it has ended, and that link settles the facts. `test_the_successor_that_a_person_chooses_gets_the_earlier_claims` failed for two of three times before; `test_the_latest_choice_after_a_split_owns_the_earlier_claims` |
| D-9 `src/kn/engine/loader.py` | Minor, R-2. Two records of one batch with one identifier and disjoint classes ended in an `UnlinkedRecord` error, and only the second load was refused as declared. Root cause: the check before the load sees only the state before the batch | Fixed: the load is refused with `integrity_lost` and the review stays in the queue. `test_records_of_one_batch_that_contradict_each_other_ask_a_person` |
| D-10 `src/kn/identity/matching/former.py`, `src/kn/engine/` | Minor, R-3. A restored object whose record left the page made every fetch load the unchanged page again, as long as another record stayed out. The journal grew by four events each time. Root cause: the check looked at the source and not at the page | Fixed: only a page that has the record is loaded or fetched again. `test_a_restored_object_whose_record_left_the_page_causes_no_second_load` |
| D-11 `src/kn/interchange/inventree/export/review.py` | Minor, R-4. A write that stopped before it was sent got a receipt on resume, and the rejected edit was then asked again. Root cause: as in D-4, a receipt counted as a write that arrived | Fixed: a question holds until the next write that arrived. `test_a_rejection_holds_when_its_write_stopped_before_it_was_sent` |
| D-12 `tests/` | Minor, R-5. Six planted defects of the reviewer failed no test. Root cause: the promises were tested only together with an easier case, or not at all | Fixed with one test for each: `test_a_candidate_of_a_disjoint_class_cannot_be_accepted`, `test_a_split_that_joins_disjoint_classes_is_refused`, `test_a_merge_keeps_one_statement_of_a_record_that_changed_its_object`, `test_an_unlinked_record_takes_the_binding_of_its_class_along`, `test_a_record_that_a_person_unlinked_belongs_to_no_object`, and `test_the_bindings_of_an_ended_class_open_again_with_the_next_import` without its edit. Each defect fails now |
| D-13 `src/kn/engine/loader.py`, `decisions.py` | Minor, R-6. Two comments still said that a class keeps a record out. Root cause: left from the change of record 0185 | Fixed |
| D-14 `src/kn/identity/claim_placement.py` | Minor, from the recheck of D-8. A record was moved away from an object, and its present object was then retired, restored and split into that object and another. The ended link counted as a choice, so the object got claims that nobody gave it. Root cause: the new rule did not compare the end of a link with the split | Fixed: a link that ended before its object became a successor does not count. `test_a_link_that_ended_before_the_split_is_no_choice` and `test_a_link_to_an_object_that_became_a_successor_later_is_no_choice` failed before |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| `make ci-release` on the untouched checkout | Pass: 4,353 unit, 400 database, 1 recovery history, SKOS, 20 heavy and 26 InvenTree tests. The gates of the group reproduce |
| `make ci-release` on the final code | Pass: 4,369 unit, 408 database, 1 recovery history, SKOS, 20 heavy and 26 InvenTree tests |
| `make ci` | Pass, also as part of `make ci-release` |
| Planted defects | The 17 of this audit, the 6 of the reviewer and the 5 reverted fixes of D-8 to D-11 each fail a named test |
| `make lint-md`, `make lint-spec-plan` | No findings |

No gate was skipped.

The database tests of this change equal a rebuild after each case. The local database `kn` was rebuilt
twice with `make db-rebuild`, with the owner's permission, because the identity contract lost columns
of removed inputs. Its row counts did not change. The later fixes do not change the contract.

## Task review

An independent reviewer (Claude Opus 5.6, fresh context) reviewed the range from `843515d` to the
working tree. The first verdict was `fail` for one major finding. All findings were reproduced and
fixed.

| Finding | Severity | Disposition |
| --- | --- | --- |
| R-1 A link chosen after a split moved claims without settling the facts | major | Fixed, D-8 |
| R-2 Two contradicting records of one batch end in an undeclared error | minor | Fixed, D-9 |
| R-3 An unchanged page is loaded again at every fetch | minor | Fixed, D-10 |
| R-4 A rejected edit is asked again after a write that was not sent | minor | Fixed, D-11 |
| R-5 Six planted defects fail no test | minor | Fixed, D-12 |
| R-6 Two outdated comments | minor | Fixed, D-13 |
| R-7 A link that ended before the split gives claims (from the recheck) | minor | Fixed, D-14 |

The same reviewer rechecked the fix of R-1 only. R-1 is closed and the final verdict is `pass`. About
205 random histories of loads and identity changes equal a rebuild. With the fix disabled, 2 of the
first 30 fail. The reviewer did not recheck the fixes of the minor findings, and R-7 was fixed after
the recheck. Their evidence is the regression tests and the gates above.

## Handoff

Before: 196 tasks, agent 172, human 24, agent tasks with human prerequisites 93. Statuses:
BLOCKED BY HUMAN 9, CLEAR 157, HUMAN-GATED 15, RUN NEEDED 15. Stages: DELIVERY 181, MODEL 15.
Priority agent task `identity-effects-implementation-audit`. Priority human task
`provide-supply-source-access`.

After: 195 tasks, agent 171, human 24, agent tasks with human prerequisites 93. Statuses:
BLOCKED BY HUMAN 9, CLEAR 156, HUMAN-GATED 15, RUN NEEDED 15. Stages: DELIVERY 180, MODEL 15.
Priority agent task `compact-keys-implementation-audit`. Priority human task
`provide-supply-source-access`.

The audit and its group heading left the plan. `compact-keys-implementation-audit` and
`late-version-claims` no longer require it. No finding is open and no new task was needed.
`object-identity` stays `planned` because no class is calibrated. No commit or push was made.
