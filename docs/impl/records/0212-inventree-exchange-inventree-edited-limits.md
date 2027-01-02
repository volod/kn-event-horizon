# InvenTree edited limits

## Work contract

```markdown
#### inventree-edited-limits

An owner corrects the value of a limit in InvenTree, and KN then holds it as a plain value.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0205](records/0205-inventree-exchange-inventree-parameter-details.md), D-6
- Dependencies: The owner chose a task of its own for this. Observed: KN wrote `10000` with the
  qualifier `absolute_maximum`, and the owner changed the value to `12000`. The import claims the value,
  its name and its unit. The qualifier and the conditions beside it equal KN's last write, so they are
  echoes and give no claim. The next plan lists the edit as a conflict.
- User-visible outcome: A value that the owner changed keeps the qualifier, conditions and limits that
  InvenTree shows beside it.
- Scope boundary: The details of a parameter whose value is a claim of the owner. The echo rule stays
  for every other field, and for a parameter that the owner did not change.
- Data and artifact paths: `docs/design/spec.md`, `src/kn/interchange/inventree/imports/`,
  `tests/interchange/inventree/`, `tests/integration/test_inventree_parameter_details.py`.
- Execution path: State the exception in the echo rule of the specification. Add the observed case as
  a failing test. Then settle how an import knows the details when their turn comes in a later run than
  the changed value.
- Acceptance gates: After the edit the observation of the owner has the new value with the qualifier
  and the conditions. An unchanged parameter still gives no claim. When the owner sets KN's value
  back, no detail stays behind as an owner claim. A repeated import adds nothing and a rebuild is
  equal. `make ci`, `make test-inventree` and the changed database tests pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

The scripted instance gives every case. A detail is a field that KN keeps in the metadata of a parameter.
"KN's value" is what reads as a last write of KN.

- Order and time:
  - The owner changes the value: it is a claim with every detail beside it.
  - The turn of the details comes in a later run than the changed value: they join it then.
  - The owner sets KN's value back: the value and each detail that is KN's stop being claims. When the
    turn of the details comes later, no value stands beside them until then.
  - The owner changes the value again after that: it is a claim with the details again.
  - KN writes its value over a rejected edit: the same as a value that the owner set back.
  - The owner changes the value and one detail, and sets only the value back: that detail stays.
- Recovery:
  - A repeated import adds nothing in each of these states, and a rebuild is equal.
- Bad input:
  - A detail with a value of another type beside a changed value is reported, and the others are claims.
  - A parameter with an empty value has no value to qualify, so KN's details give no claim.
- Scale:
  - The rule needs no request of its own. A parameter that an update cursor leaves out is read once,
    as before.
- Outside the exception:
  - A parameter that the owner did not change gives no claim.
  - A value that is set back on a parameter without details of KN stays a claim.

## Implementation and decisions

- The value that InvenTree lists decides in each import what the details are. It is in every import that
  reads the details, also when it changed in an earlier run. No state and no request was added.
- A read of fields has a rule for what KN wrote: `echo` as before, `claim` beside a changed value, and
  `end` when the value is KN's. `end` empties what the record stated once, and is an echo otherwise.
- The owner decided that a set-back ends the whole reading, also its value. Withdrawing only the details
  would leave a plain `10000` of the owner beside KN's limit, which is the defect of this task. The
  exception in the specification therefore names the value too. It holds only for a parameter for which
  KN wrote a detail.
- The owner decided that details wait for the turn of their parameter. Until then KN has the new value
  without them, within the runs that `metadata_reads.runs` states. Reading changed parameters first
  would close the interval, and add logic to the acquisition and the position of the turns.
- A detail that the owner edited and set back ends as well. Its earlier claims do not tell whether
  it was an edit or stood beside a changed value.
- The test helper of the details now writes the value as an apply does, before an import reads the
  parameter. The earlier one let the owner enter the value first, which hid D-1.
- No table, contract or journal format changed, so no database was rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/inventree/imports/` | The owner changes only the qualifier of a limit that KN wrote. Expected: one complete reading. Observed with a database: the qualifier without a value, a name or a unit, because those are echoes. Root cause: an observation is one reading, and the echo rule decides each field alone. | Planned: `inventree-partial-edits`. The observation has the value, the name, the unit and every detail |
| D-2, `src/kn/interchange/inventree/imports/claims.py` | KN wrote `compliance.rohs_status` as a parameter of a manufacturer part. Expected: an echo. Observed: `_carried_field` never compared it with KN's write, so KN's value came back with the rank of the owner. Root cause: the write has the field `parameter.raw_value` and the claim has another one. | Fixed: `test_a_field_of_an_object_that_kn_wrote_as_a_parameter_is_an_echo` failed before and passes. A set-back value stays a claim, as for a native field |
| D-3, `src/kn/interchange/inventree/imports/claims.py` | KN wrote a price break for the quantity 1, and the owner changed the quantity to 77. Expected: the price for 77. Observed with a database: status `success`, 0 claims and no report, because the price is an echo. Root cause: that of D-1. | Planned: `inventree-partial-edits`. KN has the price with the new quantity or currency |

## Acceptance evidence

Status: accepted.

- On the code before the change three of the five cases in `tests/integration/test_inventree_edited_limits.py`
  failed, because the changed value stood without its details. The other two guard behavior that stays:
  an empty value, and a value without details that is set back.
- The same file shows each gate with a database: the edited value with the qualifier and the conditions,
  no claim for an unchanged parameter, nothing left after a set-back, a turn in a later run, and after
  each state a repeated import and a rebuild that add nothing.
- Each of 10 guards was taken out in a complete copy, and a test then failed, while the unchanged copy
  passed.
- `make ci`: passed, 5408 tests. `make ci-task`: passed, 5456 tests, with the changed database tests.
  A first `make ci-task` stopped at the complexity limit, and `_parameter` and `read` were split.
- `make test-inventree`: passed, 31 tests, none skipped.
- `make test-integration` with every `tests/integration/test_inventree_*.py`: passed, 94 tests. It ran
  on the final code, because `make ci-task` selects only some of these files.
- `make ci-local` and `make ci-release` did not run. The task does not name them, and the group audit
  runs `make ci-release`.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 198 tasks, 174 agent and 24 human, with 159 CLEAR and 15 from discovered work. After: the same
  counts. One task was accepted and `inventree-partial-edits` was added.
- The group audit requires `inventree-partial-edits` instead of this task.
- Affected: `inventree-exchange`. Registry status and human prerequisites are unchanged.
