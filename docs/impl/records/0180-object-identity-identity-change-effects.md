# Identity change effects

## Work contract

```markdown
#### identity-change-effects

After a reviewed merge the facts stay wrong until a rebuild, and nothing states what each identity
change does to everything that depends on the object.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: [Record 0174](records/0174-data-interchange-reexport-merge-proof.md), D-1, and
  [record 0175](records/0175-adhoc-scope-control-and-exchange-scope.md), D-2
- Dependencies: Observed: two organizations each have a name, and a review merges them. The canonical
  facts stay one per object, a rebuild gives one unresolved fact on the survivor, and before it the
  next load of a name stops with `ValueError: stored fact versions differ from the projection`.
  An `empty_claim` review item that was open before a merge stays, and a rebuild does not open it when
  the merged object has a value of that field
  ([record 0178](records/0178-data-interchange-exchange-free-coverage.md), D-2).
  `kn.identity.lifecycle.submit` changes the owner of the claims and does not refresh the facts. The
  specification gives the states, but not the effect of a change on facts, later records of the
  source, InvenTree bindings and plans, open reviews and exports.
- User-visible outcome: Every identity change leaves all current data as a rebuild would give it.
- Scope boundary: Merge, split, reclassification, retirement and restoration by a review, and their
  effect on facts, record links, bindings, open plans, review items and the export. Later records of
  an ordinary source belong to `retired-record-loads`. Selection and match rules do not change.
- Data and artifact paths: `docs/design/spec.md`, `src/kn/identity/lifecycle.py`,
  `src/kn/identity/operator.py`, `src/kn/review/facts.py`, `src/kn/interchange/inventree/`,
  `tests/integration/test_identity_lifecycle.py`.
- Execution path: Write the table of each change and each dependent with its promised result into
  the specification, also for a fragment whose parent was split and whose version names no parent
  link ([record 0176](records/0176-evidence-model-documented-limits-sweep.md), L-94). Turn it into
  one parametrized test that compares the stored data with a rebuild. Then fix each cell that fails,
  in the transaction of the change.
- Acceptance gates: Every cell has a passing test or a stated reason why it cannot occur. After each
  change the stored facts equal those of a rebuild, and the next load that states a field of both
  objects succeeds. The work depends on the touched objects, not on the whole history. An
  interrupted change leaves either the old or the new data. `make ci` passes.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

Record opened before implementation, from revision `321f8d5`. No other task is required.

- Order and time:
  - A review merges, splits or reclassifies an object with claims. Its facts, outcomes and review items
    equal those of a rebuild at once: `tests/integration/test_identity_effects.py`.
  - A claim arrives after a claim that was fetched later, and the objects are merged after both. The
    review items equal those of a rebuild: the same file.
  - A load states a field of both objects after the merge. It succeeds: the same file.
  - A person decided between two claims, and the object is then merged. The decision stays in force,
    also after a rebuild: the same file.
  - Another object names the merged object as a value. Its facts equal those of a rebuild: the same file.
- Recovery:
  - The SQL transaction rolls back after the identity journal has the event. The stored data is the old
    one, and the next identity write projects the event with all its effects: the same file.
  - The change is submitted again with its request ID. Nothing changes a second time.
- Bad input:
  - A stored export plan names an object that is no longer active, or a binding that waits for a
    decision about two merged objects. The apply is refused before its first request.
  - A split leaves a bound counterpart record without a successor. It is refused before the journal
    changes.
- Scale: The number of unrelated claims and facts grows. The statements and the rows that a merge
  reads do not grow with them.

## Implementation and decisions

- The owner decided on 2026-12-28: a decision between two claims stays in force after a merge, a split
  or a reclassification, because it names claims, and those move unchanged. Each decision stores the
  review item that it answered, so a rebuild can restore both.
- The change is settled where its events are projected, in `kn.identity.store.apply`. A pending event
  of an interrupted change therefore settles with the next identity write, by the same code.
- A split names a successor for each link, so a binding follows the link of its imported record.
  When no link names one, KN does not guess: the binding closes and the plans wait.
- The planned refusal of a split that leaves a counterpart record without a successor was not built.
  Closing the binding with a conflict keeps the split possible and writes nothing to InvenTree.
- The formats of a review decision and five indexes changed. A local database needs a rebuild.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/review/facts.py` | A merge, split or reclassification left facts, outcomes and items under the old object, and the next load of a field of both objects stopped with `stored fact versions differ from the projection`. Five of the eight first probe cases failed. Root cause: an identity write settled nothing that depends on the objects. | Fixed: `store.apply` calls `kn.review.settle` for every projected event. All 13 cells of `test_identity_effects.py` pass |
| D-2 `src/kn/review/queue_replay.py` | A rebuild after a merge lost the decision of a person, because no current fact opened its item. Root cause: the journal did not hold the item that a decision answered. | Fixed: each decision stores its item, and a rebuild opens it again. The `after_a_decision` cells |
| D-3 `src/kn/evidence/fact_store.py` | Unanswered items of a replaced history stayed in the queue, also after a late claim, and a rebuild did not open them (record 0178, D-2). Root cause: only versions and outcomes were replaced. | Fixed: they are deleted with the history. The `merge_after_a_late_claim` cell |
| D-4 `src/kn/identity/claim_placement.py` | A split left the claims of a directly linked record without a successor, although its link was assigned (record 0176, L-94). Lineage showed them for one successor and the facts did not. Root cause: two placement rules. | Fixed: one rule for facts, lineage and plans. The `split_without_a_parent_link` cell; the golden of `tests/e2e/test_lineage_cli.py` now shows the earlier price of the split offer |
| D-5 `src/kn/interchange/inventree/` | A merge left the binding with the old object, so a plan would create a second part for the survivor. Two bound objects gave no conflict, against the specification. Root cause: only the unused `Session.merge` moved bindings, and nothing called it. | Fixed: `moves.py` moves them with the change, and `sync/merge.py` is removed. `test_binding_moves.py`, `test_identity_bindings.py` |
| D-6 `src/kn/interchange/inventree/export/` | A plan listed retired objects, and apply wrote a plan whose object was merged after it was made. Root cause: neither read the identity state. | Fixed: plans read active objects, and apply refuses an overtaken plan, also between two objects. `test_binding_moves.py` |
| D-7 `src/kn/interchange/inventree/imports/semantic_store.py` | The tags of an object kept its recorded KN ID, and a rebuild refused them when the object was merged or retired. Root cause: only active objects were accepted. | Fixed: every object is accepted, and the next import moves the tags. The merge and retirement cases of `test_identity_bindings.py` rebuild a tagged part |
| D-8 `src/kn/interchange/inventree/export/place.py` | A new binding always had the version `1`. A counterpart object that already had an ended binding got the same version again. Root cause: a constant instead of the next version. | Fixed: `ledger/refs.py` gives the next version. `test_a_new_binding_of_a_counterpart_object_keeps_the_ended_one` |
| D-9 `src/kn/interchange/inventree/imports/apply.py` | An import without a change in InvenTree ended as `not_modified` and left the object of a split unbound. Root cause: the snapshot covers InvenTree only. | Fixed: an import with such an object runs. `test_a_split_gives_a_binding_to_the_successor_that_holds_its_record` |
| D-10 `src/kn/identity/lifecycle_reviews.py` | Every identity write, also of an ordinary load, projected the lifecycle and queue decisions of the whole history again. Found by the work count of a second merge. Root cause: the projection did not know which events were pending. | Fixed: only the decisions of pending events. The work count test; `test_identity_lifecycle.py` keeps the recovery |
| D-11 `src/kn/contracts/resources/evidence/claims/1.0.0.json` | A fact write scanned `canonical_facts` and `selection_outcomes`, because the fact key had an index over current rows only and two foreign keys had none. A claim lookup by predecessor or by the object that it names also scanned. Root cause: no test counted rows of a fact refresh. | Fixed: five indexes. `test_a_merge_reads_only_what_the_two_objects_touch` |
| D-12 `src/kn/review/queue.py` | After a reclassification the queue asked again about the two claims that a person had already compared. Root cause: an item key contains the KN ID. | Fixed: `list` leaves out an open item with the candidates of an answered one. The `reclassify_after_a_decision` cell |
| D-13 `src/kn/interchange/inventree/imports/` | The record of a reclassified bound part opens an `identity_drift` item without a candidate, so no decision can settle it. The part stays out of the import and nothing is written to it. Root cause: no rule for later records of a reclassified object. | Planned: `retired-record-loads`, with a gate that a person can settle this record |
| D-14 `src/kn/interchange/inventree/export/build.py` | Found in the own check of this task: a new plan could send a reference to an object that waits, and apply then refused each such plan. Root cause: only the object itself was blocked. | Fixed before acceptance: such an object is not ready, so what needs it is blocked. `test_a_plan_sends_no_reference_to_an_object_that_waits` |

## Acceptance evidence

Status: accepted.

| Gate | Result |
| --- | --- |
| Every cell has a passing test or a reason why it cannot occur | The [effects table](../../design/spec.md#object-identity) has the reasons. `test_identity_effects.py` (17 tests), `test_identity_bindings.py` (8) and `test_binding_moves.py` cover the cells |
| The stored facts equal those of a rebuild, and the next load of a field of both objects succeeds | All 13 cases compare claims, facts, outcomes and items with a rebuild before and after that load |
| The work depends on the touched objects | A merge executes the same statements and reads the same rows of the evidence and review tables beside 10 and beside 60 unrelated objects. The review journal, and the exchange journals after a move, are still read once in full. The heavy test `test_identity_write_scale.py` passes |
| An interrupted change leaves the old or the new data | The interruption tests of both files, for facts and for bindings, with the next write and with a rebuild. A repeated request changes nothing |
| `make ci` | Passes, 4264 tests |
| `make ci-task` | Passes: units, 68 database tests, 2 heavy tests and the 26 tests on the disposable InvenTree |
| `make test-integration` | Passes, 385 tests |
| `make test-heavy TESTS=tests/integration/test_integrity_history.py` | Passes without the manual fact refresh after its merge |

`make ci-release` was not run. It belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

- Task counts before: 199 tasks, of which 175 for an agent and 24 for a person. After: 198, of which
  174 for an agent and 24 for a person. No task was added. `retired-record-loads` got D-13.
- A local database needs a rebuild for the five new indexes. A decision journal written before this
  change has no stored items and must be removed with the local data.
