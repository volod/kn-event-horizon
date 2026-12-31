# InvenTree observations that are gone

## Work contract

```markdown
#### inventree-gone-observations

A price break, parameter or template that was deleted in InvenTree is planned as a create, but apply
never creates it, or stops.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0204](records/0204-inventree-exchange-inventree-company-roles.md), D-5
- Dependencies: Observed with the scripted write site and a price break that KN had written:
  - After its deletion each plan lists a create. Apply finds the old binding, sends nothing and counts
    the fields as skipped, so the price break is never there again and nothing says so.
  - When the KN price has changed, the same apply ends with `payload_invalid` and HTTP 404, and each
    repeat stops at the same object.
  - An import marks no binding of these resources as `counterpart_missing`. For the others it does,
    and a plan blocks them until then.
- User-visible outcome: A deleted price break, parameter or template is created again by an approved
  plan, or the plan lists it as blocked with the reason.
- Scope boundary: Bindings of `supplier_price_break`, `parameter` and `parameter_template` whose object
  is gone. No deletion in InvenTree and no change for the other resources.
- Data and artifact paths: `src/kn/interchange/inventree/export/build.py`,
  `src/kn/interchange/inventree/export/place.py`, `src/kn/interchange/sync/session.py`,
  `tests/interchange/inventree/`.
- Execution path: Add both observed cases as failing tests, and the same for a parameter and its
  template. Then settle which step ends the old binding, so that the create gets a new one, and what
  an apply that stops between the two steps finds.
- Acceptance gates: Each of the three resources is there again after one plan and apply, with one active
  binding, or is blocked with its reason. No case ends an apply, and no apply reports a create that it
  did not send. A stopped apply resumes without a second object. A second apply sends nothing.
  `make ci` and `make test-inventree` pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

Tests are in `tests/interchange/inventree/test_gone_observations.py` unless another file is named.

- Order and time:
  - The object is deleted before the plan, with an unchanged and with a changed KN value: it is created
    again with one active binding.
  - It is deleted after the plan, before its update: apply leaves it out, reports it and writes the
    other objects. The same for a template that only a new parameter names.
  - The owner entered the same price break again: apply binds that one, keeps its price and reports it.
  - The object is there although the plan did not list it: its binding stays.
  - The supplier part is gone too: its price breaks and parameters are blocked, and return with it.
- Recovery: an apply stops before the old binding ends, between that and the create, after the create
  and before the new binding. A repeated apply, or a new plan, leaves one object and one active binding.
- Bad input: a price break whose values KN has only from this instance is blocked with that reason. One
  without its price is blocked as before (`test_price_breaks.py`).
- Scale: the check costs two requests for each object that is gone and one for each template that a new
  parameter names. The estimate counts them, and an object that is there costs none.

## Implementation and decisions

- **Apply ends the old binding.** The plan lists a deleted object as a create and names the old
  object in `counterpart_key`. Apply reads that object, and only an HTTP 404 ends its binding, as
  `counterpart_missing` (`Session.end`). An import could do it only with a request for each bound
  observation, and the plan already lists every object. A plan alone writes nothing to the ledger.
- **A stop between the two steps.** Apply records the create before it ends the binding. After a
  stop the object has no binding and a recorded create, which is the state that resume already
  handles: look for the object, bind it, or create it. The same look finds an object that the owner
  entered again.
- **Deleted after the plan.** Apply leaves out one of these objects that answers 404, and a new parameter
  whose template is gone, and lists them under `gone`. For every other resource a 404 still ends the
  apply, because the scope excludes them. The next plan blocks such an object.
- **Values that KN has only from this instance** are blocked with a reason. The owner entered them and
  removed them. The rule for unbound observations is the same.
- The specification now says when these bindings end. `gone.py` holds the new rules, and the loop
  over the fields of an object in `apply.py` is a function of its own.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/ledger/relations.py` | Two applies that write one field, or one apply and a recorded owner edit. `imports.ledger.record` and `ledger.project` then refuse the ledger with `keep the stored base comparison version`. Expected: both accept it. Every later import and each rebuild stops. Shown with the scripted instance and one company, without a deletion. Root cause: each receipt is compared with the last sync row of its field, and the fold keeps no earlier one. The fix changes a stated replay rule, so it is no small one. | Planned: `exchange-ledger-history`. An import and two rebuilds pass after both histories |
| D-2, `src/kn/interchange/inventree/export/bodies.py` | The supplier part of a bound price break was deleted before the next import. The planner added a create of that supplier part, which apply does not send, because its binding is active. A new price break would name the deleted part. Root cause: a parent that is not ready was taken for one that KN never had. | Fixed: the price break is blocked with `missing owner`. `test_a_price_break_waits_for_its_supplier_part_and_returns_with_it` |
| D-3, same path | The same for the internal part of a manufacturer part, with the same root cause. An apply had stopped between the two creates. | Fixed: `test_a_manufacturer_part_waits_for_a_part_that_is_gone` failed before |
| D-4, `src/kn/interchange/inventree/export/place.py` | The owner deletes a template of KN and enters one with the same name and another unit or model type. By the rule of InvenTree 1.7.6 (`ParameterTemplate.validate_unique`, without case) the create is refused and ends the apply. An equal template is bound. Root cause: that of D-2 in record 0205, the plan does not know that a template name is unique. | Planned: `inventree-parameter-templates`, whose gate now names this case and the case of a name |
| D-5, `src/kn/interchange/inventree/export/apply.py` | A price break or a parameter was deleted between its plan and the apply of an update. The check before the update got HTTP 404 and ended the apply. | Fixed: `test_an_object_deleted_after_the_plan_stops_no_other_write` and `test_a_new_parameter_waits_when_its_template_was_deleted_after_the_plan` |
| D-6, `tests/interchange/inventree/write_site.py` | The scripted instance took a second price break of one part and quantity, a create without its parent, and metadata of an object that is not there. InvenTree refuses the first two by its models and answers 404 for the third. A test could pass on a wrong create. | Fixed: it refuses them, and `test_the_live_instance_answers_404_for_what_is_gone` checks the 404 on the test stack |

## Acceptance evidence

Status: accepted.

- On the code before the change, each of the three resources with an unchanged value gave 0 receipts,
  only skipped fields and no object. With a changed value the apply ended with `payload_invalid` and
  HTTP 404. These are the observed failures.
- `test_a_deleted_object_is_created_again` shows each resource there again after one plan and apply,
  with one active binding, a receipt for each planned field and no request in a second apply.
- `test_a_stopped_apply_leaves_one_object` stops at four points for each resource and continues with
  the same plan and with a new one. One object and one active binding remain.
- On InvenTree 1.7.6 a parameter and its template replace bindings to keys that do not exist, and the
  three resources answer 404. The seed account may not delete, so no live test deletes an object. The
  cascade from a template to its parameters was read in the models of the pinned image.
- One case next to this scope still ends an apply: a template name that the owner took over with another
  unit or model type (D-4).
- Each of 16 guards was taken out in a copy, and a test then failed.

- `make ci`: passed, 5319 tests. `make ci-task`: passed, 5359 tests, and the adapter gate with 30 tests.
  `make test-inventree`: passed, 30 tests, none skipped. `make ci-release` did not run: it belongs to
  the group audit. No local database needed a rebuild.

## Task review

Not required, the group audit reviews it.

## Handoff

Nothing remains in this task. The plan has 199 tasks before and after: this one left, and
`exchange-ledger-history` came first in the group, because it stops imports. The group audit requires
it. `inventree-parameter-templates` got the case of D-4. No registry status changed.
