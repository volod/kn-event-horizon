# Object entity classes

## Work contract

```markdown
#### object-entity-classes

An object can have only one entity class, so a record that states another one gives a second object,
a review or a record that stays out.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Dependencies: The owner decided it in
  [record 0182](records/0182-adhoc-object-classes-and-classifications.md). Observed: `identity.objects`
  holds one `entity_class`, and a reclassification retires the object and mints a successor. A record
  of a mismatched class goes to review, or stays out as `object_reclassified` with an `identity_drift`
  item.
- User-visible outcome: One object has every class that its sources state, under one KN ID, and a later
  record of a reclassified object loads.
- Scope boundary: The entity class, routing and reclassification rules of the
  [specification](../design/spec.md#object-identity): the one-to-many relation, the rules for merge,
  split and bindings, and disjoint classes. Remove the successor of a reclassification, the
  `reclassified` route, `object_reclassified` and the queue item of `kn.review.left_out`. Records of
  retired objects still stay out. Classifications belong to `object-classifications`.
- Data and artifact paths: `src/kn/contracts/resources/identity/`, `src/kn/identity/`,
  `src/kn/engine/`, `src/kn/review/`, `src/kn/semantic/`, `src/kn/interchange/`,
  `contracts/interchange/`, `tests/identity/`, `tests/engine/`, `tests/integration/`.
- Execution path: Add the failing cases first: a record of a second class with a shared identifier, and
  one after a reclassification. Then change the event and the table, the matcher, the effects of a
  change, and the readers of the one class. Rebuild the local data after the owner confirms it.
- Acceptance gates: One object gets three classes from three sources in every order of arrival, with
  equal results. A record that states an ended class loads without a review, for an ordinary source
  and for InvenTree. A scored match never links across classes. A record of a disjoint class goes to
  review, and a merge of disjoint classes is refused. A merge keeps the classes of both objects, and
  a split gives each successor those of its links. Each class has its own binding, and closes only
  that one when it ends. The effects table has a passing cell for each entry. A class from a new
  ontology row loads without a code change. A rebuild gives the same objects, classes, claims, facts
  and journal. `make ci`, `make ci-local` and `make test-inventree` pass.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

- Order and time: three sources state three classes of one LEI in every order, and each order gives the
  same classes, statements and facts (`tests/identity/test_object_classes.py`,
  `tests/integration/test_entity_classes.py`). A second record of one class adds one more statement,
  and a repeated delivery adds none. A record that states an ended class loads and gives the class
  again, also when the object was merged in between.
- Recovery: a stop between the match and its class statement is completed by the retry. A stopped
  reclassification leaves the old data and the next identity write finishes it, with the ledger. A
  rebuild gives the same objects, classes, claims, facts and journal
  (`tests/integration/test_identity_effects.py`, `tests/integration/test_identity_bindings.py`).
- Bad input: a reclassification that ends a class which the object lacks, adds one that it has, ends
  its last class or adds a disjoint one is refused before anything is written. So are a merge, a split
  and an accepted match that would give one object two disjoint classes. A disjoint row that names an
  unknown class, one class twice, or a pair in both directions is refused
  (`tests/semantic/test_disjoint.py`).
- Scale: the classes of an object come from an index, so a match reads no more of the history for them
  (`tests/identity/test_replay_scale.py`), and a merge reads no more rows beside unrelated objects.

## Implementation and decisions

- The first class comes from the mint itself. A new `class_stated` event follows the link of a record
  whose class the object does not have from that record. It counts as a follow-up of the match, so a
  retry completes it. `identity.object_classes` replaces the column `identity.objects.entity_class`.
- `reclassified` carries `added`, `ended` or both, and no successor. The CLI takes `--add` and `--end`.
  The last class of an object cannot end.
- The class of the record routes it. `takers` no longer asks for a class, and only scored candidates
  and aliases do. The `reclassified` route, `object_reclassified` and `kn.review.left_out` are
  removed.
- A merge or split closes the statements of its object and opens them at the objects that take them
  over. The former object still shows what it was.
- Disjoint pairs are rows of `semantic.disjoint_classes`. Every write path checks them and replay does
  not, so a later row never makes a journal unreadable.
- The binding of a resource closes when its own class ended. Parameters and prices follow the object
  they belong to. An export plan records the classes of its objects, and an apply refuses it when one
  changed.
- A package has one object record for each class of an object, with one KN ID and the same `classes`
  list. A class without a complete blocking key is a loss.

The owner decided on 2026-12-27:

- The seven core classes get reviewed ontology rows in `src/kn/semantic/resources/core.json`, and
  `core.organization` is disjoint from the other six.
- The local database `kn` is rebuilt after the gates pass.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/semantic/resources/` | The core entity classes had no ontology row, so no pair could name them. Root cause: only domain files were seeded. Impact: no disjoint rule was possible | Fixed with `core.json` after the owner's decision. `test_every_object_class_of_a_package_has_an_ontology_row` |
| D-2 `src/kn/interchange/inventree/moves.py` | A split of an object with a parameter or price that KN wrote closed that binding with a `review` conflict of its own. Expected: it follows the object. Observed: the first run of `test_the_parameters_of_a_split_object_follow_its_binding` gave only the company. No import settles such a conflict, because the parameter has no identity record. Impact: a plan stays blocked. Root cause: the move looked for a link of every binding | Fixed: a dependent binding goes to the one successor that got its parent, and otherwise closes under the conflict of the parent. The same test |
| D-3 `src/kn/interchange/export/select.py` | An object whose class has no complete blocking key made the whole package export fail. A reviewed class makes this state normal. Root cause: the key was checked only by the package validator | Fixed: that class is a counted loss. `test_a_class_without_a_complete_key_is_a_loss_and_the_rest_is_exported` |

## Acceptance evidence

Status: accepted on 2026-12-28.

| Gate | Result |
| --- | --- |
| Three classes in every order | `test_records_of_three_classes_share_one_object_in_every_order` and `test_three_sources_give_one_object_three_classes_in_every_order` pass for the six orders, with equal rows |
| Ended class loads without a review | `test_a_record_that_states_an_ended_class_loads_and_gives_it_back` for an ordinary source, `test_the_bindings_of_an_ended_class_open_again_with_the_next_import` for InvenTree |
| Scored match within a class | `test_a_scored_match_compares_only_objects_of_the_class` |
| Disjoint classes | The two review cases in `test_object_classes.py`, and `test_a_change_to_disjoint_classes_is_refused_without_a_review_decision` for a merge and a reclassification |
| Merge and split | `test_a_merge_gives_the_survivor_the_classes_of_both_once`, `test_a_split_gives_each_successor_the_classes_of_its_links` |
| One binding for each class | `test_only_the_binding_of_an_ended_class_closes` |
| Effects table | `tests/integration/test_identity_effects.py`, `test_identity_bindings.py`, `test_binding_moves.py` and `tests/interchange/test_class_records.py` |
| New ontology row | `test_a_new_ontology_row_takes_effect_without_a_code_change` |
| Rebuild | `test_an_ended_class_stays_readable_and_a_rebuild_gives_the_same`, and the rebuild step of each effect and binding case |
| `make ci-local`, with `make ci` | Passed: 4,353 unit tests, 400 database tests, the recovery history and the SKOS check |
| `make test-inventree` | Passed: 26 tests |
| `make ci-task` | Passed |
| Heavy tests of the changed tables | Passed: reference checks with 50,000 objects, replay scale, database drop, resolution, model baseline, rebuild and import |
| Local rebuild | `KN_ENVIRONMENT=development make db-rebuild` passed on the database `kn`. New rows: 7 terms, 7 entity classes, 7 labels, one namespace with its label, 6 disjoint pairs. Every other count is unchanged |

Two tests failed in the gates before the final run, both on counts that the new rows change. A new
object has three more references to check, still without a table scan
(`test_identity_reference_check.py`). The fixture history has 21 events
(`test_identity_database.py`). That second count and a deprecated test argument were corrected after
the last `make ci-local`; both files passed again on their own.

## Task review

Not required, the group audit reviews it.

## Handoff

The plan moves from 197 tasks (173 agent, 24 human, 158 CLEAR) to 196 (172 agent, 24 human, 157
CLEAR). `identity-effects-implementation-audit` has no open requirement and is the next agent task. The
change affects the existing `object-identity`, `data-interchange` and `ontology-taxonomy` capabilities.
No new task or human prerequisite is needed. The group audit runs `make ci-release`.
