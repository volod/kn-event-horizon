# Declared order results

## Work contract

```markdown
#### declared-order-results

Some results still follow the order in which versions arrive or were captured, so the same deliveries
can give another value or stop a rebuild.

- Serves: `object-identity` -- [Object identity](../design/spec.md#object-identity)
- Agent status: CLEAR
- Discovered in: Record 0188, D-1, D-2 and D-3
- Dependencies: The declared order of `src/kn/identity/tracking/order.py` and the shipped
  [late versions](current/object-identity.md#partial-update-tracking). Observed:
  - A confirmation does not move the data time: `data_time` in `src/kn/evidence/ranking.py` reads only
    the time of the claim. Source A stated price 1 in versions 1 and 2, fetched at 09:00 and 11:00, and
    source B stated price 2 at 10:00. Under `latest_observed` price 2 is current when version 1 arrives
    first, and price 1 when version 2 does. The specification says that a confirmation brings the
    new observed time.
  - Version 1 states a price valid from January, and version 2 a `scheduled` one valid from June. When
    version 2 arrives first, its claim loses the `revision_kind`, and version 1 is `outdated`. The price
    that is valid until June then has no claim.
  - Numbered version 1 was fetched in March and version 2 in February, after the clock was set back.
    `kn db rebuild` stops with `E_INPUT`, because `kn.engine.replay_order` keeps the capture order
    inside one source, and version 2 finds no predecessor.
- User-visible outcome: The same versions give the same value at every valid time, whatever their
  order of arrival, and every load that succeeded can be rebuilt.
- Scope boundary: The data time of a confirmed claim, a scheduled version that arrives before its
  predecessor, and the replay order inside one source. No change of the declared order or of the
  update policies.
- Data and artifact paths: `src/kn/evidence/`, `src/kn/identity/tracking/`,
  `src/kn/engine/replay_order.py`, `src/kn/engine/snapshot.py`, `src/kn/engine/curated/runner.py`,
  `src/kn/engine/packages/runner.py`, `tests/identity/test_late_versions.py`,
  `tests/evidence/test_projection.py`, `tests/engine/test_source_replay.py`.
- Execution path: Add the three observed cases as failing tests, in every order of arrival. Then
  rank a claim by its latest confirmation, let a scheduled version keep its kind and leave the
  earlier valid times to a late predecessor, and replay the batches of one source in the order of
  their loads without the skip of an older capture.
- Acceptance gates: In every order, a value that its source repeats has the same data time and wins or
  loses against another source in the same way. Before and after the start of a scheduled change, each
  order gives the same value. A source that numbers its versions rebuilds after the clock was set back,
  also with an unchanged page between two loads. Two rebuilds give identical claims, confirmations, facts,
  review items and journal. `make ci` and `make ci-local` pass.
- Documentation target: [Object identity](current/object-identity.md).
```

## Failure cases

- Order and time: One record states a value, repeats it, changes it, empties it or schedules a change.
  Three such versions arrive in every order, and every order must give the same value at each valid
  time, before and after the start of the change (`tests/identity/test_late_schedules.py`). Another
  source states a value between two repeats: it wins or loses in the same way in every order, under
  `latest_observed` and `fixed`, with the same data time (`tests/identity/test_repeated_values.py`).
- Order and time: A source loads numbered version 1 in March, the unchanged page again, and version 2
  in February after the clock was set back. The rebuild gives the same rows
  (`tests/engine/test_source_replay.py`).
- Recovery: A repeated delivery of a late version, a retry after a rolled-back load, and two rebuilds
  add no event, claim or confirmation. A load whose late repeat changes stored fact versions replaces
  them, and a rebuild gives the same ones.
- Bad input: A change set that places a value before an unknown version, a version of another record
  or one that states no value is refused in replay (`tests/identity/test_tracking_inputs.py`).
- Scale: A value that its source repeats at every fetch adds one confirmation for each fetch. A
  refresh must not write the stored history again, and its work per repeat must not grow with the
  square of the history.

## Implementation and decisions

The owner decided on 2026-12-29 that a late value gets a claim **only before a scheduled change**. A
claim for every late value was rejected. The cases that this leaves open are in
`late-middle-versions`.

- `kn.evidence.observations` finds the observation that counts. With observed time a claim ranks by
  its newest observation under `latest_observed` and `priority`. Elsewhere the first one counts.
  Both read every confirmation that was recorded by then, so the order of arrival does not matter.
- A repeat of the selected value opens no fact version, so a fact does not change at each fetch and
  its human verification stays valid. A refresh finds such a repeat without reading the history
  (`kn.review.repeats`).
- A late value before a scheduled change gets a claim that names the scheduled one in the new column
  `precedes`. A scheduled claim always keeps its kind. `kn.evidence.supersession.followers` puts the
  late claim between its neighbors, and `claims_as_of`, exports and fact refreshes read the same
  rule.
- The change set names the version that a late change was compared with in `compared_with`, and a
  replay refuses a wrong one. A late value that equals a neighbor confirms its claim.
- `kn.engine.replay_order` sorts the batches of one source by their loads. A rebuild no longer skips
  an older capture. Only a replay that an operator starts does.
- The journal and storage formats changed. `make db-rebuild` gave the local database the new column.
  No released instance exists, so no code reads the earlier format.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `src/kn/interchange/inventree/imports/apply.py`, `src/kn/engine/packages/runner.py` | The imports of InvenTree and packages skipped a capture older than the checkpoint in a rebuild, like the source runner. | Fixed: all three use `replays_older`, which is true only for a replay by an operator. |
| D-2, `src/kn/engine/replay_order.py` | An unchanged page is not in the journal. After the clock was set back it was placed by its capture time, between other loads than before. | Fixed: it follows the loaded batch with the same content. The `unchanged` cases of `tests/engine/test_source_replay.py`. |
| D-3, `src/kn/engine/snapshot.py` | A page, an empty page with an earlier capture, and the first page again: the rebuild took the last one for unchanged and lost its confirmation. | Fixed: a batch that the journal names is loaded again. `test_a_page_that_returns_after_an_empty_one_is_loaded_again_in_a_rebuild` fails without it. |
| D-4, `src/kn/identity/tracking/fields.py` | A scheduled version arrives after a newer version with a value and gets no claim. 14 of 952 tested orders give another value at some valid time. | Fixed by the task `late-middle-versions` (record 0190): no arrival order is left out of the test. |
| D-5, `src/kn/evidence/observations.py` | A source states X, W and X, another one states a value before the last X, and W arrives last. Under `fixed` X holds, and in order the other value does. 2 of 192 tested combinations. The first acceptance gate covers this case, and its cause is that of D-4. | Fixed by the task `late-middle-versions` (record 0190): the cases are no longer left out. |
| D-6, `src/kn/identity/tracking/order.py` | Under `fetch` ordering a page of 09:00 is seen again at 12:00, and a late page of 10:00 becomes current. Five other orders give the value of 12:00. The code before this task does the same. | Fixed by the task `late-middle-versions` (record 0190): the same current value in all six orders. |
| D-7, `src/kn/engine/claim_withdrawals.py` | A page that only repeated values is withdrawn. A run with archived pages kept 4 confirmations in the live database and had none after a rebuild. Since this task the confirmation can decide which source wins. | Task `withdrawn-evidence-rebuild`, which now names this case: live facts equal those after two rebuilds. |
| D-8, `src/kn/evidence/projection.py` | Two sources repeat different values in turn. Each turn is a fact version, and a load replays them all: 5 s for 1,000 turns and 66 s for 10,000. | Task `performance-gate`, which now measures such a fact against a budget. |
| D-9, `src/kn/evidence/observations.py` | The first version of this change derived the key of a claim for each repeat: 3.1 s for 10,000 repeats of one value. | Fixed: 0.02 s. |
| D-10, `src/kn/evidence/asof.py` | The SQL view showed a late value beside the scheduled one after its start, because a nested query was not correlated with the outer claim. | Fixed. `test_claims_as_of_and_select_agree_on_a_late_value_before_a_scheduled_change` failed before. |
| D-11, `src/kn/identity/tracking/fields.py` | The newest of several empty statements could be a scheduled one, which emptied a late value only later. | Fixed: a late value is emptied by the newest version that empties at once. The `ends` cases of `tests/identity/test_late_schedules.py`. |

## Acceptance evidence

Status: accepted, with the case of D-5 left to `late-middle-versions`.

- A repeated value has the same data time and result in every order: all 64 combinations of three
  versions against another source under `latest_observed`, `priority` and `fixed`, except the two of
  D-5. PostgreSQL gives the same facts after each load as a projection of the whole history.
- Each order gives the same value before and after the start of a scheduled change: all combinations
  of two and three versions, except those of D-4, for scalar fields and set members.
- A source with numbered versions rebuilds after the clock was set back, with the unchanged page
  before, between and after the loads. Two rebuilds give identical claims, confirmations, facts,
  review items and journal bytes.
- Test strength: nine planted defects. Six failed a test at once. Two got a new test and then failed
  it. The ninth fails a database test.

| Gate | Result |
| --- | --- |
| `make ci` | Passed: all static checks and 4,928 unit tests |
| `make ci-local` | Passed: the same, 460 database tests, the recovery history and the SKOS check |
| `make ci-task` | Passed |
| `make test-heavy` for the engine, rebuilds, review refresh, InvenTree import and identity database | 11 passed |
| `make test-heavy` for the replay, identity write and reference scale checks, run alone | 3 passed |

`make ci-release` belongs to the group audit and did not run. `make test-inventree` did not run:
only the rule for a skipped capture changed in the import, and the scripted imports passed.

## Task review

Not required, the group audit reviews it.

## Handoff

The plan had 198 tasks before (174 agent, 24 human, 159 CLEAR, 15 from discovered work) and has the
same counts after: `declared-order-results` left it, and the bugfix task `late-middle-versions`
joined with D-4, D-5 and D-6. `withdrawn-evidence-rebuild` got D-7 and `performance-gate` got D-8.
The group audit `documented-limits-implementation-audit` requires `late-middle-versions` instead of
this task. Human prerequisites and registry status are unchanged. The affected capabilities are
`object-identity`, `evidence-model` and `ingestion-engine`.
