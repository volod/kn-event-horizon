# InvenTree parameter templates

## Work contract

```markdown
#### inventree-parameter-templates

A parameter whose template name the owner already uses, or that has two readings on one object, ends
an apply.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0205](records/0205-inventree-exchange-inventree-parameter-details.md), D-2,
  D-3 and D-7
- Dependencies: The plan does not know two rules of InvenTree 1.7.6. A template name is unique, and an
  object has one parameter for each template. Observed:
  - The test stack refuses a second template with the name of an existing one, and a second parameter
    with the same template and object. Both answers are HTTP 400, which ends an apply.
  - The planner never looks for a template of the owner. By the code, the `NOT_OURS` block for it in
    `export/build.py` is not reached.
  - InvenTree compares template names without case (`ParameterTemplate.validate_unique` in 1.7.6).
  - The same happens when the owner deletes a template of KN and enters one with its name and another
    unit or model type ([record 0209](records/0209-inventree-exchange-inventree-gone-observations.md),
    D-4). One with the same name, unit and model type is bound.
  - A limit and a range of one field on one company, with different conditions, are two creates with
    one template. The scripted write site accepts both.
  - When `parameter.field_id` names the template, `parameter.native_name` is not sent, and neither the
    plan nor the loss report says so.
- User-visible outcome: A plan never lists a template or a parameter that InvenTree refuses. Each
  reading that has no place is blocked with its reason, and a name that is not sent is a stated loss.
- Scope boundary: Creates of `parameter_template` and `parameter`, and the report of
  `parameter.native_name`. No write to a template of the owner and no new template names.
- Data and artifact paths: `src/kn/interchange/inventree/export/`,
  `interchange/inventree/profiles/api-570.yaml`, `tests/interchange/inventree/`.
- Execution path: Let the scripted write site refuse both duplicates, and add the cases as failing tests.
  Then settle which reading takes
  the one place, and let the plan block the others.
- Acceptance gates: An owner's template with the same name, also in place of a deleted one of KN and
  in another case, and two readings of one parameter end no apply, and the plan names each reading
  that is left out. The chosen reading is the same in each plan. The report states what happens to
  the native name. A second plan writes nothing. `make ci` and `make test-inventree` pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

Tests are in `tests/interchange/inventree/test_parameter_places.py` unless another file is named.

- Order and time:
  - The owner has a template with the name that KN needs, also in another case: its readings are blocked,
    every other object is written, and the template of the owner stays as it is.
  - The owner deleted a template of KN and entered one with its name and another unit, model type or
    list of choices: blocked. An equal one is bound (`test_gone_observations.py`).
  - Two names of KN differ only in case: one template is created, and the other name is blocked, in the
    first plan and in each later one. A name whose create has begun goes first.
  - A limit and a range of one field on one object: one is written, and the other one is blocked.
    The order of the readings in the snapshot does not matter.
  - A reading that would go first arrives after another one has the place: the place does not change.
  - The owner entered the parameter on an object that KN has no parameter for: it stays, and the
    reading of KN is blocked.
- Recovery:
  - An apply stops after the create of a template or a parameter, before the binding. A new plan does
    not take that object for one of the owner, and resumes with one object.
  - The chosen parameter was deleted: the same reading returns.
- Bad input:
  - A name, unit or value longer than InvenTree accepts is blocked.
  - The reading that would go first has no value or a value that does not fit the unit: the next one
    takes the place.
  - A blocked offer parameter creates no supplier part.
- Scale: the plan compares with the lists that it already reads, by key. It sends no more requests.

## Implementation and decisions

- **The rules** are in `export/unique.py`. They were read in the models of the pinned image and
  checked on the test stack: a template name is unique without case, a parameter is unique for its
  template, model and object, and a name, unit and value have a longest length. A different model
  type of the template is not refused.
- **Which reading takes the place.** The one that is bound, or whose create an apply has begun,
  keeps it. Otherwise a value goes before a recommended range, and that before an absolute maximum:
  InvenTree shows the value alone, so a limit in its place misleads the most. Then a reading without
  conditions goes first, and then the series decides, which does not change with the value.
- **A template of the owner is blocked, not used.** The scope excludes a write to it, and the adapter
  profile writes only parameters of templates that KN created.
- **A stopped create.** The plan now reads the create log. Without it, the template or parameter
  that a stopped apply left behind would look like one of the owner, and stay blocked for good.
- **A template is known only after its parameters**, so the plan is built again when InvenTree would
  refuse one. Then no supplier part is created for a parameter that is blocked.
- **The native name** is a partial loss in the adapter profile: the field has a carrier and a reason.
- The `NOT_OURS` block and the search of a template by its natural key were never reached and are gone.
- No table, contract or journal format changed, so no database was rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/inventree/export/http.py` | A template with the unit `VAC`. The test stack answers HTTP 400, which ends the apply, and each repeat stops there. Expected: the other objects are written, and the refused one is named. By the models, added choices, the setting `unique` and a plugin do the same, and so does a template that the owner enters after the plan. Root cause: apply treats an answer about one object as the end of the run, and a plan cannot know every rule of the owner's instance. | Planned: `inventree-refused-objects`. After a refused object every other one is written and the refused one is named |
| D-2, `src/kn/interchange/inventree/export/creates.py` | A stop cut off the last line of the create log. The next record was joined to it, so neither was readable. After a lost reply that create would be sent twice. Found by a test that reads such a log. Root cause: the writer supposed that the file ends with a complete line. | Fixed: a record starts on a line of its own. `test_a_line_that_a_stop_cut_off_hides_no_other_create` failed before |
| D-3, `src/kn/interchange/inventree/export/build.py` | A name above 100, a unit above 25 or a value above 500 characters was planned, and InvenTree refuses it with HTTP 400. The name and the unit were seen on the test stack, the value was read in the models. Root cause: that of this task, the plan did not know a rule of InvenTree. | Fixed: blocked with the field. `test_a_template_text_that_is_too_long_is_blocked` and `test_a_reading_that_cannot_be_written_takes_no_place` |
| D-4, `src/kn/interchange/inventree/export/choose.py` | An object field that is kept as a parameter, such as `organization.country`, and an observation without conditions that names the same field have the same series, so both used one binding. Root cause: that of this task. | Fixed: they share one place, and the object field goes first. `test_a_field_of_the_object_and_an_observation_of_it_share_one_place` |
| D-5, `tests/interchange/inventree/write_site.py` | A failure planted for `POST /api/parameter/` also met the create of a template, because the path was compared by its start. A test could stop at the wrong create. | Fixed: a planted create names the exact endpoint. `test_a_new_plan_takes_what_a_stopped_create_made` depends on it |

## Acceptance evidence

Status: accepted.

- On the code before the change the new cases failed: each apply with a taken name or a second reading
  ended with `payload_invalid` and HTTP 400, or the plan named no reading that it left out.
- `test_a_template_name_of_the_owner_blocks_its_readings_alone` and
  `test_another_template_in_place_of_a_deleted_one_blocks_the_reading` cover a name of the owner, in
  another case and in place of a deleted template of KN. The other objects are written.
- `test_one_reading_takes_the_place_and_the_others_are_named` tries every order of four readings: the
  same one is chosen, the next plan writes nothing, and it still names the other three.
- `test_a_plan_from_the_entry_point_knows_the_template_that_a_stopped_apply_left` runs the plan and apply
  functions of the command over the scripted instance.
- `test_the_report_says_when_the_native_name_is_not_sent` checks the loss report and the plan.
- `test_a_live_name_of_the_owner_and_a_second_reading_end_no_apply` shows the same on InvenTree 1.7.6,
  and that it refuses what the scripted instance refuses, except for the length of a value, which was
  read in the models.
- Each of 29 guards was taken out in a copy. A test then failed for 26. Without the check of a
  refused template the plan does not end. One guard could not be reached and was removed. The order
  by series in `by_preference` repeats that of `groups_of`, so its removal changes nothing.
- `make ci`: passed, 5408 tests. `make ci-task`: passed, 5448 tests, and then `make test-inventree`
  as its adapter gate: passed, 31 tests, none skipped.
- `make ci-local` and `make ci-release` did not run. The task does not name them, and the group audit
  runs them. No local database needed a rebuild.

## Task review

Not required, the group audit reviews it.

## Handoff

Nothing remains in this task. The plan has 198 tasks before and after, 174 agent and 24 human, with 159
CLEAR and 15 from discovered work: this one left, and `inventree-refused-objects` came from D-1. The
group audit requires it instead of this task. Affected: `inventree-exchange`. No registry status changed.
