# InvenTree parameter details

## Work contract

```markdown
#### inventree-parameter-details

A limit such as "at most 5 V" reaches InvenTree as the plain value 5 V, and no report says so.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0195](records/0195-inventree-exchange-inventree-read-corrections.md), D-6
- Dependencies: Observed:
  - The [design](../design/integrations/inventree.md) puts the qualifier, conditions and limits of a
    parameter into its metadata. The adapter profile `api-570.yaml` lists nine `parameter.*` fields
    there, and `kn inventree profile` reports them as `metadata` and written.
  - `_observation_fields` in `export/choose.py` sends only the native fields of an observation, and the
    plan does not list the others as left out. The import does not read the metadata of a parameter
    either.
- User-visible outcome: InvenTree holds each parameter detail that the loss report names, or the plan
  and the loss report both name it as lost.
- Scope boundary: The nine `parameter.*` metadata fields. No other resource, and no new interchange
  field. A detail that only KN derives, such as `parameter.conversion_rule`, may become a stated loss.
- Data and artifact paths: `src/kn/interchange/inventree/export/`,
  `src/kn/interchange/inventree/imports/carried.py`, `interchange/inventree/profiles/api-570.yaml`,
  `tests/interchange/inventree/`.
- Execution path: Add the failing case: an observation with a limit qualifier and conditions in the
  scripted write site. Write each detail that a reader needs to the metadata of the parameter, read it
  back in the turns of the import, and move the others to `losses` with a reason. Correct the counts.
- Acceptance gates: A limit, a condition set and a range survive an export and an import, and KN's own
  values are echoes. No field is reported as written that an apply does not send. A second plan writes
  nothing. `make ci` and `make test-inventree` pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

The scripted instances give every case. A detail is a field that KN keeps in the metadata of a parameter.

- Order and time:
  - A limit with conditions and a range is created with its details. A second plan writes nothing.
  - A KN value changes later: only that detail is updated, also for a series that is a digest.
  - The owner edits a detail before or after a plan: it stays, and the next plan lists a conflict.
  - The owner edits a detail and an import reads it: it is a claim beside the value of the parameter.
    The next plan creates no second parameter for it. The same holds for an edited value or price.
- Recovery:
  - An apply that stops between two details resumes and sends each one once.
  - What KN wrote is an echo in the import. A repeated import and a rebuild add nothing.
- Bad input:
  - A detail with a value of another type is reported and changes nothing.
  - Numbers inside a condition set keep their value in both directions. An empty set is a value.
  - Metadata whose `fields` is no object does not stop a plan.
  - A detail that the audience may not receive is counted, and is not in the plan.
  - A detail is not checked against the unit of the template. Only the value is.
- Scale:
  - Only parameters with a detail that KN wrote take turns in the import, so the other parameters do
    not delay an edit in the metadata of a part.
  - With an update cursor, a parameter that the list leaves out needs a second request. It counts
    against the share of the budget, and the stated number of runs covers it.
  - A plan reads the metadata of a parameter only when a KN value changed.

## Implementation and decisions

- Eight details are written to the metadata of the parameter, each as a field of its own with a receipt.
  `parameter.conversion_rule` is a stated loss: KN derives it from the two units.
- `export/grouping.py` groups the values of one object for the planner and for the choice of what to
  read, so both use the same series.
- An import reads the metadata of a parameter only when KN wrote a detail there. Reading every parameter
  would delay the edits in the metadata of parts. With an update cursor an unlisted parameter needs a
  second request, which the share and the stated number of runs count.
- A detail that an owner edited carries the condition `parameter` of the value, so both are one
  observation.
- Numbers in a condition set stay JSON numbers and compare by value. Text would change their type.
- The owner chose a task of its own for D-6, because it changes the echo rule of the specification.
- No table, contract or journal format changed, so no database was rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/inventree/export/build.py` | An import read a parameter or a price from InvenTree, for example an owner's edit. Expected: nothing to create. Observed: the plan listed a second parameter with the same template and object, and the scripted instance created it. InvenTree refuses it with HTTP 400, seen on the test stack. Root cause: only the ledger decided what is new, and an import binds no observation. | Fixed: an observation that KN knows only from this instance is not planned. `test_what_this_instance_stated_is_not_created_again` for a value, details and a price |
| D-2, same path | The owner has a template with the name that KN needs. Expected: used or blocked. By the code, the planner never looks for it and lists a create. The test stack refuses the name with HTTP 400. Root cause: the plan does not know that a template name is unique. | Planned: `inventree-parameter-templates`. An owner's template with the same name ends no apply |
| D-3, `src/kn/interchange/inventree/export/parameters.py` | `parameter.field_id` names the template, so a different `parameter.native_name` is not sent. By the code, neither the plan nor the loss report says so. | Planned: `inventree-parameter-templates`. The report states what happens to the native name |
| D-4, `src/kn/interchange/inventree/export/remote.py` | The key `fields` in the metadata of an object is not an object. Expected: no value there. Observed: the plan failed. | Fixed: `test_metadata_without_a_field_object_does_not_stop_a_plan` |
| D-5, `src/kn/interchange/inventree/export/http.py` | A write of one metadata field sent the whole stored metadata back, with its decimal numbers as text. A condition `298.15` became `"298.15"`, and so would a number of a plugin. Root cause: the call repeated keys that InvenTree merges anyway. | Fixed: a write sends only the key of KN, with numbers. `test_what_others_keep_in_the_metadata_stays_as_it_is` |
| D-6, `src/kn/interchange/inventree/imports/` | The owner changes only the value of a limit. The qualifier beside it is an echo, so the observation of the owner is a plain value. Shown with a database. Root cause: the echo rule treats each field alone. | Planned: `inventree-edited-limits`. The new value keeps the qualifier and the conditions |
| D-7, `src/kn/interchange/inventree/export/build.py` | A limit and a range of one field on one company are two creates with one template. The scripted instance accepts both, and the test stack refuses a second parameter of a template and object. Same root cause as D-2: a rule of uniqueness that the plan does not know. | Planned: `inventree-parameter-templates`. Two readings of one parameter end no apply |

## Acceptance evidence

Status: accepted.

- On the code before the change 15 cases of `tests/interchange/inventree/test_parameter_details.py` failed,
  because no detail was sent and an imported value was planned as a new parameter.
- The same file holds the export: a limit, a condition set and a range reach the metadata, a second plan
  writes nothing, and each field that the loss report calls written is sent.
- `tests/integration/test_inventree_parameter_details.py` holds the import with a database: the
  details of KN are echoes, an owner's edits join the value of the parameter, and a repeated import
  and a rebuild add nothing. One case uses an update cursor.
- `test_live_parameter_details_read_back_and_a_second_plan_writes_nothing` shows the same export on
  InvenTree 1.7.6, with the numbers of a condition set unchanged.
- Each of 15 guards was taken out in a complete copy, and a test then failed, while the unchanged copy
  passed. A first attempt used an incomplete copy, in which every test failed. The repeat showed three
  guards without a test, and they have one now.
- `make ci`: passed, 5252 tests. `make ci-task`: passed, 5294 tests, of which 42 use a service, and then
  `make test-inventree` as its adapter gate: passed, 28 tests, none skipped.
- Earlier runs of both gates stopped at the complexity limit. A test and `_turn` in `acquire.py` were
  split, without a change of an assertion.
- `make test-integration` with every InvenTree and exchange file under `tests/integration/`: passed,
  90 tests. It ran beside the final `make ci-task`, because that gate selects only some of these
  files.
- `make ci-local` and `make ci-release` did not run. The task does not name them, and the group audit
  runs them.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 199 tasks, 175 agent and 24 human, with 160 CLEAR and 16 from discovered work. After: 200 tasks,
  176 agent and 24 human, with 161 CLEAR and 17 from discovered work. One task was accepted and two
  were added.
- The group audit requires `inventree-parameter-templates` and `inventree-edited-limits` instead of this
  task, because both defects break a promise that the group checks.
- Affected: `inventree-exchange`. Registry status and human prerequisites are unchanged.
