# Unappliable plan objects

## Work contract

```markdown
#### unappliable-plan-objects

An InvenTree plan can hold a parameter, a document link or a company that apply cannot create, and
apply then stops before the rest of the plan.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: [Record 0161](records/0161-inventree-exchange-price-break-without-price.md), discovered
  work D-1 and D-2. Observed:
  - `wire` in `src/kn/interchange/inventree/export/bodies.py` names the parameter or the attachment
    itself as its owner, because the adapter profile gives these two a type field and no fixed owner
    resource. A plan with a parameter observation or a document reference stops with
    `reference: the plan names an object that is not bound`. A second apply stops at the same place,
    and the review items of the plan are never recorded.
  - A company whose name the audience may not receive is planned from its website, without the name that
    InvenTree requires.
- User-visible outcome: Every object of a plan can be applied. An object that cannot be created is a
  blocked entry with its reason, and the other objects are applied.
- Scope boundary: Creation of parameters, attachments and companies in the InvenTree plan. KN holds no
  owner of a document, so its link is blocked. A new relation between documents and objects is out of
  scope.
- Data and artifact paths: `src/kn/interchange/inventree/export/`, `tests/interchange/inventree/`.
- Execution path: Add failing applies of a plan with a parameter observation, with a document reference
  and with a company without a permitted name. Then take the owner of a parameter from the resource of
  its subject, and block what has no owner or lacks a required field.
- Acceptance gates: A parameter observation of a company, a manufacturer part and an offer is
  created on its own object and reads back equal. A document reference and a company without a name
  are blocked, and no other object of the plan is lost. A second apply sends nothing. `make ci`
  passes.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

Opened on `f65700c` with 164 tasks (142 agent, 22 human, 127 CLEAR). Record 0161 D-1 and D-2 confirm
the dependencies. Cases in `tests/interchange/inventree/test_plan_objects.py` unless specified.

- Order and time - Reverse the observations of a company, a manufacturer part and an offer. The plan
  stays identical. Each parameter uses its own model, key and template and reads back equal. Check
  the actual API on the disposable stack with the helpers from `test_write_export_live.py`.
- Recovery - Store and reload the mixed plan. A second apply sends no creates, metadata or field
  writes and issues no receipts. Review items survive a blocked document.
- Bad input - A document without an owner, a parameter without an available subject or data and a
  company without a permitted, nonempty name are blocked with reasons. A blocked company must not
  leave unresolved references. Independent objects still apply. An existing company may still update
  its website.
- Additional cases in the same test file - An observation may name a series shared across subject
  classes or a company already bound without an update. Both apply. An observation with conditions
  needs a ledger-valid template key distinct from the condition digest. A field ID references a
  template by series and explicit name and unit travel on that template.
- Recovery also covers a company no longer present despite a binding and a data update of a
  parameter with no new owner or template.
- An unqualified dictionary ID such as `voltage` stays the name of the template when its binding
  needs a dotted key.
- Scale - Resolve subjects from the finite adapter mapping and look up planned or bound owners by
  key. No scan of earlier plans or history is needed.

## Implementation and decisions

The planner uses the adapter's subject types. The specific manufacturer part takes precedence over
the internal part that shares its class. The parameter refers to a template by series and to the
owner by KN ID. An offer with identity attributes alone can use the same supplier part creation as a
price break. Planning collects templates only for eligible creates and sorts them ahead of
parameters for apply.

A template has no KN ID. A condition digest on its own is valid for the parameter but would fail
template ledger validation. For a name outside the dotted field syntax the planner uses the existing
observation series of the parameter name with a `parameter.` prefix. The wire name stays readable.
An early `make ci` caught a direct hash in this path. The planner now uses the ledger function.

The planner blocks new attachments, incomplete companies and parameters, and dependent creates that
would have unresolved references. Existing updates still need only the changed fields. Tests for
parts, book permissions and key independence now supply the company or part bindings that those
cases require. This includes the fixtures in
`tests/interchange/test_interchange_key_independence.py` outside the named adapter directory. All
their original assertions remain.

## Discovered work

The owner asked for all three findings to be fixed or scheduled after the original acceptance. This
follow-up fixes each directly.

- D-1 (InvenTree exchange), fixed. On the isolated instance `C` on a template with units `V` caused
  HTTP 400. The same template accepted `3.3`. The regression in `test_parameter_units.py` showed
  that planning let the invalid value through. The planner now checks quantities against the units
  of planned and bound templates before creating parents. A bad parameter is blocked. Valid
  parameters, including text without units, still apply. A shared template cannot silently take
  conflicting units from one subject.
- D-2 (development checks), fixed. A sandbox run of `make ci` lost temporary files during concurrent
  pytest runs (6 failures and 18 errors). A passing rerun alone did not test that risk. The
  regression in `tests/test_garbage_guard.py` reproduced deletion of a live session when a process
  lookup could not see its controller. The controller now holds a filesystem lock from before
  publication until cleanup. The previous PID check remains for older sessions only.
- D-3 (database checks), fixed. The geometry reflection warnings in `src/kn/db/verification.py`
  reproduced when the integration test treated the warning as an error. Verification now registers a
  reflection type on the PostgreSQL dialect instance for both catalogue and Alembic checks. The
  independent PostGIS type and SRID check remains in place. Rebuild also registers the type before
  inspecting the old tables.

## Acceptance evidence

Status: accepted.

`make ci` passed all static checks and 4155 unit tests. `make ci-task` passed static checks and 943
tests (942 unit and one database integration), followed by `make test-inventree` with 25 passing
live tests on the pinned disposable service. Both original database runs reported the two geometry
warnings in D-3. No required checks were skipped. No heavy tests changed. The group and release
gates were outside this ordinary task.

The first nine cases produced eight failures including a ledger rejection of the condition digest as
a template key, a self-reference and the nameless creates. The bound website update already worked.
Two further applies isolated the parameter self-reference with valid template series. Tests added
while editing caught an unavailable owner left ready, an unnecessary template on update, a lost
template name and an incorrect reason when only the native name was stated.

| Check | Result |
| --- | --- |
| `.venv/bin/python -m pytest -q tests/interchange/inventree/test_plan_objects.py --tb=short` | All 15 passed. The scripted HTTP instance checked each model, primary key, template and read-back, then received zero requests on reapply. The blocked document case also recorded the outstanding owner review |
| Pinned InvenTree 1.7.6, API 570 | 11 equal read-backs in two fresh plans. GET verified all six parameters on their own objects. Each second apply had zero receipts |

For the extra live check a temporary harness ran on a separately prepared and seeded TEST stack. The
Python check is saved with the evidence as `verify.py` under `$DATA_DIR/test-runs/0164-parameters/`.
The regular test catalogue has fixed import counts, so this check used separate data. To reproduce,
use the helpers in `test_write_export_live.py` and an isolated pinned stack. Bind the three subjects
of `_parameters()` to company 1, manufacturer part 2 and supplier part 3 in both the plan input and
the session. Plan their observations with the objects already present. Save, load and apply twice
with `_apply_live` and the test seed writer. Retrieve each parameter by its bound key. The first
plan used distinct templates (A, B and 3.3 V). The second used one shared template (D, E and F). The
stack was removed. The saved plans and journals remain under
`$DATA_DIR/test-runs/0164-parameters/verified-individual/` and `verified-shared/`.

### Follow-up verification

- `make test-integration TESTS='tests/integration/test_contract_governance.py -k compares_geometry
  --tb=short' PYTEST_WORKERS=0` reproduced the geometry warning before the change. It passed without
  warnings afterwards, including the planted type change.
- `make ci` passed 4167 unit tests in the sandbox. While it ran, a second sandbox could not see the
  controller PID but detected its lock. The second run used `.venv/bin/python -m pytest -q
  tests/test_garbage_guard.py tests/interchange/inventree/test_parameter_units.py
  tests/interchange/inventree/test_plan_objects.py --tb=short`. All 35 tests passed. The earlier
  simultaneous run failure did not recur.
- The first follow-up `make ci-task` passed but also exposed the same geometry warning while
  reflecting the previous schemas in `src/kn/db/rebuild.py`.
  `make test-integration TESTS='tests/integration/test_satcom.py -k development_rebuild --tb=short' PYTEST_WORKERS=0`
  failed with this warning treated as an error. After registration before reflection, the
  transactional rebuild and rollback passed without warnings.

- The final `make ci-task` passed static checks and all 4200 selected tests (4167 unit and 33
  service), followed by 25 live `make test-inventree` tests. Both runs finished without warnings.
  The gate stopped the disposable stack. No required checks were skipped.

## Task review

Not required, the group audit reviews it.

## Handoff

The plan went from 164 to 163 tasks (142 to 141 agent, 22 human unchanged, 127 to 126 CLEAR). The
compact keys implementation audit no longer requires this task. The next agent task is
`stale-plan-owner-edits`. The `inventree-exchange` capability remains shipped. The follow-up kept
the count at 163. All three findings are fixed and no new tasks remain.
