# InvenTree partial edits

## Work contract

```markdown
#### inventree-partial-edits

An owner who edits only one part of a price or of a parameter that KN wrote gives KN a fragment of
it, or nothing.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0212](records/0212-inventree-exchange-inventree-edited-limits.md), D-1 and D-3
- Dependencies: Both findings have one cause: an observation is one reading, and the echo rule decides
  each field alone. The exception in the echo rule covers only a changed value of a parameter. Observed:
  - KN wrote `10000` with the qualifier `absolute_maximum`, and the owner changed only the qualifier.
    KN then holds the new qualifier without a value, a name or a unit, because those are echoes.
  - KN wrote a price break for the quantity 1, and the owner changed the quantity to 77. The price
    is an echo, so `_fragment` in `imports/claims.py` returns nothing. The import has the status
    `success`, 0 claims and no report.
- User-visible outcome: An owner's edit of any part of a price or a parameter reaches KN as one complete
  reading.
- Scope boundary: Observations of `parameter` and `supplier_price_break` that KN wrote. The echo rule
  stays for the fields of objects, and for an observation that the owner did not change.
- Data and artifact paths: `docs/design/spec.md`, `src/kn/interchange/inventree/imports/`,
  `tests/integration/test_inventree_edited_limits.py`,
  `tests/integration/test_inventree_parameter_details.py`.
- Execution path: List each part that an owner can edit and set back with the promised result. Widen
  the exception in the specification from the value to the whole observation. Add both cases as
  failing tests. A changed detail is read in the turn of the parameter, so settle how a later import
  without that turn still knows that the value belongs to it.
- Acceptance gates: After an edit of only a detail, the observation of the owner has the value, the
  name, the unit and every detail. After an edit of only the quantity or the currency of a price
  break, KN has the price with the new condition. When the owner sets KN's part back, no claim of
  the observation stays. An unchanged observation gives no claim. A repeated import adds nothing and
  a rebuild is equal. `make ci`, `make test-inventree` and the changed database tests pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

The scripted instance gives every case. A part is KN's when it reads as a last write of KN.

- Order and time:
  - The owner changes the quantity, the currency or the price of a price break: the whole price is a
    claim. Set back, nothing of it is.
  - The owner changes, adds or removes a detail: the value, name, unit and every detail that is left
    are claims in the turn of the parameter. Set back, nothing is.
  - The owner changes the name or the unit of the template: the same, in the next import.
  - An import without the turn of the parameter keeps the value beside an edited detail, also when the
    owner removed every detail and then changes the value.
  - A value that is set back stays with its details until their turn, which ends both.
  - A value that is edited and set back between two turns leaves nothing. The earlier turn says nothing
    about the details since.
- Recovery: a repeated import adds nothing in each of these states, and a rebuild of the whole history
  is equal.
- Bad input:
  - A detail or a quantity that KN cannot read is reported. The limit is a claim without it, and the
    price is left out.
  - A parameter with an empty value takes no detail with it, as before.
- Scale: no request was added. An import reads the history of two records for each parameter of KN
  without an edit, and none more for a parameter of the owner.
- Outside the exception: the echo rule of the fields of objects, also of a field that KN wrote as a
  parameter.

## Implementation and decisions

Work started from revision `96c831b` with a clean checkout. No dependency was unmet.

- `imports/edits.py` holds the one rule for both resources: an observation is the owner's when any
  part differs from what KN left there, and KN's otherwise. `StatementBuilder.observe` then gives
  all of it or ends all of it. The special cases of a changed value and of a parameter with details
  are gone.
- **How an import without the turn knows.** The identity journal already tells. A turn without an edit
  ends the value together with the details, so a value that is a claim since before the last turn stood
  in an edited parameter then. No state, request, table or journal format was added.
- **A set-back value waits for the turn.** Before, its claim ended at once and the details stayed without
  a value until their turn. Now the limit stays whole and ends as a whole.
- **Every parameter of KN ends on a set-back**, also one without details. Before, such a value
  stayed a claim of the owner. The gate names every observation that KN wrote.
- **A part that KN did not write counts as the owner's.** An apply writes each part of an object
  that it creates, so only an apply that stopped within one object leaves a gap. Its repeat closes
  it.
- The test helper now writes the template of a parameter too, as an apply does.
- No contract or database format changed, so no local database was rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/export/observations.py` | A vendor states the same price under the same conditions as the instance, and the owner changes the price and sets it back. Expected: KN has the price of the vendor again. Observed with a database: no price, because the emptied statement of the instance is newer and stood for both sources. A plan and a package then lack KN's own value. Root cause: one record was emptied for every source, while the canonical facts leave an emptied claim out. | Fixed: a source empties only what it stated itself. `test_a_price_that_is_set_back_leaves_the_same_price_of_a_vendor` failed before, and `test_a_source_empties_only_what_it_stated_itself` checks the rule |
| D-2, `src/kn/interchange/inventree/imports/edits.py` | The owner moves a price break of KN to another supplier part, or gives a parameter of KN another template of KN. Expected: the reading reaches KN for the new object or name. Observed with a database: status `success`, 0 claims, no report. Root cause: an import does not compare what an observation refers to, and no ledger row names the template of a parameter. | Planned: `inventree-moved-observations`. After a move KN has the whole reading at the new place and none at the old one |
| D-3, `src/kn/interchange/inventree/imports/acquire.py` | With `updated_since`, the owner changes the unit of a template. Expected: its parameters have the new unit. Observed with a database: status `success`, 0 claims, and the old unit stays, also for a parameter that the owner entered. Root cause: that of D-2. InvenTree does not change the time of the parameters, so the list leaves them out. | Planned: `inventree-moved-observations`. With an update cursor a changed unit reaches every parameter of the template |

## Acceptance evidence

Status: accepted.

- On the code before the change 17 cases failed: each edited part of a price break and of a limit, the
  turns, the set-back without details, the price of a vendor and the rule for an emptied source.
- `tests/integration/test_inventree_partial_edits.py` shows each part of a price edited and set
  back, and a quantity that KN cannot read. `tests/integration/test_inventree_edited_limits.py`
  shows the same for the value, the name, the unit and a detail that is changed, added, removed or
  unreadable, and between two turns. Each ends with a repeated import and a rebuild of its whole
  history.
- The cases that the old code passes guard behavior that stays. Two guards were taken out in a copy,
  the order of the turn and the edit and the empty value, and a test then failed for each. The first
  one passed at first, so its test got an earlier turn in the history.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 3,213 unit tests |
| `make test-inventree` | Passed: 33 tests on the disposable stack, none skipped |
| `make ci-task` | Passed: 3,274 tests, 61 of them with a database |
| Every other `tests/integration/test_inventree_*.py`, and the export of stated, withdrawn and set fields | Passed: 92 tests |

After `make ci` and `make test-inventree` only a test and this record changed. `make ci-local` did
not run, because the task does not name it. `make ci-release` belongs to the group audit and did not
run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 195 tasks, 171 agent and 24 human, with 156 CLEAR and 12 from discovered work. After: the same
  counts. One task was accepted and `inventree-moved-observations` was added.
- The group audit requires `inventree-moved-observations` instead of this task.
- Affected: `inventree-exchange`, and `data-interchange` for D-1. Registry status and human prerequisites
  are unchanged.
