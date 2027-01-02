# InvenTree objects that are refused

## Work contract

```markdown
#### inventree-refused-objects

One object that InvenTree refuses ends an apply, and the objects after it are never written.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0211](records/0211-inventree-exchange-inventree-parameter-templates.md), D-1
- Dependencies: An HTTP 400 is an answer about one object, and apply treats it as the end of the run
  (`export/http.py`, `_submit`). The plan knows only some rules of InvenTree. Observed:
  - The test stack refuses a template with the unit `VAC` with HTTP 400. InvenTree checks a unit against
    its own registry, which the owner can extend, so a plan cannot know every unit.
  - By the models of 1.7.6 it also refuses a value of a KN template to which the owner added choices
    or the setting `unique`, and what a validation plugin refuses.
  - The owner can enter a template or a parameter between the plan and its apply. The create is then
    refused, and only a new plan blocks it.
  - Each repeat stops at the same object. A locked part answers 400 too.
- User-visible outcome: An apply writes every object that InvenTree accepts, and names each one that
  it refused.
- Scope boundary: HTTP 400 for the create or the update of one object. An answer about the access, the
  budget or the network still ends the run. No retry with another value.
- Data and artifact paths: `src/kn/interchange/inventree/export/`, `src/kn/i18n/`,
  `tests/interchange/inventree/`.
- Execution path: Add the observed cases to the scripted write site as failing tests. Leave the refused
  object out like one that is gone (`gone.py`), with every object that refers to it, and report it with
  the fields that InvenTree names, without their values.
- Acceptance gates: After a refused template, parameter, value and locked part every other object is
  written, and the command and its JSON output name the refused ones. A create that was refused is not
  taken for one that may have landed. A repeated apply sends no write twice. `make ci` and
  `make test-inventree` pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

A refusal is HTTP 400 with a JSON answer to the create or the update of one object.

- Order and time:
  - The owner enters a template or a parameter between the plan and its apply. The create is refused
    and named, every other object is written, and the next plan blocks the reading.
  - InvenTree refuses a company that parts name. The parts, offers and prices of it are left out and
    listed, and the objects of another company are written.
  - InvenTree refuses the new value of a parameter. Its new details are not written beside the old value.
  - After a refused update the owner edits the field. A repeated apply keeps the edit.
- Recovery:
  - A repeated apply of the same plan sends nothing that InvenTree accepted. It tries a refused object
    again, names it again while it is refused, and writes it when the owner has removed the reason.
  - A refused create is not in the create log as one that may have landed, in this plan and in the next
    one. One that was sent before without an answer still is.
  - A refused create that replaces a deleted object ends the old binding once, and returns later.
  - The apply stops between a refused update and its read-back. The repeat tries the update again.
  - A binding write in the metadata is refused after the create landed. The object is found again and
    not created twice, and what refers to it is left out.
- Bad input:
  - The answer names unknown fields, no field, or holds the refused value. Only field names are reported.
  - HTTP 400 without a JSON answer, as a proxy sends it, still ends the apply, and so do 401, 403, 409,
    429 and 5xx answers.
- Scale: A refused object costs no more requests than the plan estimates. The create log is read once
  for each object and written field, as the journal is.

## Implementation and decisions

Work started from revision `64bb227` with a clean checkout. No dependency was unmet.

- `export/refused.py` holds the rules: which fields an answer names, and what is left out with a
  refused object. `http.py` tells a refusal from the other failures by HTTP 400 with a JSON answer.
  A page of a proxy is no answer about an object and still ends the apply.
- **What is left out with a refused object.** A create leaves out everything that names it. After a
  refused update the object is still there, so what names it is written, because the promised
  outcome is every object that InvenTree accepts. A new parameter of a template is the exception:
  its value would be read in the old unit.
- **A repeated apply tries a refused object again.** The gate says that a repeat sends no write
  twice. It is read as no write that InvenTree accepted. Without the second try an unchanged plan
  could never write the object: the same inputs give the same plan ID, so a new plan would not help
  either after the owner has added the unit.
- **A refused create** closes its record in the create log. Otherwise the next plan would take a template
  of the owner for the one that KN made.
- **A refused update** has an intent in the ledger, which never sends an operation twice. The
  refusal is recorded in the create log by its operation, then the read-back gives the receipt
  `read_back_differs`. The next try cites that receipt and is a new operation, as it already is in a
  new plan. A write that InvenTree accepted and did not keep is still not sent again by the same
  plan.
- **Order of the fields of an object.** The role flags go first and the metadata last, and a refusal
  ends the object. Before, the fields went by their ID, so new conditions would have been written beside
  the old value of a parameter.
- Only the names of fields are reported. The text of InvenTree can repeat a value with restricted rights.
- The JSON output has two new lists, `refused` and `waiting`. The create log has two new kinds of line.
  No contract or database format changed, so no local database was rebuilt.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/inventree/export/http.py` | A create loses its reply, and the owner then deletes its parent, such as the supplier part of a price break. The repeat looks for the object with a list filter that names the parent. The test stack answers HTTP 400 to such a filter on all four lists that were tried, and every repeat of the plan ended there. Root cause: that of this task, an answer about one object ended the run. InvenTree deletes what belongs to a deleted parent, so the object is not there. | Fixed: a filter that InvenTree names finds nothing, and the create is then refused alone. `test_a_stopped_create_whose_parent_is_gone_is_refused_alone` failed before, and `test_the_live_instance_answers_404_for_what_is_gone` checks the answer on InvenTree 1.7.6 |
| D-2, `src/kn/interchange/inventree/export/apply.py` | The fields of an object were sent by their ID, so `parameter.conditions` and `parameter.qualifier` went before `parameter.raw_value`. When the value is then refused, InvenTree shows the old value with the new limit. Found while the failure cases were listed. | Fixed: the metadata goes last. `test_a_refused_value_keeps_the_details_of_the_old_one` fails with the old order |

## Acceptance evidence

Status: accepted.

- On the code before the change every new test failed, most of them because the apply ended with
  `payload_invalid` and HTTP 400. The five cases of another answer that ends the apply failed only because
  the new result list was missing.
- `test_refused_objects.py` covers a refused template, parameter, value, company and binding, the
  answer of a locked part, and a template and a parameter that the owner entered after the plan.
  Every other object is written. The JSON output and the text of the command name the refused ones.
- It counts the writes of each repeated apply: only the refused request is sent again.
- On InvenTree 1.7.6 `test_a_live_refusal_leaves_out_one_object` shows a refused unit, name and
  value, and `test_a_live_locked_part_refuses_a_parameter_without_naming_a_field` the answer of a
  locked part. KN plans no parameter of a part itself, so that case uses the writer alone.
- Each of 16 guards was taken out in a copy, and a test then failed.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 3,212 unit tests |
| `make test-inventree` | Passed: 33 tests on the disposable stack, none skipped |
| `make ci-task` | Passed: 3251 and 33 tests |

After these gates only this record changed. `make ci-local` did not run, because the task does not name
it. `make ci-release` belongs to the group audit and did not run.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 196 tasks, 172 agent and 24 human, with 157 CLEAR and 13 from discovered work. After: 195
  tasks, 171 agent and 24 human, with 156 CLEAR and 12 from discovered work. One task was accepted
  and none joined.
- The group audit no longer requires this task. `inventree-partial-edits` is the next one.
- Affected: `inventree-exchange`. Registry status and human prerequisites are unchanged.
