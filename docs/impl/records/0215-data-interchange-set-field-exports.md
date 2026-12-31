# Set field exports

## Work contract

```markdown
#### set-field-exports

An organization that is a manufacturer and a distributor leaves KN with one of the two roles, and
nothing says that the other one is missing.

- Serves: `data-interchange` -- [Data interchange](../design/spec.md#data-interchange)
- Agent status: CLEAR
- Discovered in: [Record 0204](records/0204-inventree-exchange-inventree-company-roles.md), D-6
- Dependencies: Observed after an import of a company with both flags: the claims hold
  `manufacturer` and `distributor`, and `kn.interchange.export.query.read_snapshot` returns the one
  reading `distributor` and no omission. The canonical fact of an `accumulate` field names only its
  best member, and the snapshot reads that claim alone. Packages and InvenTree plans both use this
  snapshot. A part in an InvenTree plan still gives its company the flag that it needs.
- User-visible outcome: Every member of a set field reaches a target that can hold it, and the loss
  report or the plan names each one that does not.
- Scope boundary: Fields with an `accumulate` policy in the export snapshot, the package and the
  InvenTree plan. No change of selection, of the update policies or of `organization.role`.
- Data and artifact paths: `src/kn/interchange/export/query.py`, `src/kn/interchange/export/ties.py`,
  `src/kn/interchange/export/select.py`, `src/kn/interchange/inventree/export/choose.py`,
  `tests/interchange/`, `tests/integration/`.
- Execution path: Add the failing case: one organization with two roles from one source, in a
  package and in a plan. Read the members that the selection filled. Send both flags to InvenTree,
  and list each member that an object record cannot hold as a loss.
- Acceptance gates: Both flags are set in InvenTree without a part that needs them. A package holds
  or lists every member of a role, an alias and a tax ID. A member that the audience may not read is
  counted and not named. Two exports of one database are identical. `make ci`, `make test-inventree`
  and the changed database tests pass.
- Documentation target: [Data interchange](current/data-interchange.md).
```

## Failure cases

A member is one value of a field with an `accumulate` policy. Selection stores each one as a claim
with the outcome `filled` on the current fact version.

- Order and time:
  - Two sources, or two records of one source, state different members: a package holds the best one
    and lists each other one. A plan sends both role flags.
  - Two sources state the same member: it is one member, and nothing is listed as left out.
  - A record replaces its member: the old one is neither held nor listed.
  - A set is stated under several condition sets: the members without conditions stand, and each other
    one is listed with the reason of condition sets.
- Recovery:
  - Two exports of one database are identical, also after a rebuild.
  - A second apply of a plan with both flags sends nothing, and the next plan is empty.
- Bad input:
  - The audience may not read the best member: the record holds the next one, and the withheld one is
    counted under rights without its value. No member is readable: all are counted.
  - A member does not fit the catalog: it is listed with that reason, and the record holds another one.
  - A role without a flag in InvenTree, such as `brand_owner`: the plan lists it, and sends the others.
- Scale:
  - The members of all facts are read with one statement, and their claims in bounded batches.

## Implementation and decisions

Work started from revision `8f67888` with a clean checkout. No dependency was unmet.

- Selection already stores each member as an outcome `filled` of the fact version, so no selection, table
  or contract changed. The snapshot reads these outcomes with one statement and has one reading for
  each member, with the claim and the validity of that member.
- A package holds the best member, as before. When the audience may not read it, or the contract cannot
  carry it, the record holds the next one instead of none.
- The loss report and the plan name the object, the field and the reason, and count the values. They
  do not show a value, which is the rule for every loss. `Undecided` got a count for this.
- A role without a flag, such as `brand_owner`, is listed for its company. Before, only the static loss
  report of the adapter said that such roles have no place.
- The planner also accepted a list as the value of one role reading. Only tests used that, so it was
  removed, and the tests state each role as a member.
- No stored format of the database changed, so no database was rebuilt. A plan that an earlier version
  saved is made again.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/export/query.py`, `claim_read.py` | An export of more than 65,535 claims, objects or source records. Expected: a package. Observed on PostgreSQL with 66,000 keys: `number of parameters must be between 0 and 65535`, so no package and no plan. Root cause: one statement bound every key. | Fixed: the reads use bounded batches (`kn.evidence.read.lookup`), and the claims are limited to known objects after the read. The same calls with 66,000 keys now return. By the [bug fix rule](../../guide/development.md#what-deserves-a-test) the reproduction is recorded here and no test was added |
| D-2, `src/kn/interchange/inventree/export/choose.py` | A role that the audience may not read. Expected: one reading excluded by rights. Observed: two, one for each flag. Root cause: the count ran for each native field, and two flags share one interchange field. | Fixed: `test_a_plan_names_the_members_without_a_place_and_counts_the_withheld_ones` fails when the count is taken for each flag |
| D-3, `src/kn/interchange/export/select.py`, `src/kn/interchange/inventree/export/choose.py` | A reading that the audience may not read and that has other conditions than the one that stands. Expected: counted under rights. Observed: a package counted it as `unrepresentable`, and a plan named it as undecided and did not count it. Root cause: readings left out for their conditions skipped the rights check. | Fixed: the case `condition-sets` of `test_a_record_holds_one_member_and_counts_the_others`, and the plan test of D-2 |

## Acceptance evidence

Status: accepted.

- On the code before the change both tests of `tests/integration/test_set_field_export.py` failed: the
  package held one value and its loss report did not name the field.
- Both flags without a part: `test_each_role_of_a_company_sets_its_flag_without_a_part` with the
  scripted instance, and `test_two_roles_of_one_record_reach_a_package_and_a_plan` with a database.
- A package holds or lists each member: `tests/interchange/test_set_fields.py` for a role, an alias
  and a tax ID, and the database tests for roles and aliases of one and of two records.
- A withheld member is counted, and its value is not in the bytes of the package or in the plan.
- Two exports of one database are identical, and a rebuild gives the same readings.
- Each of 12 guards was taken out in a copy, and a test then failed. A thirteenth could not have an
  effect, so it was removed.
- `make ci`: passed, 3185 tests. `make ci-task`: passed, 845 tests, and it ran `make test-inventree`:
  passed, 31 tests, none skipped.
- `make test-integration` with the changed database tests and every test file of the InvenTree import,
  the stated source, rights, withdrawal, classes and rebuild locks: passed, 131 tests.
- `make test-history`: passed.
- Two earlier gate runs failed. `make ci-task` and `make test-inventree` ran at the same time, and
  one stopped the stack that both share. The other failure was a live test that still gave both
  roles as one list. It now states two members.
- `make ci-local` and `make ci-release` did not run. The task does not name them, and the group audit
  runs `make ci-release`.

## Task review

Not required, the group audit reviews it.

## Handoff

- Before: 198 tasks, 174 agent and 24 human, with 159 CLEAR and 15 from discovered work. After: 197 tasks,
  173 agent and 24 human, with 158 CLEAR and 14 from discovered work. One task was accepted and none
  was added.
- The group audit no longer requires this task.
- Affected: `data-interchange` and `inventree-exchange`. Registry status and human prerequisites are
  unchanged.
