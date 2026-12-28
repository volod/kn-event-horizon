# Stale plan owner edits

## Work contract

```markdown
#### stale-plan-owner-edits

An owner edit that is made between an InvenTree plan and its apply is overwritten without a record.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Agent status: CLEAR
- Dependencies: [Record 0162](records/0162-inventree-exchange-exchange-conflict-decision.md),
  discovered work D-1. Observed: KN renames a company and `kn inventree plan` lists the update. The
  owner then changes the name in InvenTree. Apply sends the KN name, reads it back as equal, and
  records neither a claim nor a review item. `perform` in `src/kn/interchange/sync/calls.py` does
  not read the field before it sends.
- User-visible outcome: Apply replaces only the value that the plan shows. A field that changed
  since the plan keeps its value, is reported, and is a conflict in the next plan.
- Scope boundary: Updates of fields of existing objects, also after a rejected conflict. Two edits within
  one request are out of scope, because InvenTree offers no conditional write.
- Data and artifact paths: `src/kn/interchange/inventree/export/`, `src/kn/interchange/sync/`,
  `tests/interchange/inventree/`.
- Execution path: Add failing applies with an owner edit after the plan, for an ordinary update and
  for a rejected conflict. Then compare the current value with `before` ahead of each update, and
  count the read in the request estimate.
- Acceptance gates: The owner's value stays, the apply result reports the field, and the next plan lists
  the conflict. The other objects of the plan are applied. A stopped write still resumes and is sent
  once, also for a flag, an emptied value and a rounded number. `make ci` passes.
- Documentation target: [InvenTree exchange](current/inventree-exchange.md).
```

## Failure cases

Record opened before implementation. Initial `make plan-status`: 163 tasks, 141 agent, 22 human;
BLOCKED BY HUMAN=9, CLEAR=126, HUMAN-GATED=13, RUN NEEDED=15; DELIVERY=153, MODEL=10. Work started
from revision `b90e56c`.

- Order and time:
  - The owner edits a field after the plan: the edit stays, apply reports the field and writes the
    other fields and objects, and the next plan lists a conflict. The same holds after a rejected
    conflict and for a field that was empty in the plan.
  - The owner enters the value that KN would send: nothing is sent and nothing is reported.
  - Another session with the same plan sends the value between the check and the read: the write is
    finished from its intent and is not reported as an owner edit.
  - The owner edits an object between a stopped create and its resume: the edit stays.
- Recovery:
  - A write that stopped after its intent is finished from that intent and is sent once: a plain
    value, a flag, an emptied value and a rounded number.
  - An apply that stopped at the check itself sends the value on resume.
  - A second apply of the stale plan reports the field again and sends nothing.
- Bad input:
  - A flag is compared with every flag of its field, as the plan shows it, and not with the one flag
    that KN sends.
  - A field that InvenTree returns as an empty text is the emptied value of the plan.
  - A reference and a field in the metadata are shown by the plan as InvenTree holds them.
- Scale: The check is one request for each planned update of a field, and the estimate counts it.
  The plan reads the metadata only of bound objects whose KN value changed.

## Implementation and decisions

- **Check.** Apply reads the field with the same translation as the plan and compares it with `before`
  (`stale.py`). It compares the exact text, so any difference counts as a change. The read is one
  request for each field, right before the write, because an earlier read would leave a longer gap.
- **Already equal.** When InvenTree holds KN's value, apply sends nothing and writes no receipt,
  because KN did not write it. A create that stopped is the exception: its body held the value, so
  the write is sent for its receipt.
- **Intent.** After a difference, the intent is looked up. If it exists, KN sent the value itself, and
  the write is finished as before. The intent is durable before the call, so this order has no gap.
- **Reporting.** `changed` names the resource, the counterpart key, the KN ID, the series and the field,
  and no value. Apply records no claim for it. The next plan shows both values, and its apply
  records the claim and the review item.
- **Resumed creates.** The task covers updates of existing objects. An object that a stopped create
  left is such an object when apply resumes, so its fields are checked too.
- **Never-written field.** When a rejection offers a field that KN never wrote and the owner then empties
  it, the next plan offers KN's value as an update of an empty field, not as a conflict. This is the
  existing rule for empty fields.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `inventree-exchange`, `export/remote.py` and `export/build.py` | A plan never read references or metadata. After KN wrote `part.manufacturer`, `offer.supplier`, `offer.variant` and `part.description_long`, the next plan listed four `owner_edit` conflicts with the value `None`. The new check would have kept such a field for ever, because the plan shows `None` | Fixed. The plan reads both. `test_what_kn_wrote_to_references_and_metadata_is_no_conflict` and five more tests in `test_plan_reads.py` pass |
| D-2, `inventree-exchange`, `_decision` in `export/build.py` | InvenTree rounds a price or trims a name. When KN's value changed later, the plan listed neither a change nor a conflict, so the new value was never sent. Seen with `0.0012345678`, stored as `0.001235`, then `0.002` | Fixed. A value that echoes the last write is the base of the comparison. `test_a_plan_after_a_trimmed_name_still_updates_it` and the `rounded` cases of `test_stale_edits.py` pass |
| D-3, `inventree-exchange`, `export/build.py` | KN's manufacturer of a bound part changes to a company that is neither bound nor planned. Apply stopped with `reference: the plan names an object that is not bound`, and so did every later one | Fixed. The plan blocks that field and names it. `test_a_reference_to_an_object_that_is_not_bound_stops_only_itself` passes |
| D-4, `inventree-exchange`, `_body` in `export/place.py` | A part or an offer with a stated reference was created with the KN ID in place of the integer key, which the InvenTree schema does not accept. The scripted instance took any value, so no test noticed | Fixed. `test_a_create_names_its_references_by_their_keys` failed with the KN ID and passes. Checked against the scripted instance only |
| D-5, `inventree-exchange`, `estimate_for` in `export/model.py` | The estimate left out the read that merges a metadata field: 28 requests estimated and 29 sent | Fixed. `test_the_estimate_counts_every_request_of_an_apply` compares both numbers |

## Acceptance evidence

Status: accepted.

Before the change the edit tests failed: apply sent `A2` over `Owner Edit`, read it back as equal and
reported nothing.

| Gate | Evidence |
| --- | --- |
| The owner's value stays, apply reports the field and the next plan lists the conflict | `test_an_edit_after_the_plan_stays_and_the_rest_is_applied`, `test_an_edit_after_a_rejected_conflict_stays` and the cases for an empty and an emptied field, a flag, a reference and metadata |
| The other objects of the plan are applied | The first test above also updates another field and a second company |
| A stopped write resumes and is sent once, also for a flag, an emptied value and a rounded number | `test_a_stopped_write_resumes_and_is_sent_once`: four kinds of value, each stopped before and after the call. A write that stopped before the call is not sent again, as before, and its receipt says `read_back_differs` |
| The two commands | `test_plan_and_apply_from_the_entry_point_keep_and_report_an_edit` runs `plan_export` and `apply_export` with a scripted instance and a scripted snapshot |
| Defects are noticed | 15 planted defects in the check, the plan, the estimate and the report. 14 failed at least one test. The other one removed a check that proved redundant, so the code no longer has it |
| `make ci` | Exit 0, run as `make -j2 ci`: static checks and 4197 unit tests |
| `make ci-task` | Exit 0: static checks, 1078 selected tests and 26 live tests on the disposable InvenTree 1.7.6 stack. The new live test edits a company after the plan |

Not run: `make ci-release`. It belongs to the group audit. No live check covers the fixes D-1, D-3 and
D-4: they need new parts, and the live catalogue has fixed import counts.

## Task review

Not required, the group audit reviews it.

## Handoff

No work remains in this task. Plan tasks: 163 before and 162 after (agent 141 to 140, human 22,
CLEAR 126 to 125). This task left the plan and the `Requires` of
`compact-keys-implementation-audit`. All five findings are fixed, so there is no new task. Next
agent task: `unknown-package-subject`. The capability `inventree-exchange` keeps its status.
