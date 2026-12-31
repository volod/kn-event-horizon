# InvenTree company role flags

## Work contract

```markdown
#### inventree-company-roles

A company without the right role flag in InvenTree stops an apply, and the plan does not say so.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Discovered in: [Record 0187](records/0187-data-contracts-compact-keys-implementation-audit.md), D-17
- Dependencies: Observed on InvenTree 1.7.6:
  - It refuses a manufacturer part whose company is not flagged as a manufacturer, and a supplier
    part whose company is not flagged as a supplier. Both answers are HTTP 400 with
    `object does not exist`.
  - A company create states every flag from `organization.role`. A KN organization without a role,
    or with only the other one, gets a false flag. Its first part then ends the apply with
    `payload_invalid`, and each repeat stops at the same object.
- User-visible outcome: A plan either gives a company the flags that its parts need, or lists the parts
  as blocked with the reason, and apply writes all other objects.
- Scope boundary: Role flags in the write export. No change of `organization.role` in KN and no new role
  value.
- Data and artifact paths: `src/kn/interchange/inventree/export/`,
  `tests/interchange/inventree/write_site.py`, `tests/interchange/inventree/test_plan_objects.py`.
- Execution path: Let the scripted instance refuse a company without the flag, as InvenTree does.
  Add the failing cases: no role, only the other role, both roles, and a bound company whose owner
  removed the flag. Then settle one rule for a flag that a part needs and that no role states.
- Acceptance gates: No case ends an apply. Each part is written or listed as blocked with its reason
  before the first request. A flag that an owner removed is not set again without a listed conflict.
  `make ci` and `make test-inventree` pass.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

The rule for a flag that a part needs: a part that the plan writes gives its company the flag, whatever
`organization.role` says. A flag that InvenTree had and no longer has was removed by the owner. It is
never set again without a decision, so it is a conflict and the part is blocked.

- Order and time:
  - The company has no role, only the other one, or both: one apply writes its parts.
  - The company was created without the flag by an earlier plan: the next plan sets the flag first.
  - The owner removed a flag that KN wrote, that an import read, or that parts in InvenTree still
    show: the plan lists a conflict and blocks the part. A rejected edit sets the flag and writes
    the part. An accepted one keeps the part blocked and lists no conflict.
  - The owner removes the flag between the plan and its apply: the part stays unwritten and is
    reported, and all other objects are written.
- Recovery:
  - A second apply sends nothing, also with two flags. A stopped flag write resumes and is sent once.
  - The next import reads each flag that KN set as an echo, so `organization.role` does not change.
- Bad input:
  - The instance profile gives `organization.role` to the counterpart: KN sets no flag and blocks
    the part.
  - The bound company is gone from InvenTree: the part is blocked.
  - A part that is blocked for another reason gives its company no flag.
- Scale: the plan is built again only while the needed flags change, at most once for each level of
  references. An apply reads each existing company once.

## Implementation and decisions

Work started from revision `e528289` with a clean checkout. No dependency was unmet.

- The rule was the open point of the task. The reference from a part to its company already says
  that the company makes or sells it, and InvenTree cannot hold the part without the flag. So the
  part sets the flag. Blocking every such part instead was rejected: only the InvenTree import
  fills `organization.role`, so nearly every part from another source would wait for a person.
- Three signs show that InvenTree once had a flag: a write of KN that landed, a role that an import of
  this instance ever read, and a part in InvenTree that still names the company. Each of them turns the
  missing flag into a conflict. Without a sign the flag is an empty field that KN may fill in.
- Each flag is decided on its own, with its own conflict. A combined decision could change with the set
  of parts and then never settle.
- The planner places all objects again with the flags that the parts asked for, until these no longer
  change. A company is placed before its parts, and only the parts tell which flags it needs.
- One write names every flag that KN has set, as a list when there are several. The ledger and the
  import keep one last write for each field, so a write of the last flag alone would make the next
  import read the others as roles that the owner stated.
- Apply reads the flags of each existing company once before its first part, and leaves the part out
  when the flag is gone. The estimate counts these reads.
- The comparison of one field moved from `build.py` to `compare.py` without a change, so that the roles
  can use it.
- A supplier part that waits for its manufacturer part names `offer.variant` as the reason.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/inventree/export/build.py`, `place.py` | KN wrote `manufacturer` and later `distributor`. InvenTree keeps both flags, and the ledger only the last value. Expected: both are echoes. By the code, the next import read the first flag as an owner role. Two roles in one plan were two changes of one field, and the create body held only the last. Root cause: a set field was written as single values. | Fixed: one change holds all flags. `test_a_later_role_keeps_an_earlier_flag_as_a_value_of_kn`, `test_every_stated_role_lets_one_company_make_and_sell`, `test_flags_that_kn_set_for_parts_never_become_a_role` |
| D-2, `src/kn/interchange/inventree/export/compare.py` | An import read a website, the owner emptied it, and a plan ran before the next import. Expected: an owner edit is never overwritten. Observed: the plan wrote the old value back. Root cause: an empty field that KN had never written counted as never filled. | Fixed for every field: `test_a_field_that_the_owner_emptied_before_the_next_import_stays_empty` fails without the check |
| D-3, `src/kn/interchange/inventree/export/bodies.py` | A supplier part whose manufacturer part was blocked got the reason `no bound part; part creation is off`, also when part creation was on. Root cause: the check of the parents returned no reason. | Fixed: it returns the missing reference. `test_one_removed_flag_does_not_hold_back_the_other_one` and `test_a_price_break_and_a_parameter_name_the_flag_that_their_offer_lacks` check reasons of offers |
| D-4, `src/kn/interchange/inventree/export/build.py` | A bound company was deleted in InvenTree and a plan ran before the next import. The plan listed a create, apply found the old binding and sent nothing, and a part of the company would be refused. Expected: blocked. Root cause: the planner took a bound object that is gone for a new one. | Fixed for the resources whose binding an import ends: `test_a_bound_company_that_is_gone_blocks_its_parts` |
| D-5, same path | The same for a price break, with the same root cause as D-4. An import never ends its binding, so the create is planned for good and never sent. A changed price ended the apply with HTTP 404. Shown with the scripted instance. | Planned: `inventree-gone-observations`. Each of the three resources is created again or blocked, and no case ends an apply |
| D-6, `src/kn/interchange/export/query.py` | An import of a company with both flags gave two claims, and the snapshot held the one reading `distributor` and no omission. Packages and plans lose the other role without a report. Root cause: the canonical fact of a set field names its best member only. | Planned: `set-field-exports`. Both flags reach InvenTree, and a package holds or lists every member |

## Acceptance evidence

Status: accepted.

- On the code before the change the scripted instance, which now refuses a company without the flag,
  ended 15 existing plan and apply tests with `payload_invalid` and HTTP 400 at the first manufacturer
  part. This is the observed failure.
- `tests/interchange/inventree/test_company_roles.py` holds the four cases of the task and the failure
  cases above. No case ends an apply.
- `tests/integration/test_inventree_company_roles.py` checks two imports with a database: a removed role
  is known to the plan, and the flags that KN set add no role claim.
- `test_the_live_instance_takes_a_company_for_a_part_only_with_its_flag` shows on InvenTree 1.7.6
  that a part is refused, that one write sets both flags and reads back equal, and that the part is
  then accepted. It gives the seeded part its manufacturer back and leaves no part behind.
- Each of 13 guards was taken out in a copy, and a test then failed.

- `make ci`: passed, 5227 tests. `make ci-task`: passed, 5281 tests, of which 54 use a service, and the
  adapter gate. `make test-inventree`: passed, 27 tests, none skipped. They ran together with
  `tests.shared_runs` on the final code. `make test-integration TESTS=tests/integration/test_rebuild_locks.py`
  passed too, because it uses a changed helper.
- Earlier runs failed and led to corrections. Three functions were above the complexity limit and were
  split. Four tests, 21 cases in all, bound a part or an offer that their scripted InvenTree did not
  list, which D-4 now blocks. Their fixtures list the object, and no assertion changed.
- `make ci-local` and `make ci-release` did not run. The task does not name them, and the group audit
  runs them.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 198 tasks, 174 agent and 24 human, with 159 CLEAR and 15 from discovered work. After: 199 tasks,
  175 agent and 24 human, with 160 CLEAR and 16 from discovered work. One task was accepted and two
  were added.
- The group audit no longer requires this task. It requires `inventree-gone-observations` and
  `set-field-exports` instead, because both defects break a promise that the group checks.
- Affected: `inventree-exchange`. Registry status and human prerequisites are unchanged.
- The plan document has the same form. A plan that an earlier version saved is made again, and no data
  needs a rebuild.
