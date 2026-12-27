# Exchange conflict decision

## Work contract

```markdown
#### exchange-conflict-decision

An operator can list a conflict with InvenTree in the review queue but can neither accept nor reject
it.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: [Record 0154](records/0154-data-contracts-compact-key-adoption.md), discovered work D-1.
  Observed: `review_items` in `src/kn/interchange/inventree/export/review.py` gives a `fact_conflict`
  or `owner_override` item whose candidate names a counterpart value. `validate_item` in
  `src/kn/review/queue.py` asks for a stored claim behind each candidate, so every decision on such
  an item fails with "review item has orphaned claim candidates".
- User-visible outcome: An operator accepts or rejects an exchange conflict with `kn review`, and the
  item leaves the open queue.
- Scope boundary: Decisions on the items that an InvenTree apply records. The item shows both values.
  A decision never writes to InvenTree by itself, and the next plan reads it.
- Data and artifact paths: `src/kn/review/`, `src/kn/interchange/inventree/export/`,
  `tests/interchange/inventree/`, `tests/integration/test_review_queue.py`.
- Execution path: Add failing decisions for both kinds of item and both outcomes. Then accept a
  candidate of the `xcandidate` kind in the queue, and state in the item what each outcome selects.
- Acceptance gates: Both outcomes are recorded for both kinds of item and survive two rebuilds. A second
  plan does not open a decided conflict again while both values are unchanged, and a changed value
  opens a new item. An item with an absent claim is still refused. `make ci` passes.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 163 tasks, 141 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=153, MODEL=10. Work started
from revision `0adac70`.

- Order and time:
  - A second plan with both values unchanged does not list a decided conflict again. An accepted one
    gives no change, and a rejected one gives an update to the KN value.
  - The counterpart value or the KN value changes after the decision: the plan lists a conflict, and
    apply opens a new item.
  - KN writes its value after a rejection, and the owner then makes the same edit again. The old
    decision was about the earlier edit, so a new item opens. Its rejection is sent again and is not
    taken for the earlier write.
  - A decision is revoked, or two decisions compete: the conflict is open again in the next plan.
- Recovery:
  - Both outcomes for both kinds of item survive two rebuilds with the item, its values and its opening
    time.
  - A repeated apply keeps the first opening time. An apply that wrote the journal and then lost the
    database finishes with the same item.
  - A write after a rejection that stops before its receipt resumes and is not sent twice.
- Bad input:
  - An item with an absent claim is refused, and so is one whose exchange conflict no journal holds.
  - A decision on an exchange item without a selected candidate is refused.
  - A journal line with a receipt key of another form is refused when it is read.
- Scale: A listing reads each exchange journal once, and only when an item needs it. An apply reads the
  journal once for all its conflicts.

## Implementation and decisions

- **Outcomes.** Accept keeps the InvenTree value and reject keeps the KN value. The specification
  lets KN overwrite a counterpart edit only with a review decision, so after a rejection the next
  plan offers the KN value as an update that names the decision. It still needs an applied plan.
- **Identity.** The `xcandidate` recipe now covers both values and the receipt of the last KN write.
  Before, a changed value had the key of the decided item. The kind keeps its code, because the group
  audit has not frozen it. The vectors and `KN_REGISTRY_SHA256` changed with it, as in record 0154.
- **Repeated writes.** An operation was identified by its values alone, so a change that KN had sent
  once was never sent again. A write now also names the last receipt of its field. This also repairs
  an ordinary KN value that changes back and forth.
- **Rebuild.** No durable input held the items, so a rebuild lost them and orphaned each decision.
  Apply now writes an `opened` line to the exchange journal first. The queue reads both values from
  there, so the evidence contract did not change.
- **Stored outcome.** `review_decisions` holds `accept` without a claim key, because no claim exists.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: apply overwrites an owner edit that is made after the plan. A probe planned a KN rename, changed the name in the counterpart and applied: the KN name replaced the edit, with no claim and no review item. The code is older than this task and serves every planned update. Affects `inventree-exchange` | New task `stale-plan-owner-edits`. Threshold: the specification promises that KN never overwrites a counterpart edit without a review decision, and the edit is lost on a path that current commands reach |

## Acceptance evidence

Status: accepted.

Before the change the decision tests failed with "review item has orphaned claim candidates" for both
kinds of item and both outcomes, and the item showed no value.

| Gate | Evidence |
| --- | --- |
| Both outcomes for both kinds of item, and two rebuilds | `test_decisions_leave_the_open_queue_and_survive_two_rebuilds`; `test_the_review_command_decides_a_conflict_and_the_next_plan_reads_it` uses `kn review` |
| The item shows both values and what each outcome selects | `test_an_item_shows_both_values_and_what_each_outcome_selects` |
| A second plan does not open a decided conflict again | `test_an_accepted_edit_stays_and_is_not_opened_again`, `test_a_rejected_edit_is_replaced_only_by_the_next_applied_plan` |
| A changed value opens a new item | `test_a_changed_value_opens_a_new_item`, `test_the_same_edit_after_a_later_write_is_another_question` |
| An item with an absent claim is refused | `test_an_item_without_its_claim_its_conflict_or_a_choice_is_refused` |
| Defects are noticed | 11 planted defects in the plan, apply, journal and key code, each fails at least one test |
| `make ci` | Exit 0, 4132 unit tests passed |
| `make ci-task` | Exit 0: 4169 selected tests, and 25 live tests on the disposable InvenTree stack |
| Review, exchange, import and registry database tests, run again on the final code | 56 passed |

The first run of both gates failed on the complexity limit of three functions and on the missing
inventory entry of the new digests. The functions were split and the entry was added.

The scale case has no test of its own: one listing calls `shown_conflicts` at most once, and one apply
calls `open_conflicts` once.

Not run: `make ci-release`. It belongs to the group audit.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 163 before and after (agent 141, human 22; CLEAR 126). This
task left the plan, and `stale-plan-owner-edits` joined the group and the `Requires` of
`compact-keys-implementation-audit`. Next agent task: `foreign-object-references`. The capability
`inventree-exchange` keeps its status.

The registry digest changed, so a development database from before this task refuses a rebuild with
`E_KEY_REGISTRY`. Run `make db-reset` before its next use.
