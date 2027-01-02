# InvenTree moved observations

## Work contract

```markdown
#### inventree-moved-observations

An owner who moves a price or a parameter that KN wrote, or edits a template under an update cursor,
tells KN nothing.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0220](records/0220-inventree-exchange-inventree-partial-edits.md), D-2 and D-3
- Dependencies: Both findings have one cause: an import compares and lists the fields of an observation,
  but not the objects that it refers to. Observed with the scripted instance, each time with the status
  `success`, 0 claims and no report:
  - KN wrote a price break of one supplier part, and the owner moved it to another one. The ledger
    binding has the KN ID of the subject, and the import does not compare it.
  - KN wrote a parameter of one template, and the owner gave it another template of KN with the same
    unit. No ledger row says which template KN gave to a parameter. A template that KN did not write
    is already an edit.
  - With `updated_since`, the owner changed the unit of a template. InvenTree does not change the time
    of its parameters, so the import does not list them and keeps the old unit. This also holds for a
    parameter that the owner entered.
- User-visible outcome: A price or a parameter that its owner moved, and a new name or unit of a
  template, reach KN as one complete reading.
- Scope boundary: The subject and the template of a `parameter`, the subject of a
  `supplier_price_break`, and parameters that an update cursor leaves out after a change of their
  template. No export writes a subject or moves an observation back.
- Data and artifact paths: `src/kn/interchange/inventree/imports/`,
  `src/kn/interchange/inventree/export/`, `tests/integration/test_inventree_partial_edits.py`,
  `tests/integration/test_inventree_edited_limits.py`.
- Execution path: Add the three cases as failing tests. Compare the subject with the binding as of the
  import, so that a rebuild decides the same, and allow for a merge. Record the template that an apply
  gave to a parameter. Read the parameters of a changed template also when the cursor leaves them out,
  within the request budget.
- Acceptance gates: After each move KN has the whole reading for the new object or under the new
  template, and none for the old one. After it is moved back no claim of the observation stays. With
  an update cursor a changed unit reaches every parameter of the template. An object that a merge
  redirected is no edit. A repeated import adds nothing and a rebuild is equal. `make ci`,
  `make test-inventree` and the changed database tests pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

The scripted instance gives every case. An observation is a price break or a parameter. It is moved
when it describes another KN object, or has another template, than KN gave it.

- Order and time:
  - The owner moves a price of KN to another supplier part: the whole price is a claim there and none
    is left at the old one. Moved back, none is left at either.
  - The owner gives a parameter of KN another template of KN, or another part: the same for the value,
    the name, the unit and the details.
  - An observation that is a claim already moves without another change: its claims follow it, also when
    the owner entered it.
  - A limit moves between two turns of its details: no detail stays at the old place.
  - A merge redirects the object of an observation: that is no edit.
  - The owner moves an observation, and a later merge joins both objects: a rebuild decides as the
    import did.
  - With an update cursor the owner changes the unit or the name of a template: every parameter of it
    follows. An import that fails after it read the template leaves that to the next one.
- Recovery: a repeated import adds nothing in each of these states, and a rebuild of the whole history
  is equal. The facts of the old object end with its claims.
- Bad input:
  - The owner moves an observation to an object that KN does not import: its claims end, and the
    report names it as before.
  - A moved price that KN cannot read: reported, and nothing of it stays at the old object.
  - The unit of a template is removed: the claim of the unit ends.
- Scale: a changed template costs one full list of the parameters, in the run that sees the change. An
  import without one sends no further request.
- Outside the scope: no export writes a subject or a template, or moves an observation back.

## Implementation and decisions

Work started from revision `95f1111` with a clean checkout. No dependency was unmet.

- **Place.** `imports/places.py` compares the object of an observation with its binding, and the
  template with `template_key`, a new nullable field of a binding that an apply fills. Both are
  decided as of the import, so a later merge changes no rebuild.
- **Claims follow the object.** The hash of a fragment covers its parent record. The same value at
  another object is a new claim that supersedes the old one. This is a rule of tracking, not of
  InvenTree, and it changes the hashes of every fragment. Local data was rebuilt.
- **Complete reading.** A reading ends each field that it stated before and no longer has. The
  details of a moved parameter end at once and return in their turn, because a list does not return
  them.
- **Cursor.** The digests of the templates are kept in the report of an import. A changed one costs one
  full list of the parameters, within the request budget.
- **Field as a parameter.** A field of an object that KN wrote as a parameter keeps the echo rule of
  fields: moved back, it stays the owner's statement, as in record 0220.
- **Export.** A moved observation is blocked in a plan and left alone by an apply. Without this, the
  binding would put a KN value about the old object onto the new one. KN moves nothing back.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/identity/tracking/delivery.py` | A price or parameter that is a claim already moves and nothing else changes. Expected: its claims follow. Observed with a database: 0 new claims, and the old ones stay at the old object. Root cause: the hash of a reading left out the record that it describes, so the delivery counted as unchanged. | Fixed: the hash covers the parent. `test_a_fragment_that_moves_to_another_parent_states_its_reading_again` and `test_a_price_of_the_owner_follows_its_offer` |
| D-2, `src/kn/engine/loader.py` | A claim is superseded by one about another object. Expected: the facts of both objects are refreshed. Observed with a database: the old object keeps a current fact. Root cause: only the objects of new claims were refreshed. | Fixed: `superseded_subjects` adds the old ones. With that line taken out, both price tests fail |
| D-3, `src/kn/interchange/inventree/imports/echo.py`, `src/kn/identity/state.py` | The owner changes a reference that KN wrote, and both objects are merged later. Expected: a rebuild keeps the claim. Found by reading: the echo check resolved a KN ID with the merges of today. `State.resolve` with a position also took the event at that position, which an import right before it had not seen; a rebuild then failed with `a source version was delivered again with different content`. | Fixed: both resolve as of the import. `test_only_a_merge_before_the_import_joins_two_objects`, `test_long_redirect_chain_resolves_without_recursion` and `test_a_merge_moves_no_price_and_keeps_the_move_before_it` |
| D-4, `src/kn/interchange/inventree/imports/claims.py` | The owner clears the unit of a template, or gives a parameter a template that stands for a field of the object. Expected: what the reading no longer has ends. Observed: the old unit or value stays a claim. Root cause: an absent field was not stated as empty. | Fixed: `_complete`. `test_a_changed_template_reaches_every_parameter_that_the_cursor_leaves_out` and `test_a_field_of_an_object_that_kn_wrote_as_a_parameter_follows_the_parameter` |
| D-5, `src/kn/interchange/inventree/imports/claims.py` | An observation moves to an object that KN does not have, or its price cannot be read there. Expected: nothing stays at the old object. Observed: the old claims stay. Root cause: a skipped observation said nothing about its earlier claims. | Fixed: `_lost` and `_ended`. `test_nothing_of_a_moved_price_stays_when_kn_cannot_place_it` |
| D-6, `src/kn/interchange/inventree/export/build.py`, `stale.py` | The owner moves a price or a parameter of KN, and KN then has a new value for the old object. Expected: KN leaves the moved one alone. Found by reading: the binding still named it, so the plan would write the value about the old object onto the new one, also when it moved between plan and apply. Root cause: that of the task, in the export. | Fixed: a plan blocks it and an apply lists it under `changed`. `test_a_moved_observation_keeps_what_its_owner_made_of_it`, before and after the plan |

## Acceptance evidence

Status: accepted.

- On the code before the change 9 of the 11 database cases failed. The other two were a merge, which
  guards behavior that stays, and the failed import, whose parameter was read in the turn of its details
  all the same. The second one now uses a parameter that the owner entered. With the cursor change taken
  out, it and the case of the changed template fail.
- `tests/integration/test_inventree_moved_observations.py` shows each move, the way back, the merges
  and the cursor, with a repeated import and a rebuild.
- `test_moved_observations.py` shows that a plan and an apply leave a moved observation alone, and that
  an apply records the template. `test_import_places.py` shows what a later merge does not change.
  `test_observation_bindings.py` shows which bindings refuse a template.
- The first runs of `make ci` and `make ci-task` failed in the static checks: the inventory of
  hashes had a moved function and a second hash to add, and `ClaimBuilder._parameters` was too
  complex. Both are fixed, and every gate below ran after that.
- One run of `make ci` beside `make test-inventree` failed: `contract compile --check` in
  `test_cli_golden_paths` took more than its 30 seconds. The test passes alone in 18 seconds. The
  gate was repeated without other work on the computer.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 3,226 unit tests |
| `make ci-task` | Passed: 3,281 tests, 55 of them with a database, and the 33 InvenTree tests |
| `make test-inventree` | Passed: 33 tests on the disposable stack, none skipped |
| Every `tests/integration/test_inventree_*.py` and `test_exchange*.py`, and the tracked claims, stated observations, withdrawal rebuild and late claims | Passed: 192 tests |
| `make db-rebuild`, `make db-verify` | Passed: the local database has the new contract |

`make ci-local` did not run, because the task does not name it. `make ci-release` belongs to the group
audit and did not run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 195 tasks, 171 agent and 24 human, with 156 CLEAR and 12 from discovered work. After: 194
  tasks, 170 agent and 24 human, with 155 CLEAR and 11 from discovered work.
- `documented-limits-implementation-audit` no longer requires a task and is the next one.
- Affected: `inventree-exchange`, `data-interchange` for `template_key`, and `object-identity` for
  D-1 and D-2. Registry status and human prerequisites are unchanged.
